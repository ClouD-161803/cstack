#!/bin/bash
set -u

SUT="${1:-$(cd "$(dirname "$0")/.." && pwd)/handover-gate.py}"
[ -f "$SUT" ] || { echo "no such hook: $SUT" >&2; exit 2; }
echo "hook under test: $SUT"

PY=python3
FX="$(cd "$(mktemp -d)" && pwd -P)"
trap 'chmod -R u+rw "$FX" 2>/dev/null; rm -rf "$FX"' EXIT
FAIL=0
pass() { printf 'ok   %s\n' "$*"; }
fail() { printf 'FAIL %s\n' "$*"; FAIL=1; }

repo() {
  mkdir -p "$1"
  if [ -n "${2:-}" ]; then printf '# repo\n\nSome rules.\n\nVerify: `%s`\n' "$2" > "$1/AGENTS.md"
  else printf '# repo\n\nNo check here.\n' > "$1/AGENTS.md"; fi
}
repo "$FX/r1" "bin/check --changed"
repo "$FX/r2" "make test"
repo "$FX/outer" "outer-check"
repo "$FX/outer/inner" "inner-check"
repo "$FX/outer/noverify"
mkdir -p "$FX/plain" "$FX/home/proj"
repo "$FX/home" "home-check"

entry() {
  "$PY" -c 'import json, sys
kind, arg, tid = sys.argv[1], sys.argv[2], sys.argv[3]
def use(name, inp):
    return {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "text", "text": "working"}, {"type": "tool_use", "id": tid, "name": name, "input": inp}]}}
def user(content, **fields):
    return dict({"type": "user", "message": {"role": "user", "content": content}}, **fields)
if kind == "human":
    e = user(arg)
elif kind == "human-blocks":
    e = user([{"type": "text", "text": arg}])
elif kind == "t3-human":
    e = user(arg, promptSource="sdk", turnOrigin="sdk")
elif kind == "meta":
    e = user(arg, isMeta=True)
elif kind == "task-note":
    e = user("<task-notification>\n<task-id>b1</task-id>\n<status>completed</status>\n</task-notification>",
             promptSource="system", turnOrigin="task_notification",
             origin={"kind": "task-notification", "producer": "session-task"})
elif kind == "peer":
    e = user("Another Claude session sent a message:\n<agent-message from=\"impl\">\n[Subagent hand-back] " + arg + "\n"
             "</agent-message>", promptSource="system", turnOrigin="peer", origin={"kind": "peer", "from": "impl"})
elif kind == "compact":
    e = user("This session is being continued from a previous conversation that ran out of context.",
             isCompactSummary=True, isVisibleInTranscriptOnly=True, turnOrigin="task_notification")
elif kind == "t3-relay":
    e = user("[T3 Code: the agent in T3 thread \"abc\" sent this message, not the user.]\n\n" + arg,
             promptSource="sdk", turnOrigin="sdk")
elif kind == "t3-linked":
    e = user("[T3 Code: the agent in T3 thread \"abc\" on linked environment \"mini\" sent this message, not the user.]"
             "\n\nNote.", promptSource="sdk", turnOrigin="sdk")
elif kind == "t3-tools":
    e = user("[T3 Code: this message came through T3 Code'"'"'s tools, not from the user typing in this chat.]\n\nHi.",
             promptSource="sdk", turnOrigin="sdk")
elif kind == "t3-scheduled":
    e = user("[T3 Code: scheduled task \"nightly\" sent this prompt, not the user typing in this chat.]\n\nRun the sweep.",
             promptSource="sdk", turnOrigin="sdk")
elif kind == "pr-update":
    e = user("Update on pull request #263 (https://github.com/o/r/pull/263), which T3 Code is watching for you:\n"
             "- Checks failed on cdd04f7\n\nLook into each item.", promptSource="sdk", turnOrigin="sdk")
elif kind == "pr-merged":
    e = user("Pull request #12 (https://github.com/o/r/pull/12) was merged into main by someone as cdd04f7, so T3 Code "
             "stopped watching it.", promptSource="sdk", turnOrigin="sdk")
elif kind == "delegated":
    e = user("Delegated task node:delegated-task:command%3Amcp%3Aabc (Fix it) in child thread "
             "thread:delegated-task:command%3Amcp%3Aabc [completed]:\n" + arg, promptSource="sdk", turnOrigin="sdk")
elif kind == "feedback":
    e = user("Stop hook feedback:\n" + arg, isMeta=True, rowSource="hook", hookText=True)
elif kind == "say":
    e = {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": arg}]}}
elif kind == "result":
    e = user([{"type": "tool_result", "tool_use_id": tid, "content": arg}])
elif kind == "rejected":
    e = user([{"type": "tool_result", "tool_use_id": tid, "is_error": True, "content": "The user doesn'"'"'t want "
               "to proceed with this tool use. The tool use was rejected (eg. if it was a file edit, the new_string "
               "was NOT written to the file)."}], toolUseResult="User rejected tool use")
elif kind == "denied":
    e = user([{"type": "tool_result", "tool_use_id": tid, "is_error": True,
               "content": "PreToolUse:Edit hook error: Writing gate: this is your first write"}],
             toolUseResult="Error: PreToolUse:Edit hook error: Writing gate: this is your first write")
elif kind == "error":
    e = user([{"type": "tool_result", "tool_use_id": tid, "is_error": True, "content": arg}])
elif kind == "tool":
    spec = json.loads(arg)
    e = use(spec["name"], spec.get("input") or {})
elif kind == "bash":
    e = use("Bash", {"command": arg, "description": "run"})
elif kind == "ask":
    e = use("AskUserQuestion", {"questions": [{"question": arg}]})
elif kind == "notebook":
    e = use("NotebookEdit", {"notebook_path": arg, "new_source": "x"})
else:
    e = use(kind, {"file_path": arg, "old_string": "a", "new_string": "b", "content": "c"})
print(json.dumps(e))' "$1" "$2" "${3:-t}" >> "$T"
}
new() { T="$FX/t-$1.jsonl"; : > "$T"; entry human "please do the work"; }
SETTLE="That settles this thread ✅️"
DONE="All done.

$SETTLE"

payload() {
  "$PY" -c 'import json, sys
print(json.dumps({"session_id": "handover-gate-test", "transcript_path": sys.argv[1], "cwd": "/private/tmp",
                  "permission_mode": sys.argv[3], "hook_event_name": "Stop", "stop_hook_active": sys.argv[4] == "1",
                  "agent_id": sys.argv[5] or None, "last_assistant_message": sys.argv[2]}))' \
    "$1" "${2:-$DONE}" "${3:-auto}" "${4:-0}" "${5:-}"
}

expect() {
  local label="$1" want="$2" body="$3" out rc got; shift 3
  out="$(printf '%s' "$body" | env -u T3CODE_THREAD_ID -u HANDOVER_GATE_UI_SEGMENTS -u HANDOVER_GATE_CHILD_CHECK -u HANDOVER_GATE_REMOTE_ORIGIN HOME="$FX/home" "$@" "$PY" -I "$SUT")"; rc=$?
  if [ $rc -ne 0 ]; then got="exit $rc"; REASON=""
  elif [ -z "$out" ]; then got=silent; REASON=""
  else
    got="$(printf '%s' "$out" | "$PY" -c 'import json, sys; print(json.load(sys.stdin)["decision"])' 2>/dev/null || echo unparseable)"
    REASON="$(printf '%s' "$out" | "$PY" -c 'import json, sys; print(json.load(sys.stdin)["reason"])' 2>/dev/null)"
  fi
  if [ "$got" = "$want" ]; then pass "$label ($got)"; else fail "$label: want $want, got $got"; fi
}
says() {
  case "$REASON" in *"$2"*) pass "$1";; *) fail "$1: no \"$2\" in: $REASON";; esac
}
lacks() {
  case "$REASON" in *"$2"*) fail "$1: \"$2\" in: $REASON";; *) pass "$1";; esac
}

