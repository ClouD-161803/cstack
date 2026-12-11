#!/usr/bin/env python3
"""Stop hook that returns a session to work when its hand-over skips a check, skips UI verification, or leaves a
decision in text.

A change that was not checked (reason A). An edit is a file write or edit call (Write, Edit, MultiEdit,
NotebookEdit, apply_patch, write_file, edit_file) or a shell write (sed -i, heredoc, tee, redirect) on a file
other than .md or .txt. Only edits after the last message a person typed and after a capped bounce cycle count,
and rejected or denied calls are skipped. The repo of an edited file is the folder of the nearest AGENTS.md
above its resolved path, below the home folder, with a line "Verify: `<command>`". A passing check is a shell
call that exited 0 (neither refused nor failed). When <command> gives its program as a path (bin/check), the
program matches in command position with any arguments. Otherwise the whole <command> matches with whitespace
collapsed. Stop is blocked when the last edit in a repo has no later passing run of its check. Reason A applies
in every permission mode, bypass included, and in a delegated child.

A decision left in text (reason B). The user asks for decisions through the question popup, since a turn that
ends on text looks done to the user. Stop is blocked when the last assistant message hands the user a decision in
prose, i.e. "For you to decide", "3. Decide ...", "Decide whether" or "Say whether" at the start of a line or of a
sentence. Reason B is skipped in bypass mode and in a T3 delegated child. It is also skipped for a message that
hands over commands (a fenced block or an "Open questions" header) and after a question tool call in the same turn.

A UI change without visual verification or embedded visual evidence (reason C). Reason C runs on top-level
attended threads only, so it is skipped in subagents, delegated children, and turns that asked an open question.
It is also skipped in a dev loop, i.e. a session in which a message the user typed contains "dev loop" or
"dev-loop" in any letter case outside a system reminder, since in a dev loop the user tests each change by hand on
a preview. Editing a UI file outside scratch and test folders blocks Stop unless visual tool evidence ran after
the last UI edit. Accepted visual tools are preview_snapshot with includeImage or save, preview_recording_stop,
device_screenshot, html_render, agent-device screenshot or record stop, video-contact-sheet, and reading an image
or video. Unless html_render ran, the final message must also embed an image or video in Markdown syntax.

The hook can be extended with two environment variables. HANDOVER_GATE_UI_SEGMENTS is a comma-separated list of
folder names added to UI_SOURCE_SEGMENTS, below which .js, .ts, and .mjs files count as UI files.
HANDOVER_GATE_CHILD_CHECK is the path of a shell script that is run with the session id, and the session counts as
a delegated child when the script exits 0 (the script is not run when the variable is unset or the file is missing).

Up to two bounces per turn are allowed across Claude Code, Codex (--harness codex), and Antigravity
(--harness antigravity). Any error exits 0 cleanly, hence a broken hook never keeps a session from stopping.
"""
import json
import os
import re
import shlex
import subprocess
import sys

CAP = 30 * 1024 * 1024
MAX_BOUNCES = 2
EDIT_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
AG_EDIT_TOOLS = {
    "write_file", "write_to_file", "create_file", "client_create_file",
    "edit_file", "client_edit_file", "replace_file_content", "multi_replace_file_content",
}
READ_TOOLS = {"Read", "read_file", "view_file", "client_view_file"}
QUESTION_TOOLS = {"AskUserQuestion", "request_user_input", "ask_question"}
DOC_SUFFIXES = (".md", ".txt")
BASH_IGNORE_SUFFIXES = (".md", ".txt", ".log", ".out", ".err", ".tmp", ".bak", ".pid", ".lock")
BASH_IGNORE_NAMES = {"log", "out", "output", "stderr", "stdout"}
UI_EXTENSIONS = {".html", ".htm", ".css", ".scss", ".sass", ".less", ".tsx", ".jsx", ".vue", ".svelte", ".astro"}
UI_SCRIPT_EXTENSIONS = {".js", ".ts", ".mjs"}
UI_SOURCE_SEGMENTS = {
    "web", "site", "src", "components", "pages", "views", "styles", "talk", "talks",
    "slides", "public", "client", "frontend", "ui", "app", "website",
} | {s.strip().lower() for s in os.environ.get("HANDOVER_GATE_UI_SEGMENTS", "").split(",") if s.strip()}
UI_IGNORE_SEGMENTS = {
    "test", "tests", "__tests__", "fixtures", "fixture", "mocks", "dist", "build",
    ".astro", ".next", "node_modules", "vendor", "coverage",
}
UI_IGNORE_FILE = re.compile(
    r"(?:\.(?:test|spec|d)\.[^.]+$|\.config\.[^.]+$|^package(?:-lock)?\.json$|^tsconfig.*\.json$)", re.I)
