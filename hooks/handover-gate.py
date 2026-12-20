#!/usr/bin/env python3
import json
import os
import re
import shlex
import subprocess
import sys

MAX_READ_BYTES = 30 * 1024 * 1024
MAX_BOUNCES = 2
EDIT_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
ANTIGRAVITY_EDIT_TOOLS = {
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
VERIFY_LINE = re.compile(r"^Verify: `(.+)`\s*$", re.M)
HOME = os.path.realpath(os.path.expanduser("~"))
T3_SCRATCH = os.path.realpath(os.path.join(HOME, ".t3", "scratch")) + "/"
SCRATCH_ROOTS = tuple(sorted({os.path.realpath(root) + "/" for root in (
    "/private/tmp", "/tmp", "/private/var/folders", os.environ.get("TMPDIR") or "/private/tmp",
    os.path.join(HOME, ".t3", "scratch"))}))
CHILD_CHECK_SCRIPT = os.environ.get("HANDOVER_GATE_CHILD_CHECK", "")
REMOTE_ORIGIN_SCRIPT = os.environ.get("HANDOVER_GATE_REMOTE_ORIGIN", "")

LINE_LEAD_PATTERN = r"(?:^[ \t#>]*(?:[-*+][ \t]+|\d+\.[ \t]+)?(?:\*\*)?|[.!?:][ \t]+(?:\*\*)?)"
DECISION_CUES = re.compile(r"^[ \t#>]*(?:\*\*)?For you to decide"
                  r"|^[ \t]*\d+\.\s+(?:\*\*)?Decide\b"
                  r"|" + LINE_LEAD_PATTERN + r"(?:Decide|Say) whether\b", re.M)
CODE_FENCE = re.compile(r"^[ \t]*(?:```|~~~)", re.M)
DEV_LOOP = re.compile(r"dev[- ]loop", re.I)
REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
NON_HUMAN_PREFIXES = ("<task-notification>", "Delegated task node:delegated-task:")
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
SENT_BACK_ENDING = "End your hand-over as the `hand-over` skill asks"
SENT_BACK_LOOPBACK = "links a loopback address"
SETTLE_LINE = "That settles this thread \u2705\ufe0f"
SETTLE = re.compile(r"^That settles this thread \u2705\ufe0f?$")
LOOPBACK_LINK = re.compile(r"(?<![\w.@-])(?:(?P<scheme>https?)://)?"
                           r"(?:localhost|127(?:\.\d{1,3}){3}|0\.0\.0\.0|\[::1\])(?![\w-]|\.\w)"
                           r"(?::(?P<port>\d{1,5}))?(?P<path>/[^\s)\]>`'\"]*)?")
REMOTE_ORIGIN = re.compile(r"^https?://[^\s/]+$")
LIST_ITEM = re.compile(r"^( {0,3})(\d+)\.(?:[ \t]|$)")
LIST_BREAK = re.compile(r"^ {0,3}(?:#|(?:[-*_][ \t]*){3,}$)")
OPEN_QUESTIONS = re.compile(r"^[ \t]*(?:#+[ \t]*)?(?:\*\*)?Open questions(?:\*\*)?:?[ \t]*$", re.M)
HEREDOC_OPENER = re.compile(r"<<(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")
SHELL_CONTROL = {";", "&&", "||", "|", "&", "(", ")"}
LEADING_CD = re.compile(r"^\s*cd\s+([^\s;&|]+)\s*(?:&&|;|\n)")
PATCH_FILE = re.compile(r"^\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+)$", re.M)
ANTIGRAVITY_EXIT_CODE = re.compile(r"Command exited with code (\d+)\.")
CODEX_EXIT_CODE = re.compile(r"(?:Process exited with code|Exit code:?)\s+(\d+)")
CODEX_REFUSED = re.compile(r"\b(?:rejected|denied|refused|blocked by|hook error)\b", re.I)


def transcript_jsonl(path):
    if not isinstance(path, str) or not path:
        return None
    if path.endswith(".db"):
        conversation_id = os.path.splitext(os.path.basename(path))[0]
        antigravity_root = os.path.dirname(os.path.dirname(path))
        return os.path.join(antigravity_root, "brain", conversation_id, ".system_generated", "logs", "transcript.jsonl")
    return path


def read_tail_lines(path):
    with open(path, "rb") as handle:
        size = os.fstat(handle.fileno()).st_size
        truncated = size > MAX_READ_BYTES
        if truncated:
            handle.seek(size - MAX_READ_BYTES)
        data = handle.read()
    if truncated:
        data = data[data.find(b"\n") + 1:] if b"\n" in data else b""
    return data.decode("utf-8", "replace").splitlines()


def codex_attended(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            source = json.loads(handle.readline()).get("payload", {}).get("source")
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
    real = os.path.realpath(path)
    if "/scratchpad/" in real:
        return True
    if real.startswith(HOME + "/") and not real.startswith(T3_SCRATCH):
        return False
    directory = os.path.dirname(real)
    while directory not in ("/", ""):
        if os.path.lexists(os.path.join(directory, ".git")):
            return False
        if not directory.startswith(T3_SCRATCH) and not directory.startswith(SCRATCH_ROOTS):
            break
        directory = os.path.dirname(directory)
    return real.startswith(SCRATCH_ROOTS)


def is_ui_file(path, cwd):
    if not isinstance(path, str) or not path:
        return False
    real = resolve_path(path, cwd)
    if is_scratch(real):
        return False
    base = os.path.basename(real)
    if UI_IGNORE_FILE.search(base):
        return False
    parts = [part.lower() for part in real.split("/") if part]
    if any(part in UI_IGNORE_SEGMENTS for part in parts[:-1]):
        return False
    extension = os.path.splitext(base)[1].lower()
    if extension in UI_EXTENSIONS:
        return True
    if extension in UI_SCRIPT_EXTENSIONS:
        return any(part in UI_SOURCE_SEGMENTS for part in parts[:-1])
    return False


_repo_by_folder = {}


def repo_of(path, cwd):
    real = resolve_path(path, cwd)
    folder = os.path.dirname(real)
    walked_folders, found = [], None
    while folder not in (HOME, "/", ""):
        if folder in _repo_by_folder:
            found = _repo_by_folder[folder]
            break
        walked_folders.append(folder)
        try:
            with open(os.path.join(folder, "AGENTS.md"), encoding="utf-8", errors="replace") as handle:
                match = VERIFY_LINE.search(handle.read())
        except OSError:
            match = None
        if match:
            found = (folder, match.group(1).strip())
            break
        folder = os.path.dirname(folder)
    for walked_folder in walked_folders:
        _repo_by_folder[walked_folder] = found
    return found


def ran_check(command):
    squashed_command = squash(command)
    program = squashed_command.split(" ")[0]
    if "/" in program:
        pattern = re.compile(COMMAND_POSITION + re.escape(program) + r"(?![A-Za-z0-9_./-])")
        return lambda run: bool(pattern.search(run))
    pattern = re.compile(r"(?<![A-Za-z0-9_.-])%s(?![A-Za-z0-9_./-])" % re.escape(squashed_command))
    return lambda run: bool(pattern.search(squash(run)))


def words_of(line):
    lexer = shlex.shlex(line, posix=True, punctuation_chars=";&|()<>")
    lexer.whitespace_split = True
    lexer.commenters = ""
    return list(lexer)


def redirect_targets(words):
    targets, in_tee = [], False
    for index, word in enumerate(words):
        if word in (">", ">>", ">|") and index + 1 < len(words):
            targets.append(words[index + 1])
        elif word in SHELL_CONTROL:
            in_tee = False
        elif os.path.basename(word) == "tee" and (index == 0 or words[index - 1] in SHELL_CONTROL):
            in_tee = True
        elif in_tee and not word.startswith("-") and (index == 0 or words[index - 1] not in (">", ">>", ">|", "<")):
            targets.append(word)
    return targets


def sed_targets(words):
    targets, index = [], 0
    while index < len(words):
        if os.path.basename(words[index]) != "sed" or (index and words[index - 1] not in SHELL_CONTROL):
            index += 1
            continue
        position, inplace, has_script, files = index + 1, False, False, []
        while position < len(words) and words[position] not in SHELL_CONTROL:
            word = words[position]
            if word in ("-i", "--in-place"):
                inplace = True
                if position + 1 < len(words) and (words[position + 1] == "" or words[position + 1].startswith(".")):
                    position += 1
            elif word.startswith("-i") or word.startswith("--in-place="):
                inplace = True
            elif word in ("-e", "--expression", "-f", "--file") and position + 1 < len(words):
                has_script = True
                position += 1
            elif word.startswith("-") and word != "-":
                pass
            elif not has_script and not files:
                has_script = True
            else:
                files.append(word)
            position += 1
        if inplace:
            targets.extend(files)
        index = position
    return targets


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
            target_path = clean_bash_target(match.group(1).strip(), base_cwd)
            if target_path and target_path not in found:
                found.append(target_path)
    lines, index = command.split("\n"), 0
    while index < len(lines):
        line = lines[index]
        heredoc_match = HEREDOC_OPENER.search(line)
        index += 1
        if heredoc_match:
            delim, strip_tab = heredoc_match.group(3), bool(heredoc_match.group(1))
            while index < len(lines) and (lines[index].lstrip("\t") if strip_tab else lines[index]) != delim:
                index += 1
            index += 1
            line = HEREDOC_OPENER.sub(" ", line)
        if not any(tok in line for tok in (">", "tee", "sed")):
            continue
        try:
            words = words_of(line)
        except ValueError:
            continue
        for raw_target in redirect_targets(words) + sed_targets(words):
            target_path = clean_bash_target(raw_target, base_cwd)
            if target_path and target_path not in found:
                found.append(target_path)
    return found


def bash_visual_check(command):
    if not isinstance(command, str):
        return False
    if re.search(r"(?:^|[/\s'\"])video-contact-sheet(?:\s|$|['\"])", command):
        return True
    if "agent-device" in command and re.search(r"\b(?:screenshot|record\s+stop)\b", command):
        return True
    return False


def visual_kind(name, tool_input):
    if not isinstance(name, str):
        return None
    tool_input = tool_input if isinstance(tool_input, dict) else {}
    if name in ("mcp_t3-code_tool_call", "tool_call") or name.endswith("__tool_call"):
        inner_name = tool_input.get("name")
        inner_args = tool_input.get("arguments")
        if isinstance(inner_args, str):
            try:
                inner_args = json.loads(inner_args)
            except ValueError:
                inner_args = {}
        if isinstance(inner_name, str):
            name = inner_name
            tool_input = inner_args if isinstance(inner_args, dict) else {}
    short = name.rsplit("__", 1)[-1]
    if short == "html_render":
        return "html_render"
    if short in ("preview_recording_stop", "device_screenshot"):
        return "tool"
    if short == "preview_snapshot":
        return "tool" if (tool_input.get("includeImage") or tool_input.get("save")) else None
    if name in READ_TOOLS or short in READ_TOOLS:
        target = (tool_input.get("file_path") or tool_input.get("path") or tool_input.get("Path")
                  or tool_input.get("AbsolutePath") or "")
        if isinstance(target, str) and target.lower().endswith(MEDIA_SUFFIXES):
            return "tool"
    return None


def gate_feedback_kind(text):
    if not isinstance(text, str):
        return None
    if SENT_BACK in text or SENT_BACK_UI in text or SENT_BACK_EMBED in text:
        return "edit"
    if SENT_BACK_DECISION in text:
        return "decision"
    if SENT_BACK_ENDING in text:
        return "ending"
    return None


def is_human_text(text):
    if not isinstance(text, str) or not text.strip():
        return False
    stripped = text.lstrip()
    return not (stripped.startswith(NON_HUMAN_PREFIXES) or T3_NOTICE.match(stripped))


def parse_claude_events(path, cwd):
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
            for block in content:
                if isinstance(block, dict) and block.get("type") == "tool_result" and block.get("is_error"):
                    failed.add(block.get("tool_use_id"))

    events = []
    for entry in entries:
        etype = entry.get("type")
        if etype == "user":
            content = (entry.get("message") or {}).get("content")
            if isinstance(content, list):
                text = "".join(str(block.get("text") or "") for block in content
                               if isinstance(block, dict) and block.get("type") == "text")
            else:
                text = content if isinstance(content, str) else ""
            stripped = text.lstrip()
            if stripped.startswith("Stop hook feedback"):
                feedback = gate_feedback_kind(stripped)
                if feedback:
                    events.append(("gate_feedback", feedback))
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
            for tool_use in content:
                if not isinstance(tool_use, dict) or tool_use.get("type") != "tool_use":
                    continue
                name = tool_use.get("name") or ""
                tool_input = tool_use.get("input") if isinstance(tool_use.get("input"), dict) else {}
                succeeded = tool_use.get("id") not in failed
                if any(name == q or name.endswith("__" + q) or name.endswith(q) for q in QUESTION_TOOLS):
                    events.append(("asked", None))
                if not succeeded:
                    continue
                if name in EDIT_TOOLS:
                    target = tool_input.get("file_path") or tool_input.get("notebook_path")
                    if isinstance(target, str) and target:
                        events.append(("edit", target))
                elif name == "Bash" and isinstance(tool_input.get("command"), str):
                    command = tool_input["command"]
                    for edit_path in bash_edit_paths(command, cwd):
                        events.append(("edit", edit_path))
                    events.append(("bash_run", command))
                    if bash_visual_check(command):
                        events.append(("visual_check", "tool"))
                else:
                    visual = visual_kind(name, tool_input)
                    if visual:
                        events.append(("visual_check", visual))
    return events, None


def codex_call_failed(output):
    if not isinstance(output, str):
        return False
    exit_match = CODEX_EXIT_CODE.search(output)
    if exit_match and exit_match.group(1) != "0":
        return True
    if output.lstrip().startswith(("Error:", "Verification failed", "Command failed")):
        return True
    if CODEX_REFUSED.search(output[:200]):
        return True
    return False


def parse_codex_events(path, cwd):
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
        payload = entry.get("payload") or {}
        if payload.get("type") in ("function_call_output", "custom_tool_call_output"):
            if codex_call_failed(payload.get("output")):
                failed.add(payload.get("call_id"))

    events, seen_ids = [], set()
    for entry in entries:
        etype, payload = entry.get("type"), entry.get("payload") or {}
        if etype == "event_msg" and payload.get("type") == "item_completed":
            item = payload.get("item") or {}
            itype = item.get("type")
            item_id = item.get("id")
            if itype == "UserMessage":
                text = "".join(str(part.get("text") or "") for part in (item.get("content") or [])
                               if isinstance(part, dict))
                if is_human_text(text):
                    events.append(("turn_start", text))
            elif itype == "HookPrompt":
                text = "".join(str(fragment.get("text") or "") for fragment in (item.get("fragments") or [])
                               if isinstance(fragment, dict))
                feedback = gate_feedback_kind(text)
                if feedback:
                    events.append(("gate_feedback", feedback))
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
                command = item.get("command") or ""
                if isinstance(command, list):
                    command = (command[-1] if len(command) >= 3 and command[1] in ("-c", "-lc")
                               else " ".join(str(x) for x in command))
                item_cwd = item.get("cwd") or cwd
                if isinstance(item_cwd, str) and item_cwd.startswith("file://"):
                    item_cwd = item_cwd[len("file://"):]
                if isinstance(command, str) and command:
                    for edit_path in bash_edit_paths(command, item_cwd):
                        events.append(("edit", edit_path))
                    events.append(("bash_run", command))
                    if bash_visual_check(command):
                        events.append(("visual_check", "tool"))
            elif itype == "McpToolCall" and item.get("status") == "completed" and item_id not in seen_ids:
                tool_name = item.get("tool") or item.get("name") or ""
                args = item.get("arguments") or {}
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except ValueError:
                        args = {}
                visual = visual_kind(tool_name, args)
                if visual:
                    events.append(("visual_check", visual))
        elif etype == "response_item":
            ptype = payload.get("type")
            if ptype == "message" and payload.get("role") == "user" and not has_user_msg_item:
                text = "".join(str(part.get("text") or "") for part in (payload.get("content") or [])
                               if isinstance(part, dict))
                stripped = text.lstrip()
                if stripped.startswith("<hook_prompt"):
                    feedback = gate_feedback_kind(stripped)
                    if feedback:
                        events.append(("gate_feedback", feedback))
                elif not stripped.startswith(CODEX_META_PREFIXES) and is_human_text(text):
                    events.append(("turn_start", text))
            elif ptype in ("function_call", "custom_tool_call"):
                call_id = payload.get("call_id")
                name = payload.get("name") or ""
                if call_id and name != "exec":
                    seen_ids.add(call_id)
                succeeded = call_id not in failed
                if name in QUESTION_TOOLS or name.endswith("request_user_input"):
                    events.append(("asked", None))
                if not succeeded:
                    continue
                if name == "apply_patch":
                    patch_text = payload.get("input") or payload.get("arguments") or ""
                    if isinstance(patch_text, str) and patch_text.startswith("{"):
                        try:
                            patch_text = json.loads(patch_text).get("input") or patch_text
                        except ValueError:
                            pass
                    if isinstance(patch_text, str):
                        for patch_match in PATCH_FILE.finditer(patch_text):
                            events.append(("edit", patch_match.group(1).strip()))
                elif name in ("exec_command", "shell_command", "shell"):
                    args = payload.get("arguments") or "{}"
                    if isinstance(args, str):
                        try:
                            args = json.loads(args)
                        except ValueError:
                            args = {}
                    command = args.get("cmd") or args.get("command") or ""
                    if isinstance(command, list):
                        command = (command[-1] if len(command) >= 3 and command[1] in ("-c", "-lc")
                                   else " ".join(str(x) for x in command))
                    if isinstance(command, str) and command:
                        for edit_path in bash_edit_paths(command, cwd):
                            events.append(("edit", edit_path))
                        events.append(("bash_run", command))
                        if bash_visual_check(command):
                            events.append(("visual_check", "tool"))
                else:
                    args = payload.get("arguments") or "{}"
                    if isinstance(args, str):
                        try:
                            args = json.loads(args)
                        except ValueError:
                            args = {}
                    visual = visual_kind(name, args)
                    if visual:
                        events.append(("visual_check", visual))
    return events, None


def decode_antigravity_args(raw_args):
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


def antigravity_result_failed(step):
    if not isinstance(step, dict):
        return False
    if step.get("status") == "ERROR":
        return True
    content = str(step.get("content") or "")
    m = ANTIGRAVITY_EXIT_CODE.search(content)
    if m and m.group(1) != "0":
        return True
    if "tool call denied by pre-tool hook" in content:
        return True
    return False


def parse_antigravity_events(path, cwd):
    entries = []
    for line in read_tail_lines(path):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            entries.append(entry)

    events, last_text = [], ""
    index = 0
    while index < len(entries):
        entry = entries[index]
        etype = entry.get("type")
        if etype == "USER_INPUT":
            content = str(entry.get("content") or "")
            if is_human_text(content):
                events.append(("turn_start", content))
        elif etype == "SYSTEM_MESSAGE":
            feedback = gate_feedback_kind(str(entry.get("content") or ""))
            if feedback:
                events.append(("gate_feedback", feedback))
        elif etype == "PLANNER_RESPONSE":
            tool_calls = entry.get("tool_calls") or []
            if not tool_calls and isinstance(entry.get("content"), str) and entry["content"].strip():
                last_text = entry["content"]
            for offset, tool_call in enumerate(tool_calls):
                if not isinstance(tool_call, dict):
                    continue
                result = entries[index + 1 + offset] if (index + 1 + offset < len(entries)
                                                  and entries[index + 1 + offset].get("type") == "GENERIC") else None
                name = tool_call.get("name") or ""
                args = decode_antigravity_args(tool_call.get("args"))
                if name in QUESTION_TOOLS:
                    events.append(("asked", None))
                if antigravity_result_failed(result):
                    continue
                if name in ANTIGRAVITY_EDIT_TOOLS:
                    target = (args.get("Path") or args.get("TargetFile") or args.get("AbsolutePath")
                              or args.get("file_path") or args.get("path"))
                    if isinstance(target, str) and target:
                        events.append(("edit", target))
                elif name in ("run_command", "shell"):
                    command = args.get("CommandLine") or args.get("command") or ""
                    if isinstance(command, str) and command:
                        for edit_path in bash_edit_paths(command, cwd):
                            events.append(("edit", edit_path))
                        events.append(("bash_run", command))
                        if bash_visual_check(command):
                            events.append(("visual_check", "tool"))
                else:
                    visual = visual_kind(name, args)
                    if visual:
                        events.append(("visual_check", visual))
        index += 1
    return events, last_text


def delegated_child(harness, payload, transcript_path):
    if payload.get("agent_id"):
        return True
    if os.environ.get("T3CODE_THREAD_ID", "").startswith("thread:delegated-task:"):
        return True
    if harness == "codex" and transcript_path and not codex_attended(transcript_path):
        return True
    session = (payload.get("conversationId") if harness == "antigravity" else payload.get("session_id")) or ""
    if not session or not os.path.isfile(CHILD_CHECK_SCRIPT):
        return False
    try:
        return subprocess.run(["/bin/sh", CHILD_CHECK_SCRIPT, str(session)], stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3).returncode == 0
    except Exception:
        return False


def analyze(events, cwd):
    turn, bounces = -1, 0
    for index, (kind, data) in enumerate(events):
        if kind == "turn_start":
            turn, bounces = index, 0
        elif kind == "gate_feedback":
            bounces += 1
            if bounces >= MAX_BOUNCES and data == "edit":
                turn, bounces = index, 0

    last_edit, runs = {}, []
    last_ui, ui_files = -1, []
    visuals = []
    asked = False
    for index, (kind, data) in enumerate(events):
        if index <= turn:
            if kind == "bash_run":
                runs.append((index, data))
            continue
        if kind == "asked":
            asked = True
        elif kind == "edit":
            if isinstance(data, str) and data:
                if not data.lower().endswith(DOC_SUFFIXES):
                    repo = repo_of(data, cwd)
                    if repo:
                        last_edit[repo] = index
                if is_ui_file(data, cwd):
                    last_ui = index
                    file_name = os.path.basename(data)
                    if file_name not in ui_files:
                        ui_files.append(file_name)
        elif kind == "bash_run":
            runs.append((index, data))
        elif kind == "visual_check":
            visuals.append((index, data))

    late = []
    for (repo, command), edited in sorted(last_edit.items()):
        runs_check = ran_check(command)
        if not any(index > edited and runs_check(run) for index, run in runs):
            late.append((repo, command))

    visual_after = any(index > last_ui for index, _ in visuals) if last_ui >= 0 else False
    html_after = (any(index > last_ui and visual == "html_render" for index, visual in visuals)
                  if last_ui >= 0 else False)
    return late, last_ui, ui_files, visual_after, html_after, asked, bounces


def decision_in_text(payload, message, asked):
    if not isinstance(message, str) or not DECISION_CUES.search(message):
        return False
    if payload.get("permission_mode") == "bypassPermissions":
        return False
    if os.environ.get("T3CODE_THREAD_ID", "").startswith("thread:delegated-task:"):
        return False
    if CODE_FENCE.search(message) or OPEN_QUESTIONS.search(message):
        return False
    return not asked


def final_list(lines):
    numbers, indent, fence, broken = None, 0, None, False
    for line in lines:
        fence_match = CODE_FENCE.match(line)
        if fence:
            if fence_match and line.strip().startswith(fence):
                fence, broken = None, True
            continue
        if fence_match:
            fence = line.strip()[:3]
            continue
        item = LIST_ITEM.match(line)
        if item and (numbers is None or len(item.group(1)) <= indent + 1):
            if numbers is None:
                numbers, indent = [], len(item.group(1))
            numbers.append(int(item.group(2)))
            broken = False
        elif item:
            broken = False
        elif not line.strip():
            broken = True
        elif numbers is not None and (LIST_BREAK.match(line) or (broken and not line[:1].isspace())):
            numbers = None
    return numbers


def loopback_links(message):
    links, fence = [], None
    for line in message.split("\n"):
        fence_match = CODE_FENCE.match(line)
        if fence:
            if fence_match and line.strip().startswith(fence):
                fence = None
            continue
        if fence_match:
            fence = line.strip()[:3]
            continue
        for match in LOOPBACK_LINK.finditer(line):
            if not (match.group("scheme") or match.group("port")):
                continue
            raw = match.group("path") or ""
            path = raw.rstrip(".,;:!?")
            link = match.group(0)[:len(match.group(0)) - len(raw)] + path
            if link not in [found for found, _, _ in links]:
                links.append((link, match.group("port"), path))
    return links


def remote_origin():
    if not os.path.isfile(REMOTE_ORIGIN_SCRIPT):
        return None
    try:
        done = subprocess.run(["/bin/sh", REMOTE_ORIGIN_SCRIPT], stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=3)
    except Exception:
        return None
    origin = done.stdout.strip().rstrip("/")
    return origin if done.returncode == 0 and REMOTE_ORIGIN.match(origin) else None


def ending_problem(message):
    lines = message.rstrip().split("\n")
    if SETTLE.match(lines[-1].strip()):
        return None
    numbers = final_list(lines)
    if not numbers:
        return "Your hand-over ends with neither the settle line nor a numbered list."
    if numbers != list(range(1, len(numbers) + 1)):
        return ("Your hand-over ends with a list numbered %s, which does not count 1, 2, 3 without a skipped "
                "number." % ", ".join(str(n) for n in numbers))
    if any(SETTLE_LINE[:-1] in line for line in lines):
        return ("Your hand-over ends with a numbered list of things left for the user and also says \"%s\"."
                % SETTLE_LINE)
    return None


def decide(payload, harness="claude"):
    if not isinstance(payload, dict) or payload.get("agent_id"):
        return None
    if harness == "antigravity":
        termination_reason = payload.get("terminationReason")
        if termination_reason and termination_reason != "NO_TOOL_CALL":
            return None
        execution_number = payload.get("executionNum")
        if isinstance(execution_number, int) and execution_number > MAX_BOUNCES:
            return None
        payload_path = payload.get("transcriptPath")
        path = transcript_jsonl(payload_path)
    else:
        path = payload.get("transcript_path")
    if not isinstance(path, str) or not os.path.isfile(path):
        return None
    cwd = payload.get("cwd") or (payload.get("workspacePaths") or [None])[0]
    try:
        if harness == "codex":
            events, last_text = parse_codex_events(path, cwd)
        elif harness == "antigravity":
            events, last_text = parse_antigravity_events(path, cwd)
        else:
            events, last_text = parse_claude_events(path, cwd)
    except OSError:
        return None

    late, last_ui, ui_files, visual_after, html_after, asked, bounces = analyze(events, cwd)
    if harness != "antigravity":
        if bounces >= MAX_BOUNCES:
            return None
        if payload.get("stop_hook_active") and bounces == 0:
            return None

    message = payload.get("last_assistant_message")
    if message is None and last_text is not None:
        message = last_text

    reasons = []
    for repo, command in late:
        reasons.append("You changed files under %s %s. Run `%s` from %s and fix what it reports, or say in the "
                       "hand-over why it cannot run." % (repo, SENT_BACK, command, repo))

    child = None
    dev_loop = any(kind == "turn_start" and isinstance(data, str) and DEV_LOOP.search(REMINDER.sub("", data))
                   for kind, data in events)
    if (last_ui >= 0 and not dev_loop and not asked
            and not (isinstance(message, str) and OPEN_QUESTIONS.search(message))):
        child = delegated_child(harness, payload, path)
        if not child:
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

    if not dev_loop and isinstance(message, str) and message.strip():
        problem = ending_problem(message)
        if problem and not (child if child is not None else delegated_child(harness, payload, path)):
            reasons.append(
                "%s %s: either the last line is exactly \"%s\", when every change is committed, every agent you "
                "started has ended, and nothing is left for the user to decide, read, or run; or the message ends "
                "with a numbered list (1., 2., 3., without a skipped number) of the things the user has to do, "
                "decide, or run, and then it does not say \"%s\". If work is still running, say so in a numbered "
                "item. Say plainly whether this thread is settled."
                % (problem, SENT_BACK_ENDING, SETTLE_LINE, SETTLE_LINE))

    links = loopback_links(message) if isinstance(message, str) else []
    origin = remote_origin() if links else None
    if origin and not (child if child is not None else delegated_child(harness, payload, path)):
        reasons.append(
            "Your hand-over %s: %s. Such a link opens only on this machine, and the user also opens links from other "
            "devices. Link each one on %s instead, as in %s, and serve its port there first if it is not served yet."
            % (SENT_BACK_LOOPBACK, ", ".join(link for link, _, _ in links[:3]), origin,
               ", ".join(origin + (":" + port if port else "") + path for _, port, path in links[:3])))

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