new a1; entry Edit "$FX/r1/bin/x.py"; entry result ok
expect "A edit then no run" block "$(payload "$T")"
says "A the reason names the repo and its check" "under $FX/r1 after the last run of its check. Run \`bin/check --changed\` from $FX/r1"

new a2; entry Write "$FX/r1/bin/x.py"; entry bash "bin/check --changed"
expect "A edit then a run" silent "$(payload "$T")"

new a3; entry bash "bin/check --changed"; entry Edit "$FX/r1/bin/x.py"
expect "A run then a later edit" block "$(payload "$T")"

new a4; entry Edit "$FX/r1/notes.md"; entry Write "$FX/r1/log.TXT"
expect "A an edit of a .md or .txt file" silent "$(payload "$T")"

new a5; entry Edit "$FX/plain/x.py"
expect "A a folder without a Verify line above it" silent "$(payload "$T")"

new a6; entry Edit "$FX/outer/inner/x.py"; entry bash "outer-check"
expect "A the nearest AGENTS.md wins" block "$(payload "$T")"
says "A it names the inner check" "inner-check"
lacks "A it does not name the outer repo" "under $FX/outer after"

new a7; entry Edit "$FX/outer/noverify/x.py"
expect "A an AGENTS.md without a Verify line is passed over" block "$(payload "$T")"
says "A it falls back to the outer check" "outer-check"

new a8; entry Edit "$FX/r1/bin/x.py"; entry bash "cd $FX/r1 &&   zsh   /abs/path/bin/check --changed 2>&1 | tail -5"
expect "A a check inside a longer Bash command counts" silent "$(payload "$T")"

new a9; entry Edit "$FX/r1/bin/x.py"; entry Edit "$FX/r2/src/y.c"; entry bash "make test"
expect "A two repos, one unchecked" block "$(payload "$T")"
says "A it names the unchecked repo" "under $FX/r1 after"
lacks "A it leaves the checked repo out" "under $FX/r2"

new a10; entry MultiEdit "$FX/r2/src/y.c"
expect "A MultiEdit counts" block "$(payload "$T")"
new a11; entry notebook "$FX/r2/nb.ipynb"
expect "A NotebookEdit counts" block "$(payload "$T")"

new a12; entry Edit "$FX/home/proj/x.py"
expect "A the AGENTS.md of the home folder is not read" silent "$(payload "$T")"

new a13; mkdir -p "$FX/r2/src"; ln -s "$FX/r2/src" "$FX/plain/linked"; entry Edit "$FX/plain/linked/y.c"
expect "A an edit through a linked folder finds the repo of the target" block "$(payload "$T")"
says "A it names the repo of the target" "under $FX/r2 after"

new a14; entry Edit "$FX/r1/bin/x.py"
expect "A applies in bypass" block "$(payload "$T" "$DONE" bypassPermissions)"
expect "A applies in a delegated child" block "$(payload "$T")" T3CODE_THREAD_ID=thread:delegated-task:abc

expect "stop_hook_active is silent" silent "$(payload "$T" "All done." auto 1)"
expect "agent_id set is silent" silent "$(payload "$T" "All done." auto 0 agent-123)"
expect "a missing transcript is silent" silent "$(payload "$FX/none.jsonl")"
cp "$T" "$FX/locked.jsonl" && chmod 000 "$FX/locked.jsonl"
expect "an unreadable transcript is silent" silent "$(payload "$FX/locked.jsonl")"
expect "a folder as transcript is silent" silent "$(payload "$FX")"
expect "broken JSON on stdin is silent" silent "{not json"
expect "a JSON list on stdin is silent" silent "[1, 2]"
err="$(printf '{"transcript_path": 5, "last_assistant_message": ["x"]}' | "$PY" -I "$SUT" 2>&1)"; rc=$?
if [ $rc -eq 0 ] && [ -z "$err" ]; then pass "odd field types exit 0 without output"; else fail "odd field types: exit $rc, $err"; fi

new b0
for msg in "Done.

For you to decide: keep the old flag." \
           "Done.

1. Run the build.
2. Decide on the name of the flag." \
           "Done.
- Decide whether the flag stays." \
           "I finished the port. Say whether the old flag stays." \
           "## For you to decide
The flag." \
           "Done.

3. **Decide** whether to keep it."; do
  expect "B cue: $(printf '%s' "$msg" | tail -1 | cut -c1-40)" block "$(payload "$T" "$msg")"
done
says "B the reason points at the popup" "question popup"

for msg in "I decided whether to use X by reading the code." \
           "Next we still need to Decide whether to merge, which I did." \
           "You can say whether it works later, nothing is pending." \
           "The function tests whether the flag is set."; do
  expect "B near miss: $(printf '%s' "$msg" | cut -c1-40)" silent "$(payload "$T" "$msg

$SETTLE")"
done

DECIDE="Done.

1. Decide whether the flag stays."
expect "B silent in bypass" silent "$(payload "$T" "$DECIDE" bypassPermissions)"
expect "B silent in a delegated child" silent "$(payload "$T" "$DECIDE")" T3CODE_THREAD_ID=thread:delegated-task:abc
expect "B applies in a top-level T3 thread" block "$(payload "$T" "$DECIDE")" T3CODE_THREAD_ID=thread:abc
expect "B silent with a fenced block" silent "$(payload "$T" "$DECIDE