MEDIA_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp4", ".webm", ".mov")
EMBED_MEDIA = re.compile(
    r"!\[[^\]]*\]\((?:file://)?[^)\n]+\.(?:png|jpe?g|webp|gif|mp4|webm|mov)(?:[?#][^)\n]*)?\)", re.I)
VERIFY = re.compile(r"^Verify: `(.+)`\s*$", re.M)
HOME = os.path.realpath(os.path.expanduser("~"))
T3_SCRATCH = os.path.realpath(os.path.join(HOME, ".t3", "scratch")) + "/"
SCRATCH_ROOTS = tuple(sorted({os.path.realpath(root) + "/" for root in (
    "/private/tmp", "/tmp", "/private/var/folders", os.environ.get("TMPDIR") or "/private/tmp",
    os.path.join(HOME, ".t3", "scratch"))}))
CHILD_CHECK = os.environ.get("HANDOVER_GATE_CHILD_CHECK", "")

# a cue counts at the start of a line (after a header, quote, bullet or number) or of a sentence, never mid-sentence
_LEAD = r"(?:^[ \t#>]*(?:[-*+][ \t]+|\d+\.[ \t]+)?(?:\*\*)?|[.!?:][ \t]+(?:\*\*)?)"
CUES = re.compile(r"^[ \t#>]*(?:\*\*)?For you to decide"
                  r"|^[ \t]*\d+\.\s+(?:\*\*)?Decide\b"
                  r"|" + _LEAD + r"(?:Decide|Say) whether\b", re.M)
FENCE = re.compile(r"^[ \t]*(?:```|~~~)", re.M)
DEV_LOOP = re.compile(r"dev[- ]loop", re.I)
# text that the harness adds to a typed message, e.g. the list of skills, in which a dev loop is named but not asked for
REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
# task notifications and T3 delegated-task notices, never typed by a person
NOT_TYPED = ("<task-notification>", "Delegated task node:delegated-task:")
# T3 Code relays ("[T3 Code: ... not the user]" or "not from the user") and pull request watch notices
T3_NOTICE = re.compile(r"\[T3 Code: [^\]\n]*\bnot (?:from )?the user"
                       r"|(?:Update on p|P)ull request #\d+ \(\S+\)(?:, which| was \w+)[^\n]*\bT3 Code\b")
CODEX_META_PREFIXES = ("<environment_context>", "<hook_prompt", "<permissions", "<skills_instructions>",
                       "<collaboration_mode>")
COMMAND_POSITION = (r"(?:^|[;&|(\n])[ \t]*"
                    r"(?:(?:[{!]|[A-Za-z_][A-Za-z0-9_]*=\S*"
                    r"|(?:[^\s;&|'\"]*/)?(?:exec|env|time|nohup|if|elif|then|else|do|while|until"
                    r"|(?:zsh|bash|sh)(?:\s+-[a-z]*c)?"
                    r"|(?:g?timeout|nice|caffeinate)(?:\s+(?:-\S+|\d[\w.]*))*))\s+['\"]?)*"
                    r"['\"]?(?:[^\s;&|'\"]*/)?")
SENT_BACK = "after the last run of its check"
SENT_BACK_UI = "UI files changed after your last visual check"
SENT_BACK_EMBED = "embed the captured screenshot or walkthrough video inline"
SENT_BACK_DECISION = "leaves a decision to the user in text"
OPEN_QUESTIONS = re.compile(r"^[ \t]*(?:#+[ \t]*)?(?:\*\*)?Open questions(?:\*\*)?:?[ \t]*$", re.M)
HEREDOC = re.compile(r"<<(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")
CONTROL = {";", "&&", "||", "|", "&", "(", ")"}
LEADING_CD = re.compile(r"^\s*cd\s+([^\s;&|]+)\s*(?:&&|;|\n)")
PATCH_FILE = re.compile(r"^\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+)$", re.M)
AG_EXIT_CODE = re.compile(r"Command exited with code (\d+)\.")
CODEX_EXIT_CODE = re.compile(r"(?:Process exited with code|Exit code:?)\s+(\d+)")
CODEX_REFUSED = re.compile(r"\b(?:rejected|denied|refused|blocked by|hook error)\b", re.I)