\`\`\`fish
make test
\`\`\`")"
expect "B silent with an Open questions header" silent "$(payload "$T" "## Open questions

$DECIDE")"
expect "B silent with a plain Open questions line" silent "$(payload "$T" "Open questions
$DECIDE")"

new b1; entry ask "Keep the flag?"; entry result "yes"; entry meta "<command-name>x</command-name>"
expect "B silent after an AskUserQuestion in the same turn" silent "$(payload "$T" "$DECIDE")"
new b2; entry ask "Keep the flag?"; entry result "yes"; entry human-blocks "now port the rest"
expect "B blocks when the AskUserQuestion was in an earlier turn" block "$(payload "$T" "$DECIDE")"
new b3; entry ask "Keep the flag?"; entry result "yes"; entry t3-human "now port the rest"
expect "B a message typed in T3 Code starts a turn" block "$(payload "$T" "$DECIDE")"
NOT_TYPED_KINDS="task-note peer compact t3-relay t3-linked t3-tools t3-scheduled pr-update pr-merged delegated"
for kind in $NOT_TYPED_KINDS; do
  new "b-$kind"; entry ask "Keep the flag?"; entry result "yes"; entry "$kind" x
  expect "B a $kind entry does not start a turn" silent "$(payload "$T" "$DECIDE")"
done
new b4; entry ask "Keep the flag?"; entry result "yes"; entry t3-human "Update on pull request #263? T3 Code says it failed."
expect "B a typed message that mentions T3 Code and a pull request starts a turn" block "$(payload "$T" "$DECIDE")"

new t1; entry Edit "$FX/r1/bin/x.py"; entry bash "bin/check --changed"; entry Edit "$FX/r1/bin/x.py"
entry human "what does X mean?"
expect "A an edit of an earlier turn does not count" silent "$(payload "$T")"
new t2; entry human "what does X mean?"; entry Edit "$FX/r1/bin/x.py"
expect "A an edit of the current turn counts" block "$(payload "$T")"
new t3; entry bash "bin/check --changed"; entry human-blocks "and now?"; entry Edit "$FX/r1/bin/x.py"
expect "A a run of an earlier turn does not cover a later edit" block "$(payload "$T")"
for kind in $NOT_TYPED_KINDS meta; do
  new "t-$kind"; entry Edit "$FX/r1/bin/x.py"; entry "$kind" x
  expect "A a $kind entry keeps the edit before it in the turn" block "$(payload "$T")"
done

new k0; entry Edit "$FX/r1/bin/x.py"
expect "K the first stop is blocked" block "$(payload "$T")"
GATE_REASON="$REASON"
new k0b; entry Edit "$FX/r1/bin/x.py"; entry feedback "$GATE_REASON"; entry say "Still working."
expect "K the second stop is blocked too (2-bounce cap)" block "$(payload "$T" "Still working." auto 1)"
new k0c; entry Edit "$FX/r1/bin/x.py"; entry feedback "$GATE_REASON"; entry say "Trying."; entry feedback "$GATE_REASON"; entry say "Cannot run."
expect "K the third stop passes after two bounces" silent "$(payload "$T" "Cannot run." auto 1)"
new k1; entry Edit "$FX/r1/bin/x.py"; entry feedback "$GATE_REASON"; entry say "Trying."; entry feedback "$GATE_REASON"; entry say "The check cannot run here."
entry task-note x
expect "K an edit sent back twice is not counted on a later turn no person started" silent "$(payload "$T")"
new k2; entry Edit "$FX/r1/bin/x.py"; entry feedback "$GATE_REASON"; entry feedback "$GATE_REASON"; entry say "Fixing."; entry Edit "$FX/r1/bin/x.py"
expect "K an edit after the second feedback counts" block "$(payload "$T")"
new k3; entry Edit "$FX/r1/bin/x.py"; entry Edit "$FX/r2/src/y.c"; entry bash "make test"
entry feedback "$GATE_REASON"; entry feedback "$GATE_REASON"; entry say "Noted."; entry peer x; entry Edit "$FX/r2/src/y.c"
expect "K an edit after the second feedback counts in another repo" block "$(payload "$T")"
says "K it names that repo" "under $FX/r2 after"
lacks "K it leaves out the repo sent back twice" "under $FX/r1 after"
new k4; entry Edit "$FX/r1/bin/x.py"
entry feedback "Your hand-over leaves a decision to the user in text. Ask it with the question popup."; entry task-note x
expect "K feedback on a decision in text keeps the edit" block "$(payload "$T")"
new k5; entry Edit "$FX/r1/bin/x.py"; entry feedback "Stop probe: send one more line."; entry task-note x
expect "K feedback of another Stop hook keeps the edit" block "$(payload "$T")"
new k6; entry Edit "$FX/r1/bin/x.py"; entry meta "You changed files under $FX/r1 after the last run of its check."
entry task-note x
expect "K a meta entry that is not Stop hook feedback keeps the edit" block "$(payload "$T")"

mkdir -p "$FX/r1/config" "$FX/home/.claude"; : > "$FX/r1/config/settings.json"
ln -s "$FX/r1/config/settings.json" "$FX/home/.claude/settings.json"
new l1; entry Edit "$FX/home/.claude/settings.json"
expect "A an edit through a linked file in home finds the repo of the target" block "$(payload "$T")"
says "A it names the repo of the linked file" "under $FX/r1 after"
ln -s "$FX/r2/src/y.c" "$FX/plain/y-link.c"
new l2; entry Edit "$FX/plain/y-link.c"
expect "A an edit through a linked file outside home finds the repo of the target" block "$(payload "$T")"

for cmd in "bin/check" "$FX/r1/bin/check --root $FX/r1 --changed" '$W/bin/check --changed' "./bin/check 2>&1 | tail" \
           "zsh bin/check;echo done" "env CHECK_TIMEOUT=600 bin/check --changed" "CHECK_TIMEOUT=600 bin/check" \
           "bash -c 'bin/check --changed'" "( cd r1 && exec ./bin/check )" "time bin/check --changed" \
           $'cd /x\nbin/check --changed' $'bin/check\t--changed' '$(pwd)/bin/check --changed' \
           "timeout 3000 bin/check --changed" "gtimeout -k 5 3000 bin/check" "nice bin/check" "nice -n 10 bin/check" \
           "caffeinate -i bin/check" "caffeinate -i -t 3600 bin/check --changed" "time bin/check" \
           "if bin/check --changed; then echo ok; fi" "{ bin/check --changed; } 2>&1 | tail" "! bin/check" \
           "while ! bin/check; do sleep 1; done" "until bin/check; do :; done" "caffeinate -i timeout 3000 bin/check" \
           "env FOO=1 bin/check" "exec bin/check" "nohup bin/check &" "zsh -c 'bin/check --changed'" \
           '/bin/zsh $F/bin/check --root $F --changed' '( time zsh $W/bin/check --changed ) > log' \
           "CHANGED=1 timeout 900 bin/check --changed" "CI=1 time bin/check" "FOO=1 nice bin/check" \
           "env FOO=1 timeout 600 bin/check" "zsh -c 'timeout 600 bin/check --changed'" "bash -c 'time bin/check'" \
           "bash -c 'FOO=1 timeout 60 bin/check'" 'bash -lc "bin/check --changed"'; do
  new f3; entry Edit "$FX/r1/bin/x.py"; entry bash "$cmd"
  expect "A the check program counts with any arguments: $cmd" silent "$(payload "$T")"
done
for cmd in "cat bin/check.test.sh" "mybin/check --changed" "bin/checker" "ls bin/check-old" "cat bin/check" \
           "grep -n TIMEOUT bin/check" "zsh -n bin/check" "git diff bin/check" "chmod +x bin/check" "ls -la bin/check" \
           "echo 'remember to run bin/check --changed'" "sed -n 1,20p bin/check" "timeout 5 cat bin/check" \
           "nice grep x bin/check" "if [ -x bin/check ]; then echo ok; fi" "{ cat bin/check; }" "! ls bin/check" \
           "echo nice bin/check.test.sh" "grep -n timeout bin/check" "rg timeout bin/check" \
           "git log -S timeout -- bin/check" "grep -n if bin/check" 'git commit -m "fix x, then bin/check passes"' \
           'gh pr create --body "do bin/check before merge"' 'echo "{ bin/check"' "grep ! bin/check" \
           "grep -n time bin/check" "grep exec bin/check" "grep env bin/check" "grep zsh bin/check"; do
  new f3n; entry Edit "$FX/r1/bin/x.py"; entry bash "$cmd"
  expect "A a near miss of the check program does not count: $cmd" block "$(payload "$T")"
done
new f3s; entry Edit "$FX/r1/bin/x.py"; entry bash "$("$PY" -c 'print("cat > f <<EOF\n" + "\n  " * 6000 + "EOF")')"
START=$("$PY" -c 'import time; print(time.time())')
expect "A a command of 6000 indented blank lines is no run" block "$(payload "$T")"
"$PY" -c 'import sys, time; sys.exit(time.time() - float(sys.argv[1]) > 2)' "$START" \
  && pass "A the blank lines are judged in under 2 s" || fail "A the blank lines are judged in under 2 s"
new f3m; entry Edit "$FX/r2/src/y.c"; entry bash "make install"
expect "A a bare program counts only with the whole check command" block "$(payload "$T")"

new r1; entry Edit "$FX/r1/bin/x.py"; entry bash "bin/check --changed" b1; entry rejected x b1
expect "A a run rejected in the permission prompt does not count" block "$(payload "$T")"
for msg in "PreToolUse:Bash hook error: denied" \
           "Permission for this action was denied by the Claude Code auto mode classifier."; do
  new r2; entry Edit "$FX/r1/bin/x.py"; entry bash "bin/check --changed" b1; entry error "$msg" b1
  expect "A a refused run does not count: $(printf '%s' "$msg" | cut -c1-40)" block "$(payload "$T")"
done
new r3; entry Edit "$FX/r1/bin/x.py"; entry bash "bin/check --changed" b1; entry error $'Exit code 1\nFAIL x.test.sh' b1
expect "A a run that exits non-zero does not count" block "$(payload "$T")"
new r3b; entry Edit "$FX/r1/bin/x.py"; entry bash "bin/check --changed" b1; entry error $'Exit code 1\nFAIL x.test.sh' b1
entry bash "bin/check --changed" b2; entry result ok b2
expect "A a passing run after a failing one counts" silent "$(payload "$T")"
new r4; entry Edit "$FX/r1/bin/x.py"; entry bash "bin/check --changed" b1; entry rejected x b1
entry bash "bin/check --changed" b2; entry result ok b2
expect "A a run after a rejected one counts" silent "$(payload "$T")"

new be1; entry bash "sed -i '' 's/a/b/' $FX/r1/bin/x.py"
expect "A sed -i counts as an edit" block "$(payload "$T")"
new be2; entry bash $'cat > '"$FX"$'/r1/bin/x.py <<'"'"'EOF'"'"'\nprint(1)\nEOF'
expect "A heredoc redirect counts as an edit" block "$(payload "$T")"
new be3; entry bash "echo 'x = 1' >> $FX/r1/bin/x.py"
expect "A shell redirect counts as an edit" block "$(payload "$T")"
new be4; entry bash "printf 'x = 1\n' | tee $FX/r1/bin/x.py"
expect "A tee write counts as an edit" block "$(payload "$T")"
new be5; entry bash "sed -i '' 's/a/b/' $FX/r1/bin/x.py"; entry bash "bin/check --changed"
expect "A Bash edit followed by passing check passes" silent "$(payload "$T")"
new bsame; entry bash "sed -i '' 's/a/b/' $FX/r1/bin/x.py && bin/check --changed"
expect "A a check in the same command as the edit counts" silent "$(payload "$T")"
new be6; entry bash "echo hi > $FX/r1/notes.md"; entry bash "echo hi > $FX/r1/run.log"
expect "A Bash write to .md or .log does not count" silent "$(payload "$T")"
new be7; entry bash "sed -i '' 's/a/b/' $FX/r1/bin/x.py" b1; entry rejected x b1
expect "A rejected Bash edit does not count" silent "$(payload "$T")"

mkdir -p "$FX/home/plainweb/src" "$FX/home/plainweb/tests" "$FX/home/web/src"
repo "$FX/home/web" "npm run check"
UI_IMG="Fixed the button alignment.

![Desktop](/tmp/ui-evidence/after.png)

$SETTLE"
UI_VID="Updated the orbit animation.

![Walkthrough](/tmp/ui-evidence/walk.mp4)

$SETTLE"

new ui1; entry Edit "$FX/home/plainweb/index.html"
expect "C UI edit without visual check blocks" block "$(payload "$T")"
says "C reason mentions UI visual verification" "UI files"
new ui2; entry Edit "$FX/home/plainweb/src/styles.css"
entry tool '{"name":"mcp__t3-code__preview_snapshot","input":{"includeImage":true,"save":true}}' p1; entry result ok p1
expect "C UI edit with snapshot but no embedded image blocks" block "$(payload "$T" "$DONE")"
says "C reason asks to embed screenshot or video" "embed"
new ui3; entry Edit "$FX/home/plainweb/src/styles.css"
entry tool '{"name":"mcp__t3-code__preview_snapshot","input":{"includeImage":true}}' p1; entry result ok p1
expect "C UI edit with snapshot and embedded image passes" silent "$(payload "$T" "$UI_IMG")"
new ui4; entry Edit "$FX/home/plainweb/src/app.tsx"
entry tool '{"name":"mcp__t3-code__preview_snapshot","input":{"includeImage":false}}' p1; entry result ok p1
expect "C text-only preview_snapshot without includeImage or save does not count" block "$(payload "$T" "$UI_IMG")"
new ui5; entry Edit "$FX/home/plainweb/src/app.tsx"
entry tool '{"name":"mcp__t3-code__preview_recording_stop","input":{"id":"r1"}}' p1; entry result ok p1
expect "C preview_recording_stop with embedded video passes" silent "$(payload "$T" "$UI_VID")"
new ui6a; entry Edit "$FX/home/plainweb/src/app.tsx"
entry tool '{"name":"mcp__t3-code__device_screenshot","input":{"hostId":"local"}}' p1; entry result ok p1
expect "C device_screenshot with embedded image passes" silent "$(payload "$T" "$UI_IMG")"
new ui6b; entry Edit "$FX/home/plainweb/src/app.tsx"
entry bash "video-contact-sheet /tmp/a.mp4" p1; entry result ok p1
expect "C video-contact-sheet with embedded video passes" silent "$(payload "$T" "$UI_VID")"
new ui6c; entry Edit "$FX/home/plainweb/src/app.tsx"
entry tool '{"name":"Read","input":{"file_path":"/tmp/ui-evidence/sheet.png"}}' p1; entry result ok p1
expect "C Read of an image with embedded image passes" silent "$(payload "$T" "$UI_IMG")"
new ui7
entry tool '{"name":"mcp__t3-code__preview_snapshot","input":{"includeImage":true}}' p1; entry result ok p1
entry Edit "$FX/home/plainweb/index.html"
expect "C visual check before last UI edit still blocks" block "$(payload "$T" "$UI_IMG")"
new ui8; entry Edit "$FX/home/plainweb/index.html"
entry tool '{"name":"mcp__t3-code__html_render","input":{"html":"<h1>ok</h1>"}}' p1; entry result ok p1
expect "C html_render after UI edit satisfies both evidence and display" silent "$(payload "$T" "$DONE")"
new ui9; entry Edit "$FX/home/plainweb/src/app.test.tsx"; entry Edit "$FX/home/plainweb/tests/ui.spec.ts"
expect "C UI test files do not trigger UI gate" silent "$(payload "$T")"
new ui10; entry Edit "$FX/scratch-page/index.html"
expect "C scratch HTML outside a repo does not trigger UI gate" silent "$(payload "$T")"
new ui11; entry Edit "$FX/home/plainweb/index.html"
expect "C UI gate is skipped in a delegated child" silent "$(payload "$T")" T3CODE_THREAD_ID=thread:delegated-task:abc
new ui12; entry Edit "$FX/home/web/index.html"
expect "C delegated child still blocks on Verify without UI reason" block "$(payload "$T")" T3CODE_THREAD_ID=thread:delegated-task:abc
says "C delegated child names Verify" "npm run check"
lacks "C delegated child omits UI reason" "UI files"
new ui13; entry Edit "$FX/home/plainweb/index.html"; entry ask "Keep old nav?"
expect "C UI gate is silent when turn asked a question" silent "$(payload "$T")"
new ui14; entry bash $'cat > '"$FX"$'/home/plainweb/index.html <<'"'"'EOF'"'"'\n<h1>hi</h1>\nEOF'
expect "C Bash edit to UI file triggers UI gate" block "$(payload "$T")"
new ui15; entry Edit "$FX/home/plainweb/index.html"
expect "C UI gate applies in bypass mode" block "$(payload "$T" "$DONE" bypassPermissions)"

for typed in "let us start a dev loop on the nav" "Dev-Loop please" "/dev-loop fix the header" "DEV LOOP"; do
  new dl1; entry human "$typed"; entry Edit "$FX/home/plainweb/index.html"
  expect "C UI gate is skipped in a dev loop: $typed" silent "$(payload "$T")"
done
new dl2; entry human-blocks "/dev-loop"; entry Edit "$FX/home/plainweb/src/app.tsx"
expect "C a dev loop typed as text blocks skips the UI gate" silent "$(payload "$T")"
new dl3; entry t3-human "start a dev loop"; entry Edit "$FX/home/plainweb/index.html"
expect "C a dev loop typed in T3 Code skips the UI gate" silent "$(payload "$T")"
new dl4; entry human "start a dev loop"; entry Edit "$FX/home/plainweb/index.html"; entry human "now the footer"
entry Edit "$FX/home/plainweb/index.html"
expect "C a dev loop asked in an earlier turn still skips the UI gate" silent "$(payload "$T")"
new dl5; entry human "start a development loop"; entry Edit "$FX/home/plainweb/index.html"
expect "C UI gate applies without the dev loop phrase" block "$(payload "$T")"
new dl6; entry say "I could run a dev loop."; entry Edit "$FX/home/plainweb/index.html"
expect "C a dev loop said by the assistant does not skip the UI gate" block "$(payload "$T")"
new dl7; entry bash "cat notes" b1; entry result "notes on the dev loop" b1; entry Edit "$FX/home/plainweb/index.html"
expect "C a dev loop in a tool result does not skip the UI gate" block "$(payload "$T")"
for kind in meta t3-relay delegated peer; do
  new "dl-$kind"; entry "$kind" "start a dev loop"; entry Edit "$FX/home/plainweb/index.html"
  expect "C a dev loop in a $kind entry does not skip the UI gate" block "$(payload "$T")"
done
new dl10; entry human "$(printf 'fix the header\n<system-reminder>\n- dev-loop: small changes\n</system-reminder>')"
entry Edit "$FX/home/plainweb/index.html"
expect "C a dev loop named in a reminder does not skip the UI gate" block "$(payload "$T")"
new dl11; entry human "$(printf '<system-reminder>\nthe skills\n</system-reminder>\nstart a dev loop')"
entry Edit "$FX/home/plainweb/index.html"
expect "C a dev loop typed next to a reminder skips the UI gate" silent "$(payload "$T")"
new dl8; entry human "start a dev loop"; entry Edit "$FX/home/web/index.html"
expect "A applies in a dev loop" block "$(payload "$T")"
says "A in a dev loop it names the check" "npm run check"
lacks "C in a dev loop the UI reason is left out" "UI files"
new dl9; entry human "start a dev loop"; entry Edit "$FX/home/plainweb/index.html"
expect "B applies in a dev loop" block "$(payload "$T" "$DECIDE")"
says "B in a dev loop it points at the popup" "question popup"

mkdir -p "$FX/home/my-site"
new env1; entry Edit "$FX/home/my-site/main.js"
expect "C a script outside the UI folders is no UI file" silent "$(payload "$T")"
expect "C HANDOVER_GATE_UI_SEGMENTS adds UI folders" block "$(payload "$T")" HANDOVER_GATE_UI_SEGMENTS="docs, My-Site"
says "C the added folder gives a UI reason" "UI files"
printf '[ "$1" = handover-gate-test ]\n' > "$FX/child-yes.sh"; printf 'exit 1\n' > "$FX/child-no.sh"
new env2; entry Edit "$FX/home/plainweb/index.html"
expect "C HANDOVER_GATE_CHILD_CHECK exiting 0 for the session skips the UI gate" silent "$(payload "$T")" \
  HANDOVER_GATE_CHILD_CHECK="$FX/child-yes.sh"
expect "C HANDOVER_GATE_CHILD_CHECK exiting 1 keeps the UI gate" block "$(payload "$T")" \
  HANDOVER_GATE_CHILD_CHECK="$FX/child-no.sh"
expect "C HANDOVER_GATE_CHILD_CHECK naming a missing file keeps the UI gate" block "$(payload "$T")" \
  HANDOVER_GATE_CHILD_CHECK="$FX/none.sh"

expect_h() {
  local harness="$1" label="$2" want="$3" body="$4" out rc got; shift 4
  out="$(printf '%s' "$body" | env -u T3CODE_THREAD_ID -u HANDOVER_GATE_UI_SEGMENTS -u HANDOVER_GATE_CHILD_CHECK -u HANDOVER_GATE_REMOTE_ORIGIN HOME="$FX/home" "$@" "$PY" -I "$SUT" --harness "$harness")"; rc=$?
  if [ $rc -ne 0 ]; then got="exit $rc"; REASON=""
  elif [ -z "$out" ] || [ "$out" = "{}" ]; then got=silent; REASON=""
  else
    got="$(printf '%s' "$out" | "$PY" -c 'import json, sys; print(json.load(sys.stdin).get("decision", "none"))' 2>/dev/null || echo unparseable)"
    REASON="$(printf '%s' "$out" | "$PY" -c 'import json, sys; print(json.load(sys.stdin).get("reason", ""))' 2>/dev/null)"
  fi
  if [ "$got" = "$want" ]; then pass "$harness: $label ($got)"; else fail "$harness: $label: want $want, got $got ($out)"; fi
}

CX="$FX/codex"
mkdir -p "$CX"
"$PY" - "$CX" "$FX" <<'EOF'
import json, os, sys
cx, fx = sys.argv[1], sys.argv[2]
def write_rollout(name, rows):
    with open(os.path.join(cx, name), "w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
meta = {"type": "session_meta", "payload": {"id": "cx1", "source": "vscode"}}
sub_meta = {"type": "session_meta", "payload": {"id": "cxsub", "source": {"subagent": {"other": "worker"}}}}
umsg = {"type": "event_msg", "payload": {"type": "item_completed", "item": {"type": "UserMessage", "content": [{"type": "text", "text": "fix it"}]}}}
patch_py = {"type": "response_item", "payload": {"type": "custom_tool_call", "call_id": "c1", "name": "apply_patch",
            "input": "*** Begin Patch\n*** Update File: %s/r1/bin/x.py\n@@\n+x = 1\n*** End Patch" % fx}}
patch_ok = {"type": "response_item", "payload": {"type": "custom_tool_call_output", "call_id": "c1", "output": "Success."}}
cmd_call = {"type": "response_item", "payload": {"type": "function_call", "call_id": "c2", "name": "exec_command",
            "arguments": json.dumps({"cmd": "bin/check --changed"})}}
cmd_fail = {"type": "response_item", "payload": {"type": "function_call_output", "call_id": "c2",
            "output": "Process exited with code 1\nFAIL"}}
cmd_ok = {"type": "response_item", "payload": {"type": "function_call_output", "call_id": "c2",
          "output": "Process exited with code 0\nOK"}}
patch_ui = {"type": "response_item", "payload": {"type": "custom_tool_call", "call_id": "u1", "name": "apply_patch",
            "input": "*** Begin Patch\n*** Update File: %s/home/plainweb/index.html\n@@\n+<h1>hi</h1>\n*** End Patch" % fx}}
patch_ui_ok = {"type": "response_item", "payload": {"type": "custom_tool_call_output", "call_id": "u1", "output": "Success."}}
snap_call = {"type": "response_item", "payload": {"type": "function_call", "call_id": "s1", "name": "mcp__t3_code__preview_snapshot",
             "arguments": json.dumps({"includeImage": True})}}
snap_ok = {"type": "response_item", "payload": {"type": "function_call_output", "call_id": "s1", "output": "ok"}}
fb = {"type": "event_msg", "payload": {"type": "item_completed", "item": {"type": "HookPrompt", "fragments": [
      {"text": "You changed files under %s/r1 after the last run of its check." % fx}]}}}

write_rollout("unchecked.jsonl", [meta, umsg, patch_py, patch_ok])
write_rollout("failed.jsonl", [meta, umsg, patch_py, patch_ok, cmd_call, cmd_fail])
write_rollout("passed.jsonl", [meta, umsg, patch_py, patch_ok, cmd_call, cmd_ok])
write_rollout("ui-unverified.jsonl", [meta, umsg, patch_ui, patch_ui_ok])
write_rollout("ui-verified.jsonl", [meta, umsg, patch_ui, patch_ui_ok, snap_call, snap_ok])
write_rollout("ui-subagent.jsonl", [sub_meta, umsg, patch_ui, patch_ui_ok])
write_rollout("bounce1.jsonl", [meta, umsg, patch_py, patch_ok, fb])
write_rollout("bounce2.jsonl", [meta, umsg, patch_py, patch_ok, fb, fb])

fc_py = {"type": "event_msg", "payload": {"type": "item_completed", "item": {
    "type": "FileChange", "id": "exec-1", "status": "completed",
    "changes": {"%s/r1/bin/x.py" % fx: {"type": "update", "move_path": None}}}}}
fc_ui = {"type": "event_msg", "payload": {"type": "item_completed", "item": {
    "type": "FileChange", "id": "exec-u1", "status": "completed",
    "changes": {"%s/home/plainweb/index.html" % fx: {"type": "update", "move_path": None}}}}}
ce_fail = {"type": "event_msg", "payload": {"type": "item_completed", "item": {
    "type": "CommandExecution", "id": "exec-2", "status": "failed", "exit_code": 1,
    "command": ["/bin/zsh", "-lc", "bin/check --changed"], "cwd": "file://" + fx}}}
ce_ok = {"type": "event_msg", "payload": {"type": "item_completed", "item": {
    "type": "CommandExecution", "id": "exec-3", "status": "completed", "exit_code": 0,
    "command": ["/bin/zsh", "-lc", "bin/check --changed"], "cwd": "file://" + fx}}}
mcp_snap = {"type": "event_msg", "payload": {"type": "item_completed", "item": {
    "type": "McpToolCall", "id": "exec-s1", "status": "completed",
    "server": "t3-code", "tool": "preview_snapshot", "arguments": {"includeImage": True}}}}

write_rollout("exec-unchecked.jsonl", [meta, umsg, fc_py])
write_rollout("exec-failed.jsonl", [meta, umsg, fc_py, ce_fail])
write_rollout("exec-passed.jsonl", [meta, umsg, fc_py, ce_ok])
write_rollout("exec-ui-unverified.jsonl", [meta, umsg, fc_ui])
write_rollout("exec-ui-verified.jsonl", [meta, umsg, fc_ui, mcp_snap])

def user_item(text):
    return {"type": "event_msg", "payload": {"type": "item_completed", "item": {
        "type": "UserMessage", "content": [{"type": "text", "text": text}]}}}
def user_msg(text):
    return {"type": "response_item", "payload": {"type": "message", "role": "user",
            "content": [{"type": "input_text", "text": text}]}}
dl_out = {"type": "response_item", "payload": {"type": "function_call_output", "call_id": "c2",
          "output": "Process exited with code 0\nnotes on the dev loop"}}
write_rollout("dl-item.jsonl", [meta, user_item("start a Dev Loop"), patch_ui, patch_ui_ok])
write_rollout("dl-exec.jsonl", [meta, user_item("/dev-loop"), fc_ui])
write_rollout("dl-message.jsonl", [meta, user_msg("start a dev-loop"), patch_ui, patch_ui_ok])
write_rollout("dl-context.jsonl", [meta, user_msg("<environment_context>dev loop</environment_context>"),
                                   user_msg("fix it"), patch_ui, patch_ui_ok])
write_rollout("dl-relay.jsonl", [meta, umsg, user_item("[T3 Code: the agent in T3 thread \"abc\" sent this "
                                 "message, not the user.]\n\nstart a dev loop"), patch_ui, patch_ui_ok])
write_rollout("dl-output.jsonl", [meta, umsg, cmd_call, dl_out, patch_ui, patch_ui_ok])
write_rollout("dl-unchecked.jsonl", [meta, user_item("start a dev loop"), patch_py, patch_ok])
EOF

expect_h codex "apply_patch without check blocks" block "$(payload "$CX/unchecked.jsonl")"
expect_h codex "failing check (exit 1) still blocks" block "$(payload "$CX/failed.jsonl")"
expect_h codex "passing check (exit 0) allows" silent "$(payload "$CX/passed.jsonl")"
expect_h codex "UI patch without visual check blocks" block "$(payload "$CX/ui-unverified.jsonl")"
expect_h codex "UI patch with snapshot and embedded image allows" silent "$(payload "$CX/ui-verified.jsonl" "$UI_IMG")"
expect_h codex "UI patch in Codex subagent rollout skips UI gate" silent "$(payload "$CX/ui-subagent.jsonl")"
expect_h codex "second stop after 1 HookPrompt bounce still blocks" block "$(payload "$CX/bounce1.jsonl" "Done." auto 1)"
expect_h codex "third stop after 2 HookPrompt bounces allows" silent "$(payload "$CX/bounce2.jsonl" "Done." auto 1)"
expect_h codex "FileChange item_completed without check blocks" block "$(payload "$CX/exec-unchecked.jsonl")"
expect_h codex "FileChange with failing CommandExecution (exit_code 1) blocks" block "$(payload "$CX/exec-failed.jsonl")"
expect_h codex "FileChange with passing CommandExecution (exit_code 0) allows" silent "$(payload "$CX/exec-passed.jsonl")"
expect_h codex "FileChange UI edit without visual check blocks" block "$(payload "$CX/exec-ui-unverified.jsonl")"
expect_h codex "FileChange UI edit with McpToolCall snapshot and embedded image allows" silent "$(payload "$CX/exec-ui-verified.jsonl" "$UI_IMG")"
expect_h codex "UI patch in a dev loop typed as a UserMessage skips UI gate" silent "$(payload "$CX/dl-item.jsonl")"
expect_h codex "FileChange UI edit in a dev loop skips UI gate" silent "$(payload "$CX/dl-exec.jsonl")"
expect_h codex "UI patch in a dev loop typed as a user message skips UI gate" silent "$(payload "$CX/dl-message.jsonl")"
expect_h codex "a dev loop in the environment context does not skip UI gate" block "$(payload "$CX/dl-context.jsonl")"
expect_h codex "a dev loop in a T3 relay does not skip UI gate" block "$(payload "$CX/dl-relay.jsonl")"
expect_h codex "a dev loop in a tool output does not skip UI gate" block "$(payload "$CX/dl-output.jsonl")"
expect_h codex "a dev loop keeps the check of an edit" block "$(payload "$CX/dl-unchecked.jsonl")"
expect_h codex "a dev loop keeps the decision check" block "$(payload "$CX/dl-item.jsonl" "$DECIDE")"

AG="$FX/acp"
mkdir -p "$AG/conversations" "$AG/brain/a1/.system_generated/logs"
: > "$AG/conversations/a1.db"
"$PY" - "$AG/brain/a1/.system_generated/logs" "$FX" <<'EOF'
import json, os, sys
logs, fx = sys.argv[1], sys.argv[2]
def write_tr(name, rows):
    with open(os.path.join(logs, name), "w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
u = {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<user_request>fix it</user_request>"}
w_py = {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "write_file", "args": {"Path": json.dumps(fx + "/r1/bin/x.py")}}]}
ok = {"type": "GENERIC", "status": "DONE", "content": "Created file."}
run_chk = {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command", "args": {"CommandLine": json.dumps("bin/check --changed")}}]}
exit1 = {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 1.\nFAIL"}
exit0 = {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 0.\nOK"}
w_ui = {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": json.dumps(fx + "/home/plainweb/index.html")}}]}
snap = {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "mcp_t3-code_tool_call", "args": {"name": json.dumps("preview_snapshot"), "arguments": json.dumps({"includeImage": True})}}]}
settle = "\n\nThat settles this thread \u2705\ufe0f"
say_plain = {"type": "PLANNER_RESPONSE", "content": "All done." + settle}
say_img = {"type": "PLANNER_RESPONSE", "content": "Fixed.\n\n![Desktop](/tmp/ui-evidence/after.png)" + settle}

write_tr("transcript.jsonl", [u, w_py, ok, say_plain])
write_tr("failed.jsonl", [u, w_py, ok, run_chk, exit1, say_plain])
write_tr("passed.jsonl", [u, w_py, ok, run_chk, exit0, say_plain])
write_tr("ui-unverified.jsonl", [u, w_ui, ok, say_plain])
write_tr("ui-no-embed.jsonl", [u, w_ui, ok, snap, ok, say_plain])
write_tr("ui-verified.jsonl", [u, w_ui, ok, snap, ok, say_img])
u_dl = {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<user_request>start a DEV LOOP</user_request>"}
u_relay = {"type": "USER_INPUT", "source": "USER_EXPLICIT",
           "content": "[T3 Code: the agent in T3 thread \"abc\" sent this message, not the user.]\n\nstart a dev loop"}
say_dl = {"type": "PLANNER_RESPONSE", "content": "I could run a dev loop."}
out_dl = {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 0.\nnotes on the dev loop"}
write_tr("dl-ui.jsonl", [u_dl, w_ui, ok, say_plain])
write_tr("dl-relay.jsonl", [u, u_relay, w_ui, ok, say_plain])
write_tr("dl-said.jsonl", [u, say_dl, w_ui, ok, say_plain])
write_tr("dl-output.jsonl", [u, run_chk, out_dl, w_ui, ok, say_plain])
write_tr("dl-unchecked.jsonl", [u_dl, w_py, ok, say_plain])
EOF

ag_payload() {
  "$PY" -c 'import json, sys
print(json.dumps({"conversationId": "a1", "transcriptPath": sys.argv[1], "cwd": "/private/tmp",
                  "terminationReason": sys.argv[2], "executionNum": int(sys.argv[3]),
                  "continuationActive": int(sys.argv[3]) > 1, "fullyIdle": True}))' "$1" "${2:-NO_TOOL_CALL}" "${3:-1}"
}
expect_h antigravity ".db path resolves and unchecked edit returns continue" continue "$(ag_payload "$AG/conversations/a1.db")"
expect_h antigravity "failing command (exit 1) returns continue" continue "$(ag_payload "$AG/brain/a1/.system_generated/logs/failed.jsonl")"
expect_h antigravity "passing command (exit 0) returns {}" silent "$(ag_payload "$AG/brain/a1/.system_generated/logs/passed.jsonl")"
expect_h antigravity "UI edit without visual check returns continue" continue "$(ag_payload "$AG/brain/a1/.system_generated/logs/ui-unverified.jsonl")"
expect_h antigravity "UI edit with snapshot but no embedded image returns continue" continue "$(ag_payload "$AG/brain/a1/.system_generated/logs/ui-no-embed.jsonl")"
expect_h antigravity "UI edit with snapshot and embedded image returns {}" silent "$(ag_payload "$AG/brain/a1/.system_generated/logs/ui-verified.jsonl")"
L="$AG/brain/a1/.system_generated/logs"
expect_h antigravity "UI edit in a dev loop returns {}" silent "$(ag_payload "$L/dl-ui.jsonl")"
expect_h antigravity "a dev loop in a T3 relay does not skip the UI gate" continue "$(ag_payload "$L/dl-relay.jsonl")"
expect_h antigravity "a dev loop said by the assistant does not skip the UI gate" continue "$(ag_payload "$L/dl-said.jsonl")"
expect_h antigravity "a dev loop in a tool output does not skip the UI gate" continue "$(ag_payload "$L/dl-output.jsonl")"
expect_h antigravity "a dev loop keeps the check of an edit" continue "$(ag_payload "$L/dl-unchecked.jsonl")"
expect_h antigravity "ERROR termination never continues" silent "$(ag_payload "$AG/conversations/a1.db" ERROR 1)"
expect_h antigravity "executionNum 2 still continues (2-bounce cap)" continue "$(ag_payload "$AG/conversations/a1.db" NO_TOOL_CALL 2)"
expect_h antigravity "executionNum 3 stops (cap reached)" silent "$(ag_payload "$AG/conversations/a1.db" NO_TOOL_CALL 3)"

new e1; entry Edit "$FX/r1/bin/x.py" e1; entry rejected x e1
expect "A an edit rejected in the permission prompt does not count" silent "$(payload "$T")"
new e2; entry Write "$FX/r1/bin/x.py" e2; entry denied x e2
expect "A an edit denied by a hook does not count" silent "$(payload "$T")"
new e3; entry Edit "$FX/r1/bin/x.py" e1; entry result ok e1; entry Edit "$FX/r1/bin/x.py" e2; entry rejected x e2
expect "A an applied edit before a rejected one still counts" block "$(payload "$T")"
new e4; entry Edit "$FX/r1/bin/x.py" e1; entry rejected x e1; entry Edit "$FX/r1/bin/x.py" e2; entry result ok e2
expect "A an applied edit after a rejected one counts" block "$(payload "$T")"

new c1; entry Edit "$FX/r2/src/y.c"
expect "both reasons give one block" block "$(payload "$T" "$DECIDE")"
says "both: the check" "Run \`make test\`"
says "both: the popup" "question popup"

BIG="$FX/big.jsonl"
"$PY" - "$BIG" "$FX/r1/bin/x.py" "$FX/r2/src/y.c" <<'EOF'
import json, sys
big, early, late = sys.argv[1:]
def use(name, inp):
    return json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": "t", "name": name, "input": inp}]}}) + "\n"
pad = use("Bash", {"command": "ls " + "x" * 900, "description": "pad"})
with open(big, "w") as fh:
    fh.write(use("Edit", {"file_path": early, "old_string": "a", "new_string": "b"}))
    for _ in range(31 * 1024 * 1024 // len(pad)):
        fh.write(pad)
    fh.write(use("Edit", {"file_path": late, "old_string": "a", "new_string": "b"}))
EOF
t0=$("$PY" -c 'import time; print(time.time())')
expect "cap: an edit beyond the last 30 MB is not seen, one inside is" block "$(payload "$BIG")"
t1=$("$PY" -c 'import time; print(time.time())')
says "cap: the late edit is named" "under $FX/r2 after"
lacks "cap: the early edit is cut off" "under $FX/r1"
secs=$("$PY" -c "print('%.2f' % ($t1 - $t0))")
if "$PY" -c "import sys; sys.exit(0 if $secs < 5 else 1)"; then pass "cap: a 31 MB transcript took ${secs}s"
else fail "cap: a 31 MB transcript took ${secs}s, over 5s"; fi

new end0
for msg in "$DONE" "All done.

$SETTLE
" "Fixed it.

1. Read the verdict." "Fixed it.

That settles this thread ✅" "Ported it.

1. Run the build:
   \`\`\`fish
   make
   \`\`\`
2. Decide on the flag.
   The old one still works.
3. Merge it:
\`\`\`fish
git merge x
\`\`\`" "Done.

1. Send the brief to the other agent.
2. **Run** the deck.
   1. nested
   2. items"; do
  expect "E ends well: $(printf '%s' "$msg" | tail -1 | cut -c1-30)" silent "$(payload "$T" "$msg")"
done

for msg in "All done." "Fixed it.

- Run the build." "Fixed it.

1. Run the build.
3. Read the log." "Fixed it.

2. Run the build.
3. Read the log." "Fixed it.

1. Run the build.

Let me know how it goes." "That settles this thread ✅️

1. Run the build." "Fixed it.

That settles this thread ✅️ for now." "Fixed it.
That settles this thread ✅️

More text." "Fixed it.

\`\`\`
1. Run the build.
\`\`\`" "Fixed it.

1. Run the build.

## Notes"; do
  expect "E ends badly: $(printf '%s' "$msg" | tail -1 | cut -c1-30)" block "$(payload "$T" "$msg")"
done
says "E the reason quotes the settle line" "$SETTLE"
says "E the reason asks for a numbered list" "numbered list"
says "E the reason asks whether the thread is settled" "whether this thread is settled"
expect "E a list and the settle line" block "$(payload "$T" "That settles this thread ✅️

1. Run the build.")"
says "E it names the settle line above the list" "also says"
expect "E a skipped number" block "$(payload "$T" "Fixed it.

1. Run the build.
3. Read the log.")"
says "E it names the skipped number" "1, 3"

expect "E applies in bypass" block "$(payload "$T" "All done." bypassPermissions)"
expect "E applies in a top-level T3 thread" block "$(payload "$T" "All done.")" T3CODE_THREAD_ID=thread:abc
expect "E is skipped for a subagent" silent "$(payload "$T" "All done." auto 0 agent-1)"
expect "E is skipped in a delegated child" silent "$(payload "$T" "All done.")" T3CODE_THREAD_ID=thread:delegated-task:abc
expect "E is skipped when HANDOVER_GATE_CHILD_CHECK says child" silent "$(payload "$T" "All done.")" \
  HANDOVER_GATE_CHILD_CHECK="$FX/child-yes.sh"
expect "E applies when HANDOVER_GATE_CHILD_CHECK says top level" block "$(payload "$T" "All done.")" \
  HANDOVER_GATE_CHILD_CHECK="$FX/child-no.sh"
expect "E an empty message is skipped" silent "$(payload "$T" "")"
expect "E a missing message is skipped" silent \
  "$("$PY" -c 'import json, sys; print(json.dumps({"session_id": "s", "transcript_path": sys.argv[1], "cwd": "/private/tmp"}))' "$T")"
new end1; entry human "start a dev loop"
expect "E is skipped in a dev loop" silent "$(payload "$T" "All done.")"
new end2
expect "E the first stop is sent back" block "$(payload "$T" "All done.")"
END_REASON="$REASON"
entry feedback "$END_REASON"; entry say "All done."
expect "E the second stop is sent back too" block "$(payload "$T" "All done." auto 1)"
entry feedback "$END_REASON"; entry say "All done."
expect "E the third stop passes after two bounces" silent "$(payload "$T" "All done." auto 1)"
new end3; entry Edit "$FX/r1/bin/x.py"
expect "E joins the check of an edit in one block" block "$(payload "$T" "All done.")"
says "E joined: the check" "Run \`bin/check --changed\`"
says "E joined: the ending" "whether this thread is settled"

printf 'echo https://box.tail0.ts.net/\n' > "$FX/origin.sh"; printf 'exit 1\n' > "$FX/origin-none.sh"
ORIGIN="HANDOVER_GATE_REMOTE_ORIGIN=$FX/origin.sh"
new loop0
expect "L a loopback link is sent back" block "$(payload "$T" "Open http://localhost:8137/catalog/ to test it.

$SETTLE")" "$ORIGIN"
says "L it names the loopback link" "http://localhost:8137/catalog/"
says "L it gives the same page on the remote origin" "https://box.tail0.ts.net:8137/catalog/"
lacks "L it leaves the ending alone" "whether this thread is settled"
for msg in "Served on 127.0.0.1:8138." "See http://127.0.0.1:8138/ now." "Listening at localhost:3000." \
  "Open [the page](http://localhost:5173/a?b=1)." "At http://[::1]:5173/x." "At \`http://0.0.0.0:8000\`."; do
  expect "L sent back: $msg" block "$(payload "$T" "$msg

$SETTLE")" "$ORIGIN"
done
for msg in "Open https://box.tail0.ts.net:8137/catalog/ to test it." "The server listens on localhost only." \
  "Run it:

\`\`\`fish
curl http://localhost:8137/
\`\`\`" "See http://localhost.example.com:80/ for it." "See https://example.org/catalog/."; do
  expect "L passes: $(printf '%s' "$msg" | head -1 | cut -c1-40)" silent "$(payload "$T" "$msg

$SETTLE")" "$ORIGIN"
done
LOOP="Open http://localhost:8137/ to test it.

$SETTLE"
expect "L with an empty origin command a loopback link passes" silent "$(payload "$T" "$LOOP")" HANDOVER_GATE_REMOTE_ORIGIN=
expect "L an origin command that fails lets it pass" silent "$(payload "$T" "$LOOP")" \
  HANDOVER_GATE_REMOTE_ORIGIN="$FX/origin-none.sh"
expect "L is skipped in a delegated child" silent "$(payload "$T" "$LOOP")" "$ORIGIN" \
  T3CODE_THREAD_ID=thread:delegated-task:abc
expect "L is skipped for a subagent" silent "$(payload "$T" "$LOOP" auto 0 agent-1)" "$ORIGIN"
new loop1; entry human "start a dev loop"
expect "L applies in a dev loop" block "$(payload "$T" "$LOOP")" "$ORIGIN"

"$PY" - "$CX" <<'EOF'
import json, os, sys
cx = sys.argv[1]
def write_rollout(name, rows):
    with open(os.path.join(cx, name), "w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
umsg = {"type": "event_msg", "payload": {"type": "item_completed", "item": {"type": "UserMessage", "content": [{"type": "text", "text": "what is X?"}]}}}
write_rollout("talk.jsonl", [{"type": "session_meta", "payload": {"id": "cx2", "source": "vscode"}}, umsg])
write_rollout("talk-exec.jsonl", [{"type": "session_meta", "payload": {"id": "cx3", "source": "exec"}}, umsg])
fx = os.path.dirname(cx)
same = {"type": "response_item", "payload": {"type": "function_call", "call_id": "m1", "name": "exec_command",
        "arguments": json.dumps({"cmd": "sed -i '' 's/a/b/' %s/r1/bin/x.py && bin/check --changed" % fx})}}
same_ok = {"type": "response_item", "payload": {"type": "function_call_output", "call_id": "m1",
           "output": "Process exited with code 0\nOK"}}
write_rollout("same-command.jsonl", [{"type": "session_meta", "payload": {"id": "cx4", "source": "vscode"}}, umsg,
                                     same, same_ok])
EOF
expect_h codex "E a message that ends with neither is sent back" block "$(payload "$CX/talk.jsonl" "X is Y.")"
says "E codex: the reason quotes the settle line" "$SETTLE"
expect_h codex "E a settled message passes" silent "$(payload "$CX/talk.jsonl")"
expect_h codex "E a numbered list passes" silent "$(payload "$CX/talk.jsonl" "X is Y.

1. Read the note.")"
expect_h codex "E an unattended run is skipped" silent "$(payload "$CX/talk-exec.jsonl" "X is Y.")"
expect_h codex "a check in the same command as the edit counts" silent "$(payload "$CX/same-command.jsonl")"

"$PY" - "$L" <<'EOF'
import json, os, sys
logs = sys.argv[1]
u = {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<user_request>what is X?</user_request>"}
for name, text in (("talk.jsonl", "X is Y."), ("talk-settled.jsonl", "X is Y.\n\nThat settles this thread \u2705\ufe0f"),
                   ("talk-list.jsonl", "X is Y.\n\n1. Read the note.")):
    with open(os.path.join(logs, name), "w") as fh:
        for r in (u, {"type": "PLANNER_RESPONSE", "content": text}):
            fh.write(json.dumps(r) + "\n")
EOF
expect_h antigravity "E a message that ends with neither returns continue" continue "$(ag_payload "$L/talk.jsonl")"
says "E antigravity: the reason quotes the settle line" "$SETTLE"
expect_h antigravity "E a settled message returns {}" silent "$(ag_payload "$L/talk-settled.jsonl")"
expect_h antigravity "E a numbered list returns {}" silent "$(ag_payload "$L/talk-list.jsonl")"

[ $FAIL -eq 0 ] && echo "all handover-gate tests passed" || { echo "handover-gate tests FAILED"; exit 1; }