def transcript_jsonl(path):
    """Resolve an Antigravity SQLite .db path to its brain/<id>/.system_generated/logs/transcript.jsonl."""
    if not isinstance(path, str) or not path:
        return None
    if path.endswith(".db"):
        stem = os.path.splitext(os.path.basename(path))[0]
        acp = os.path.dirname(os.path.dirname(path))
        return os.path.join(acp, "brain", stem, ".system_generated", "logs", "transcript.jsonl")
    return path


def read_tail_lines(path):
    """The decoded lines of the last CAP bytes of PATH, without a cut first line."""
    with open(path, "rb") as fh:
        size = os.fstat(fh.fileno()).st_size
        cut = size > CAP
        if cut:
            fh.seek(size - CAP)
        data = fh.read()
    if cut:
        data = data[data.find(b"\n") + 1:] if b"\n" in data else b""
    return data.decode("utf-8", "replace").splitlines()


def codex_attended(path):
    """True when the first line of the Codex rollout at PATH carries an interactive source."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            source = json.loads(fh.readline()).get("payload", {}).get("source")
        return isinstance(source, str) and source not in ("exec", "mcp")
    except Exception:
        return False


def squash(text):
    return " ".join(text.split())


def resolve_path(path, cwd):
    path = os.path.expanduser(path)
    if not os.path.isabs(path):
        path = os.path.join(cwd or "/", path)
    return os.path.realpath(path)


def is_scratch(path):
    """True for throwaway paths in temp or T3 scratch folders outside any git worktree or HOME checkout."""
    real = os.path.realpath(path)
    if "/scratchpad/" in real:
        return True
    if real.startswith(HOME + "/") and not real.startswith(T3_SCRATCH):
        return False
    d = os.path.dirname(real)
    while d not in ("/", ""):
        if os.path.lexists(os.path.join(d, ".git")):
            return False
        if not d.startswith(T3_SCRATCH) and not d.startswith(SCRATCH_ROOTS):
            break
        d = os.path.dirname(d)
    return real.startswith(SCRATCH_ROOTS)


def is_ui_file(path, cwd):
    """True when PATH is a product UI file outside scratch, tests, fixtures, and build outputs."""
    if not isinstance(path, str) or not path:
        return False
    real = resolve_path(path, cwd)
    if is_scratch(real):
        return False
    base = os.path.basename(real)
    if UI_IGNORE_FILE.search(base):
        return False
    parts = [p.lower() for p in real.split("/") if p]
    if any(p in UI_IGNORE_SEGMENTS for p in parts[:-1]):
        return False
    ext = os.path.splitext(base)[1].lower()
    if ext in UI_EXTENSIONS:
        return True
    if ext in UI_SCRIPT_EXTENSIONS:
        return any(p in UI_SOURCE_SEGMENTS for p in parts[:-1])
    return False


_repo_cache = {}


def repo_of(path, cwd):
    """(repo folder, check command) from the nearest AGENTS.md with a Verify line above PATH, or None."""
    real = resolve_path(path, cwd)
    folder = os.path.dirname(real)
    seen, found = [], None
    while folder not in (HOME, "/", ""):
        if folder in _repo_cache:
            found = _repo_cache[folder]
            break
        seen.append(folder)
        try:
            with open(os.path.join(folder, "AGENTS.md"), encoding="utf-8", errors="replace") as fh:
                match = VERIFY.search(fh.read())
        except OSError:
            match = None
        if match:
            found = (folder, match.group(1).strip())
            break
        folder = os.path.dirname(folder)
    for f in seen:
        _repo_cache[f] = found
    return found


def ran_check(command):
    """A test of whether a Bash command runs the check COMMAND. A program given as a path is matched in command
    position with any arguments, and a bare program only with the whole command."""
    check = squash(command)
    program = check.split(" ")[0]
    if "/" in program:
        pattern = re.compile(COMMAND_POSITION + re.escape(program) + r"(?![A-Za-z0-9_./-])")
        return lambda run: bool(pattern.search(run))
    pattern = re.compile(r"(?<![A-Za-z0-9_.-])%s(?![A-Za-z0-9_./-])" % re.escape(check))
    return lambda run: bool(pattern.search(squash(run)))


def words_of(line):
    lexer = shlex.shlex(line, posix=True, punctuation_chars=";&|()<>")
    lexer.whitespace_split = True
    lexer.commenters = ""
    return list(lexer)


def redirect_targets(words):
    out, tee = [], False
    for i, w in enumerate(words):
        if w in (">", ">>", ">|") and i + 1 < len(words):
            out.append(words[i + 1])
        elif w in CONTROL:
            tee = False
        elif os.path.basename(w) == "tee" and (i == 0 or words[i - 1] in CONTROL):
            tee = True
        elif tee and not w.startswith("-") and (i == 0 or words[i - 1] not in (">", ">>", ">|", "<")):
            out.append(w)
    return out


def sed_targets(words):
    out, i = [], 0
    while i < len(words):
        if os.path.basename(words[i]) != "sed" or (i and words[i - 1] not in CONTROL):
            i += 1
            continue
        j, inplace, has_script, files = i + 1, False, False, []
        while j < len(words) and words[j] not in CONTROL:
            w = words[j]
            if w in ("-i", "--in-place"):
                inplace = True
                if j + 1 < len(words) and (words[j + 1] == "" or words[j + 1].startswith(".")):
                    j += 1
            elif w.startswith("-i") or w.startswith("--in-place="):
                inplace = True
            elif w in ("-e", "--expression", "-f", "--file") and j + 1 < len(words):
                has_script = True
                j += 1
            elif w.startswith("-") and w != "-":
                pass
            elif not has_script and not files:
                has_script = True
            else:
                files.append(w)
            j += 1
        if inplace:
            out.extend(files)
        i = j
    return out


def clean_bash_target(target, cwd):
    if not target or target in ("/dev/null", "/dev/stdout", "/dev/stderr"):
        return None
    if target.startswith("&") or any(ch in target for ch in ("$", "`", "*", "?", "\n")):
        return None
    base = os.path.basename(target).lower()
    if base in BASH_IGNORE_NAMES or base.endswith(BASH_IGNORE_SUFFIXES):
        return None
    return resolve_path(target, cwd)


def bash_edit_paths(command, cwd):
    """Resolved file paths written by COMMAND via apply_patch, heredocs, redirects, tee, or sed -i."""
    if not isinstance(command, str) or not command.strip():
        return []
    base_cwd = cwd or "/"
    moved = LEADING_CD.match(command)
    if moved:
        cd_arg = moved.group(1).strip("'\"")
        if "$" not in cd_arg:
            base_cwd = resolve_path(cd_arg, base_cwd)
    found = []
    if "*** Begin Patch" in command:
        for match in PATCH_FILE.finditer(command):
            p = clean_bash_target(match.group(1).strip(), base_cwd)
            if p and p not in found:
                found.append(p)
    lines, i = command.split("\n"), 0
    while i < len(lines):
        line = lines[i]
        m = HEREDOC.search(line)
        i += 1
        if m:
            delim, strip_tab = m.group(3), bool(m.group(1))
            while i < len(lines) and (lines[i].lstrip("\t") if strip_tab else lines[i]) != delim:
                i += 1
            i += 1
            line = HEREDOC.sub(" ", line)
        if not any(tok in line for tok in (">", "tee", "sed")):
            continue
        try:
            words = words_of(line)
        except ValueError:
            continue
        for raw in redirect_targets(words) + sed_targets(words):
            p = clean_bash_target(raw, base_cwd)
            if p and p not in found:
                found.append(p)
    return found


def bash_visual_check(command):
    if not isinstance(command, str):
        return False
    if re.search(r"(?:^|[/\s'\"])video-contact-sheet(?:\s|$|['\"])", command):
        return True
    if "agent-device" in command and re.search(r"\b(?:screenshot|record\s+stop)\b", command):
        return True
    return False


def visual_kind(name, inp):
    """'html_render', 'tool', or None for a successful tool call."""
    if not isinstance(name, str):
        return None
    inp = inp if isinstance(inp, dict) else {}
    if name in ("mcp_t3-code_tool_call", "tool_call") or name.endswith("__tool_call"):
        inner_name = inp.get("name")
        inner_args = inp.get("arguments")
        if isinstance(inner_args, str):
            try:
                inner_args = json.loads(inner_args)
            except ValueError:
                inner_args = {}
        if isinstance(inner_name, str):
            name = inner_name
            inp = inner_args if isinstance(inner_args, dict) else {}
    short = name.rsplit("__", 1)[-1]
    if short == "html_render":
        return "html_render"
    if short in ("preview_recording_stop", "device_screenshot"):
        return "tool"
    if short == "preview_snapshot":
        return "tool" if (inp.get("includeImage") or inp.get("save")) else None
    if name in READ_TOOLS or short in READ_TOOLS:
        target = inp.get("file_path") or inp.get("path") or inp.get("Path") or inp.get("AbsolutePath") or ""
        if isinstance(target, str) and target.lower().endswith(MEDIA_SUFFIXES):
            return "tool"
    return None


def gate_feedback_kind(text):
    """'edit' for Verify/UI gate feedback, 'decision' for Reason B feedback, or None."""
    if not isinstance(text, str):
        return None
    if SENT_BACK in text or SENT_BACK_UI in text or SENT_BACK_EMBED in text:
        return "edit"
    if SENT_BACK_DECISION in text:
        return "decision"
    return None


def is_human_text(text):
    if not isinstance(text, str) or not text.strip():
        return False
    stripped = text.lstrip()
    return not (stripped.startswith(NOT_TYPED) or T3_NOTICE.match(stripped))


def parse_claude_events(path, cwd):
    """Parse a Claude Code JSONL transcript into normalized events."""
    entries = []
    for line in read_tail_lines(path):
        if '"tool_use"' not in line and '"user"' not in line:
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            entries.append(entry)

    failed = set()
    for entry in entries:
        content = (entry.get("message") or {}).get("content")
        if isinstance(content, list):
            for b in content:
                if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("is_error"):
                    failed.add(b.get("tool_use_id"))

    events = []
    for entry in entries:
        etype = entry.get("type")
        if etype == "user":
            content = (entry.get("message") or {}).get("content")
            if isinstance(content, list):
                text = "".join(str(b.get("text") or "") for b in content if isinstance(b, dict) and b.get("type") == "text")
            else:
                text = content if isinstance(content, str) else ""
            stripped = text.lstrip()
            if stripped.startswith("Stop hook feedback"):
                fb = gate_feedback_kind(stripped)
                if fb:
                    events.append(("gate_feedback", fb))
                continue
            if entry.get("isMeta") or entry.get("isCompactSummary"):
                continue
            if entry.get("promptSource") == "system" or entry.get("origin"):
                continue
            if is_human_text(text):
                events.append(("turn_start", text))
        elif etype == "assistant":
            content = (entry.get("message") or {}).get("content")
            if not isinstance(content, list):
                continue
            for use in content:
                if not isinstance(use, dict) or use.get("type") != "tool_use":
                    continue
                name = use.get("name") or ""
                inp = use.get("input") if isinstance(use.get("input"), dict) else {}
                ok = use.get("id") not in failed
                if any(name == q or name.endswith("__" + q) or name.endswith(q) for q in QUESTION_TOOLS):
                    events.append(("asked", None))
                if not ok:
                    continue
                if name in EDIT_TOOLS:
                    target = inp.get("file_path") or inp.get("notebook_path")
                    if isinstance(target, str) and target:
                        events.append(("edit", target))
                elif name == "Bash" and isinstance(inp.get("command"), str):
                    cmd = inp["command"]
                    events.append(("bash_run", cmd))
                    for p in bash_edit_paths(cmd, cwd):
                        events.append(("edit", p))
                    if bash_visual_check(cmd):
                        events.append(("visual_check", "tool"))
                else:
                    vk = visual_kind(name, inp)
                    if vk:
                        events.append(("visual_check", vk))
    return events, None


def codex_call_failed(output):
    if not isinstance(output, str):
        return False
    m = CODEX_EXIT_CODE.search(output)
    if m and m.group(1) != "0":
        return True
    if output.lstrip().startswith(("Error:", "Verification failed", "Command failed")):
        return True
    if CODEX_REFUSED.search(output[:200]):
        return True
    return False


def parse_codex_events(path, cwd):
    """Parse a Codex rollout JSONL into normalized events."""
    entries = []
    has_user_msg_item = False
    for line in read_tail_lines(path):
        if not any(k in line for k in ('"function_call', '"custom_tool_call', '"UserMessage"', '"HookPrompt"',
                                       '"FileChange"', '"CommandExecution"', '"McpToolCall"',
                                       '"role":"user"', '"role": "user"')):
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if not isinstance(entry, dict):
            continue
        if (entry.get("type") == "event_msg"
                and (entry.get("payload") or {}).get("item", {}).get("type") == "UserMessage"):
            has_user_msg_item = True
        entries.append(entry)

    failed = set()
    for entry in entries:
        if entry.get("type") != "response_item":
            continue
        p = entry.get("payload") or {}
        if p.get("type") in ("function_call_output", "custom_tool_call_output"):
            if codex_call_failed(p.get("output")):
                failed.add(p.get("call_id"))

    events, seen_ids = [], set()
    for entry in entries:
        etype, p = entry.get("type"), entry.get("payload") or {}
        if etype == "event_msg" and p.get("type") == "item_completed":
            item = p.get("item") or {}
            itype = item.get("type")
            item_id = item.get("id")
            if itype == "UserMessage":
                text = "".join(str(c.get("text") or "") for c in (item.get("content") or []) if isinstance(c, dict))
                if is_human_text(text):
                    events.append(("turn_start", text))
            elif itype == "HookPrompt":
                text = "".join(str(f.get("text") or "") for f in (item.get("fragments") or []) if isinstance(f, dict))
                fb = gate_feedback_kind(text)
                if fb:
                    events.append(("gate_feedback", fb))
            elif itype == "FileChange" and item.get("status") == "completed" and item_id not in seen_ids:
                changes = item.get("changes") or {}
                if isinstance(changes, dict):
                    for target, info in changes.items():
                        if isinstance(target, str) and target:
                            events.append(("edit", target))
                        if isinstance(info, dict) and isinstance(info.get("move_path"), str) and info["move_path"]:
                            events.append(("edit", info["move_path"]))
            elif (itype == "CommandExecution" and item.get("status") == "completed"
                  and item.get("exit_code") == 0 and item_id not in seen_ids):
                cmd = item.get("command") or ""
                if isinstance(cmd, list):
                    cmd = cmd[-1] if len(cmd) >= 3 and cmd[1] in ("-c", "-lc") else " ".join(str(x) for x in cmd)
                item_cwd = item.get("cwd") or cwd
                if isinstance(item_cwd, str) and item_cwd.startswith("file://"):
                    item_cwd = item_cwd[len("file://"):]
                if isinstance(cmd, str) and cmd:
                    events.append(("bash_run", cmd))
                    for ep in bash_edit_paths(cmd, item_cwd):
                        events.append(("edit", ep))
                    if bash_visual_check(cmd):
                        events.append(("visual_check", "tool"))
            elif itype == "McpToolCall" and item.get("status") == "completed" and item_id not in seen_ids:
                tool_name = item.get("tool") or item.get("name") or ""
                args = item.get("arguments") or {}
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except ValueError:
                        args = {}
                vk = visual_kind(tool_name, args)
                if vk:
                    events.append(("visual_check", vk))
        elif etype == "response_item":
            ptype = p.get("type")
            if ptype == "message" and p.get("role") == "user" and not has_user_msg_item:
                text = "".join(str(c.get("text") or "") for c in (p.get("content") or []) if isinstance(c, dict))
                stripped = text.lstrip()
                if stripped.startswith("<hook_prompt"):
                    fb = gate_feedback_kind(stripped)
                    if fb:
                        events.append(("gate_feedback", fb))
                elif not stripped.startswith(CODEX_META_PREFIXES) and is_human_text(text):
                    events.append(("turn_start", text))
            elif ptype in ("function_call", "custom_tool_call"):
                call_id = p.get("call_id")
                name = p.get("name") or ""
                if call_id and name != "exec":
                    seen_ids.add(call_id)
                ok = call_id not in failed
                if name in QUESTION_TOOLS or name.endswith("request_user_input"):
                    events.append(("asked", None))
                if not ok:
                    continue
                if name == "apply_patch":
                    raw = p.get("input") or p.get("arguments") or ""
                    if isinstance(raw, str) and raw.startswith("{"):
                        try:
                            raw = json.loads(raw).get("input") or raw
                        except ValueError:
                            pass
                    if isinstance(raw, str):
                        for m in PATCH_FILE.finditer(raw):
                            events.append(("edit", m.group(1).strip()))
                elif name in ("exec_command", "shell_command", "shell"):
                    args = p.get("arguments") or "{}"
                    if isinstance(args, str):
                        try:
                            args = json.loads(args)
                        except ValueError:
                            args = {}
                    cmd = args.get("cmd") or args.get("command") or ""
                    if isinstance(cmd, list):
                        cmd = cmd[-1] if len(cmd) >= 3 and cmd[1] in ("-c", "-lc") else " ".join(str(x) for x in cmd)
                    if isinstance(cmd, str) and cmd:
                        events.append(("bash_run", cmd))
                        for ep in bash_edit_paths(cmd, cwd):
                            events.append(("edit", ep))
                        if bash_visual_check(cmd):
                            events.append(("visual_check", "tool"))
                else:
                    args = p.get("arguments") or "{}"
                    if isinstance(args, str):
                        try:
                            args = json.loads(args)
                        except ValueError:
                            args = {}
                    vk = visual_kind(name, args)
                    if vk:
                        events.append(("visual_check", vk))
    return events, None


def decode_ag_args(raw_args):
    """Antigravity logs each tool arg value as a JSON-encoded string."""
    out = {}
    for k, v in (raw_args or {}).items():
        if isinstance(v, str):
            try:
                out[k] = json.loads(v)
            except ValueError:
                out[k] = v
        else:
            out[k] = v
    return out


def ag_result_failed(step):
    if not isinstance(step, dict):
        return False
    if step.get("status") == "ERROR":
        return True
    content = str(step.get("content") or "")
    m = AG_EXIT_CODE.search(content)
    if m and m.group(1) != "0":
        return True
    if "tool call denied by pre-tool hook" in content:
        return True
    return False


def parse_antigravity_events(path, cwd):
    """Parse an Antigravity transcript.jsonl into normalized events and the last assistant text."""
    entries = []
    for line in read_tail_lines(path):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            entries.append(entry)

    events, last_text = [], ""
    i = 0
    while i < len(entries):
        entry = entries[i]
        etype = entry.get("type")
        if etype == "USER_INPUT":
            content = str(entry.get("content") or "")
            if is_human_text(content):
                events.append(("turn_start", content))
        elif etype == "SYSTEM_MESSAGE":
            fb = gate_feedback_kind(str(entry.get("content") or ""))
            if fb:
                events.append(("gate_feedback", fb))
        elif etype == "PLANNER_RESPONSE":
            tcs = entry.get("tool_calls") or []
            if not tcs and isinstance(entry.get("content"), str) and entry["content"].strip():
                last_text = entry["content"]
            for offset, tc in enumerate(tcs):
                if not isinstance(tc, dict):
                    continue
                res = entries[i + 1 + offset] if (i + 1 + offset < len(entries)
                                                  and entries[i + 1 + offset].get("type") == "GENERIC") else None
                name = tc.get("name") or ""
                args = decode_ag_args(tc.get("args"))
                if name in QUESTION_TOOLS:
                    events.append(("asked", None))
                if ag_result_failed(res):
                    continue
                if name in AG_EDIT_TOOLS:
                    target = (args.get("Path") or args.get("TargetFile") or args.get("AbsolutePath")
                              or args.get("file_path") or args.get("path"))
                    if isinstance(target, str) and target:
                        events.append(("edit", target))
                elif name in ("run_command", "shell"):
                    cmd = args.get("CommandLine") or args.get("command") or ""
                    if isinstance(cmd, str) and cmd:
                        events.append(("bash_run", cmd))
                        for ep in bash_edit_paths(cmd, cwd):
                            events.append(("edit", ep))
                        if bash_visual_check(cmd):
                            events.append(("visual_check", "tool"))
                else:
                    vk = visual_kind(name, args)
                    if vk:
                        events.append(("visual_check", vk))
        i += 1
    return events, last_text


def delegated_child(harness, payload, transcript_path):
    if payload.get("agent_id"):
        return True
    if os.environ.get("T3CODE_THREAD_ID", "").startswith("thread:delegated-task:"):
        return True
    if harness == "codex" and transcript_path and not codex_attended(transcript_path):
        return True
    session = (payload.get("conversationId") if harness == "antigravity" else payload.get("session_id")) or ""
    if not session or not os.path.isfile(CHILD_CHECK):
        return False
    try:
        return subprocess.run(["/bin/sh", CHILD_CHECK, str(session)], stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3).returncode == 0
    except Exception:
        return False


def analyze(events, cwd):
    """Return (unchecked_repos, last_ui_edit_idx, ui_files, visual_after_ui, html_render_after_ui, asked, bounces)."""
    turn, bounces = -1, 0
    for i, (kind, data) in enumerate(events):
        if kind == "turn_start":
            turn, bounces = i, 0
        elif kind == "gate_feedback":
            bounces += 1
            if bounces >= MAX_BOUNCES and data == "edit":
                turn, bounces = i, 0

    last_edit, runs = {}, []
    last_ui, ui_files = -1, []
    visuals = []
    asked = False
    for i, (kind, data) in enumerate(events):
        if i <= turn:
            if kind == "bash_run":
                runs.append((i, data))
            continue
        if kind == "asked":
            asked = True
        elif kind == "edit":
            if isinstance(data, str) and data:
                if not data.lower().endswith(DOC_SUFFIXES):
                    repo = repo_of(data, cwd)
                    if repo:
                        last_edit[repo] = i
                if is_ui_file(data, cwd):
                    last_ui = i
                    rel = os.path.basename(data)
                    if rel not in ui_files:
                        ui_files.append(rel)
        elif kind == "bash_run":
            runs.append((i, data))
        elif kind == "visual_check":
            visuals.append((i, data))

    late = []
    for (repo, command), edited in sorted(last_edit.items()):
        runs_check = ran_check(command)
        if not any(i > edited and runs_check(run) for i, run in runs):
            late.append((repo, command))

    visual_after = any(i > last_ui for i, _ in visuals) if last_ui >= 0 else False
    html_after = any(i > last_ui and k == "html_render" for i, k in visuals) if last_ui >= 0 else False
    return late, last_ui, ui_files, visual_after, html_after, asked, bounces


def decision_in_text(payload, message, asked):
    if not isinstance(message, str) or not CUES.search(message):
        return False
    if payload.get("permission_mode") == "bypassPermissions":
        return False
    if os.environ.get("T3CODE_THREAD_ID", "").startswith("thread:delegated-task:"):
        return False
    if FENCE.search(message) or OPEN_QUESTIONS.search(message):
        return False
    return not asked


def decide(payload, harness="claude"):
    """The block reason, or None when the session may stop."""
    if not isinstance(payload, dict) or payload.get("agent_id"):
        return None
    if harness == "antigravity":
        term = payload.get("terminationReason")
        if term and term != "NO_TOOL_CALL":
            return None
        exec_num = payload.get("executionNum")
        if isinstance(exec_num, int) and exec_num > MAX_BOUNCES:
            return None
        raw_path = payload.get("transcriptPath")
        path = transcript_jsonl(raw_path)
    else:
        path = payload.get("transcript_path")
    if not isinstance(path, str) or not os.path.isfile(path):
        return None
    cwd = payload.get("cwd") or (payload.get("workspacePaths") or [None])[0]
    try:
        if harness == "codex":
            events, ag_msg = parse_codex_events(path, cwd)
        elif harness == "antigravity":
            events, ag_msg = parse_antigravity_events(path, cwd)
        else:
            events, ag_msg = parse_claude_events(path, cwd)
    except OSError:
        return None

    late, last_ui, ui_files, visual_after, html_after, asked, bounces = analyze(events, cwd)
    if harness != "antigravity":
        if bounces >= MAX_BOUNCES:
            return None
        if payload.get("stop_hook_active") and bounces == 0:
            return None

    message = payload.get("last_assistant_message")
    if message is None and ag_msg is not None:
        message = ag_msg

    reasons = []
    for repo, command in late:
        reasons.append("You changed files under %s %s. Run `%s` from %s and fix what it reports, or say in the "
                       "hand-over why it cannot run." % (repo, SENT_BACK, command, repo))

    dev_loop = any(kind == "turn_start" and isinstance(data, str) and DEV_LOOP.search(REMINDER.sub("", data))
                   for kind, data in events)
    if (last_ui >= 0 and not dev_loop and not asked
            and not (isinstance(message, str) and OPEN_QUESTIONS.search(message))):
        if not delegated_child(harness, payload, path):
            has_embed = html_after or (isinstance(message, str) and bool(EMBED_MEDIA.search(message)))
            names = ", ".join(ui_files[:4])
            if not visual_after:
                reasons.append(
                    "%s (%s). Open the changed page after your last edit and capture an image of it, or a "
                    "recording for an interactive or animated change, then %s."
                    % (SENT_BACK_UI, names, SENT_BACK_EMBED))
            elif not has_embed:
                reasons.append(
                    "You changed UI files (%s) and captured visual evidence, so %s using Markdown image syntax "
                    "such as `![Description](/abs/path/to/file.png)` or `.mp4`." % (names, SENT_BACK_EMBED))

    if harness != "antigravity" and decision_in_text(payload, message, asked):
        reasons.append("Your hand-over %s. Ask it with the question popup, one self-contained question per "
                       "decision as described in the `hand-over` skill, or end the turn on the commands the user "
                       "has to run." % SENT_BACK_DECISION)

    return "\n\n".join(reasons) or None


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    harness = "claude"
    if len(argv) >= 2 and argv[0] == "--harness":
        harness = argv[1]
    elif len(argv) == 1 and argv[0] in ("claude", "codex", "antigravity"):
        harness = argv[0]
    try:
        payload = json.load(sys.stdin)
        reason = decide(payload, harness=harness) if isinstance(payload, dict) else None
    except Exception:
        if harness == "antigravity":
            print("{}")
        sys.exit(0)
    if harness == "antigravity":
        print(json.dumps({"decision": "continue", "reason": reason} if reason else {}))
    elif reason:
        print(json.dumps({"decision": "block", "reason": reason}))


if __name__ == "__main__":
    main()
