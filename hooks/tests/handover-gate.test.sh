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

WEB="$FX/home/plainweb"
mkdir -p "$FX/repo/bin" "$FX/plain" "$WEB/src" "$WEB/tests"
printf '# repo\n\nSome rules.\n\nVerify: `bin/check --changed`\n' > "$FX/repo/AGENTS.md"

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
else:
    e = use(kind, {"file_path": arg, "old_string": "a", "new_string": "b", "content": "c"})
print(json.dumps(e))' "$1" "$2" "${3:-t}" >> "$T"
}
new() { T="$FX/t-$1.jsonl"; : > "$T"; entry human "please do the work"; }
DONE="All done."

payload() {
  "$PY" -c 'import json, sys
print(json.dumps({"session_id": "handover-gate-test", "transcript_path": sys.argv[1], "cwd": "/private/tmp",
                  "permission_mode": sys.argv[3], "hook_event_name": "Stop", "stop_hook_active": sys.argv[4] == "1",
                  "agent_id": sys.argv[5] or None, "last_assistant_message": sys.argv[2]}))' \
    "$1" "${2:-$DONE}" "${3:-auto}" "${4:-0}" "${5:-}"
}

expect() {
  local label="$1" want="$2" body="$3" out rc got; shift 3
  out="$(printf '%s' "$body" | env -u T3CODE_THREAD_ID -u HANDOVER_GATE_UI_SEGMENTS -u HANDOVER_GATE_CHILD_CHECK -u HANDOVER_GATE_REMOTE_ORIGIN -u HANDOVER_GATE_SELF_COMMIT HOME="$FX/home" "$@" "$PY" -I "$SUT")"; rc=$?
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

new a1; entry Edit "$FX/repo/bin/x.py"; entry result ok
expect "A an edit without a run of the check passes" silent "$(payload "$T")"

new s1; entry Edit "$WEB/index.html"
expect "stop_hook_active is silent" silent "$(payload "$T" "All done." auto 1)"
expect "agent_id set is silent" silent "$(payload "$T" "All done." auto 0 agent-123)"
expect "a missing transcript is silent" silent "$(payload "$FX/none.jsonl" "All done.")"
cp "$T" "$FX/locked.jsonl" && chmod 000 "$FX/locked.jsonl"
expect "an unreadable transcript is silent" silent "$(payload "$FX/locked.jsonl" "All done.")"
expect "a folder as transcript is silent" silent "$(payload "$FX" "All done.")"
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
says "B the reason asks only for a decision that blocks work now" "blocks your work now"
says "B the reason keeps the other decisions in the list" "Leave every other decision in the list"

for msg in "I decided whether to use X by reading the code." \
           "Next we still need to Decide whether to merge, which I did." \
           "You can say whether it works later, nothing is pending." \
           "The function tests whether the flag is set."; do
  expect "B near miss: $(printf '%s' "$msg" | cut -c1-40)" silent "$(payload "$T" "$msg")"
done

DECIDE="Done.

1. Decide whether the flag stays."
expect "B silent in bypass" silent "$(payload "$T" "$DECIDE" bypassPermissions)"
expect "B silent in a delegated child" silent "$(payload "$T" "$DECIDE")" T3CODE_THREAD_ID=thread:delegated-task:abc
PLAIN="$T"; new b-told; entry feedback "Your hand-over leaves a decision to the user in text. Use the question popup."; entry say "Kept."
expect "B a decision left in the list is refused once in a turn" silent "$(payload "$T" "$DECIDE")"
T="$PLAIN"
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

new t1; entry Edit "$WEB/index.html"; entry human "what does X mean?"
expect "T an edit of an earlier turn does not count" silent "$(payload "$T")"
new t2; entry human "what does X mean?"; entry Edit "$WEB/index.html"
expect "T an edit of the current turn counts" block "$(payload "$T")"
for kind in $NOT_TYPED_KINDS meta; do
  new "t-$kind"; entry Edit "$WEB/index.html"; entry "$kind" x
  expect "T a $kind entry keeps the edit before it in the turn" block "$(payload "$T")"
done

new k0; entry Edit "$WEB/index.html"
expect "K the first stop is blocked" block "$(payload "$T")"
GATE_REASON="$REASON"
new k0b; entry Edit "$WEB/index.html"; entry feedback "$GATE_REASON"; entry say "Still working."
expect "K the second stop is blocked too (2-bounce cap)" block "$(payload "$T" "$DONE" auto 1)"
new k0c; entry Edit "$WEB/index.html"; entry feedback "$GATE_REASON"; entry say "Trying."; entry feedback "$GATE_REASON"; entry say "Cannot run."
expect "K the third stop passes after two bounces" silent "$(payload "$T" "$DONE" auto 1)"
new k1; entry Edit "$WEB/index.html"; entry feedback "$GATE_REASON"; entry say "Trying."; entry feedback "$GATE_REASON"; entry say "The page cannot open here."
entry task-note x
expect "K an edit sent back twice is not counted on a later turn no person started" silent "$(payload "$T")"
new k2; entry Edit "$WEB/index.html"; entry feedback "$GATE_REASON"; entry feedback "$GATE_REASON"; entry say "Fixing."; entry Edit "$WEB/index.html"
expect "K an edit after the second feedback counts" block "$(payload "$T")"
new k3; entry Edit "$WEB/index.html"; entry feedback "$GATE_REASON"; entry feedback "$GATE_REASON"; entry say "Noted."; entry peer x
entry Edit "$WEB/footer.html"
expect "K an edit of another file after the second feedback counts" block "$(payload "$T")"
says "K it names that file" "footer.html"
lacks "K it leaves out the file sent back twice" "index.html"
new k4; entry Edit "$WEB/index.html"
entry feedback "Your hand-over leaves a decision to the user in text. Ask it with the question popup."; entry task-note x
expect "K feedback on a decision in text keeps the edit" block "$(payload "$T")"
new k5; entry Edit "$WEB/index.html"; entry feedback "Stop probe: send one more line."; entry task-note x
expect "K feedback of another Stop hook keeps the edit" block "$(payload "$T")"
new k6; entry Edit "$WEB/index.html"; entry meta "$GATE_REASON"; entry meta "$GATE_REASON"; entry task-note x
expect "K a meta entry that is not Stop hook feedback keeps the edit" block "$(payload "$T")"

UI_IMG="Fixed the button alignment.

![Desktop](/tmp/ui-evidence/after.png)"
UI_VID="Updated the orbit animation.

![Walkthrough](/tmp/ui-evidence/walk.mp4)"

new ui1; entry Edit "$WEB/index.html"
expect "C UI edit without visual check blocks" block "$(payload "$T")"
says "C reason mentions UI visual verification" "UI files"
new ui2; entry Edit "$WEB/src/styles.css"
entry tool '{"name":"mcp__t3-code__preview_snapshot","input":{"includeImage":true,"save":true}}' p1; entry result ok p1
expect "C UI edit with snapshot but no embedded image blocks" block "$(payload "$T" "$DONE")"
says "C reason asks to embed screenshot or video" "embed"
new ui3; entry Edit "$WEB/src/styles.css"
entry tool '{"name":"mcp__t3-code__preview_snapshot","input":{"includeImage":true}}' p1; entry result ok p1
expect "C UI edit with snapshot and embedded image passes" silent "$(payload "$T" "$UI_IMG")"
new ui4; entry Edit "$WEB/src/app.tsx"
entry tool '{"name":"mcp__t3-code__preview_snapshot","input":{"includeImage":false}}' p1; entry result ok p1
expect "C text-only preview_snapshot without includeImage or save does not count" block "$(payload "$T" "$UI_IMG")"
new ui5; entry Edit "$WEB/src/app.tsx"
entry tool '{"name":"mcp__t3-code__preview_recording_stop","input":{"id":"r1"}}' p1; entry result ok p1
expect "C preview_recording_stop with embedded video passes" silent "$(payload "$T" "$UI_VID")"
new ui6a; entry Edit "$WEB/src/app.tsx"
entry tool '{"name":"mcp__t3-code__device_screenshot","input":{"hostId":"local"}}' p1; entry result ok p1
expect "C device_screenshot with embedded image passes" silent "$(payload "$T" "$UI_IMG")"
new ui6b; entry Edit "$WEB/src/app.tsx"
entry bash "video-contact-sheet /tmp/a.mp4" p1; entry result ok p1
expect "C video-contact-sheet with embedded video passes" silent "$(payload "$T" "$UI_VID")"
new ui6c; entry Edit "$WEB/src/app.tsx"
entry tool '{"name":"Read","input":{"file_path":"/tmp/ui-evidence/sheet.png"}}' p1; entry result ok p1
expect "C Read of an image with embedded image passes" silent "$(payload "$T" "$UI_IMG")"
new ui7
entry tool '{"name":"mcp__t3-code__preview_snapshot","input":{"includeImage":true}}' p1; entry result ok p1
entry Edit "$WEB/index.html"
expect "C visual check before last UI edit still blocks" block "$(payload "$T" "$UI_IMG")"
new ui8; entry Edit "$WEB/index.html"
entry tool '{"name":"mcp__t3-code__html_render","input":{"html":"<h1>ok</h1>"}}' p1; entry result ok p1
expect "C html_render after UI edit satisfies both evidence and display" silent "$(payload "$T" "$DONE")"
new ui9; entry Edit "$WEB/src/app.test.tsx"; entry Edit "$WEB/tests/ui.spec.ts"
expect "C UI test files do not trigger UI gate" silent "$(payload "$T")"
new ui9b; entry Edit "$WEB/src/load-time.mjs"
expect "C an .mjs file in a UI folder does not trigger UI gate" silent "$(payload "$T")"
for folder in scripts perf tools probe; do
  new "ui9-$folder"; entry Edit "$WEB/src/$folder/page.js"; entry Edit "$WEB/$folder/report.html"
  expect "C files in a $folder folder do not trigger UI gate" silent "$(payload "$T")"
done
new ui9c; entry Edit "$WEB/src/page.js"
expect "C a .js file in a UI folder triggers UI gate" block "$(payload "$T")"
new ui10; entry Edit "$FX/scratch-page/index.html"
expect "C scratch HTML outside a repo does not trigger UI gate" silent "$(payload "$T")"
new ui11; entry Edit "$WEB/index.html"
expect "C UI gate is skipped in a delegated child" silent "$(payload "$T")" T3CODE_THREAD_ID=thread:delegated-task:abc
new ui13; entry Edit "$WEB/index.html"; entry ask "Keep old nav?"
expect "C UI gate is silent when turn asked a question" silent "$(payload "$T")"
new ui14; entry bash $'cat > '"$WEB"$'/index.html <<'"'"'EOF'"'"'\n<h1>hi</h1>\nEOF'
expect "C Bash edit to UI file triggers UI gate" block "$(payload "$T")"
new ui15; entry Edit "$WEB/index.html"
expect "C UI gate applies in bypass mode" block "$(payload "$T" "$DONE" bypassPermissions)"
new ui16; entry MultiEdit "$WEB/index.html"
expect "C MultiEdit counts" block "$(payload "$T")"
ln -s "$WEB" "$FX/plain/linked"
new ui17; entry Edit "$FX/plain/linked/index.html"
expect "C an edit through a linked folder counts by its target" block "$(payload "$T")"

for cmd in "sed -i '' 's/a/b/' $WEB/index.html" "echo '<p>x</p>' >> $WEB/index.html" \
           "printf '<p>x</p>' | tee $WEB/index.html"; do
  new be1; entry bash "$cmd"
  expect "C a shell command counts as an edit: $(printf '%s' "$cmd" | cut -c1-25)" block "$(payload "$T")"
done
new be2; entry bash "sed -i '' 's/a/b/' $WEB/index.html && video-contact-sheet /tmp/a.mp4"
expect "C a visual check in the same command as the edit counts" silent "$(payload "$T" "$UI_VID")"
new be3; entry bash "sed -i '' 's/a/b/' $WEB/index.html" b1; entry rejected x b1
expect "C a rejected shell edit does not count" silent "$(payload "$T")"

for msg in "PreToolUse:Bash hook error: denied" $'Exit code 1\nno such file'; do
  new vf1; entry Edit "$WEB/index.html"; entry bash "video-contact-sheet /tmp/a.mp4" b1; entry error "$msg" b1
  expect "C a visual check that failed does not count: $(printf '%s' "$msg" | head -1)" block "$(payload "$T" "$UI_VID")"
done
new vf2; entry Edit "$WEB/index.html"; entry bash "video-contact-sheet /tmp/a.mp4" b1; entry rejected x b1
entry bash "video-contact-sheet /tmp/a.mp4" b2; entry result ok b2
expect "C a visual check after a rejected one counts" silent "$(payload "$T" "$UI_VID")"

for typed in "let us start a dev loop on the nav" "Dev-Loop please" "/dev-loop fix the header" "DEV LOOP"; do
  new dl1; entry human "$typed"; entry Edit "$WEB/index.html"
  expect "C UI gate is skipped in a dev loop: $typed" silent "$(payload "$T")"
done
new dl2; entry human-blocks "/dev-loop"; entry Edit "$WEB/src/app.tsx"
expect "C a dev loop typed as text blocks skips the UI gate" silent "$(payload "$T")"
new dl3; entry t3-human "start a dev loop"; entry Edit "$WEB/index.html"
expect "C a dev loop typed in T3 Code skips the UI gate" silent "$(payload "$T")"
new dl4; entry human "start a dev loop"; entry Edit "$WEB/index.html"; entry human "now the footer"
entry Edit "$WEB/index.html"
expect "C a dev loop asked in an earlier turn still skips the UI gate" silent "$(payload "$T")"
new dl5; entry human "start a development loop"; entry Edit "$WEB/index.html"
expect "C UI gate applies without the dev loop phrase" block "$(payload "$T")"
new dl6; entry say "I could run a dev loop."; entry Edit "$WEB/index.html"
expect "C a dev loop said by the assistant does not skip the UI gate" block "$(payload "$T")"
new dl7; entry bash "cat notes" b1; entry result "notes on the dev loop" b1; entry Edit "$WEB/index.html"
expect "C a dev loop in a tool result does not skip the UI gate" block "$(payload "$T")"
for kind in meta t3-relay delegated peer; do
  new "dl-$kind"; entry "$kind" "start a dev loop"; entry Edit "$WEB/index.html"
  expect "C a dev loop in a $kind entry does not skip the UI gate" block "$(payload "$T")"
done
new dl10; entry human "$(printf 'fix the header\n<system-reminder>\n- dev-loop: small changes\n</system-reminder>')"
entry Edit "$WEB/index.html"
expect "C a dev loop named in a reminder does not skip the UI gate" block "$(payload "$T")"
new dl11; entry human "$(printf '<system-reminder>\nthe skills\n</system-reminder>\nstart a dev loop')"
entry Edit "$WEB/index.html"
expect "C a dev loop typed next to a reminder skips the UI gate" silent "$(payload "$T")"
new dl9; entry human "start a dev loop"; entry Edit "$WEB/index.html"
expect "B applies in a dev loop" block "$(payload "$T" "$DECIDE")"
says "B in a dev loop it points at the popup" "question popup"

mkdir -p "$FX/home/my-site"
new env1; entry Edit "$FX/home/my-site/main.js"
expect "C a script outside the UI folders is no UI file" silent "$(payload "$T")"
expect "C HANDOVER_GATE_UI_SEGMENTS adds UI folders" block "$(payload "$T")" HANDOVER_GATE_UI_SEGMENTS="docs, My-Site"
says "C the added folder gives a UI reason" "UI files"
printf '[ "$1" = handover-gate-test ]\n' > "$FX/child-yes.sh"; printf 'exit 1\n' > "$FX/child-no.sh"
new env2; entry Edit "$WEB/index.html"
expect "C HANDOVER_GATE_CHILD_CHECK exiting 0 for the session skips the UI gate" silent "$(payload "$T")" \
  HANDOVER_GATE_CHILD_CHECK="$FX/child-yes.sh"
expect "C HANDOVER_GATE_CHILD_CHECK exiting 1 keeps the UI gate" block "$(payload "$T")" \
  HANDOVER_GATE_CHILD_CHECK="$FX/child-no.sh"
expect "C HANDOVER_GATE_CHILD_CHECK naming a missing file keeps the UI gate" block "$(payload "$T")" \
  HANDOVER_GATE_CHILD_CHECK="$FX/none.sh"

expect_h() {
  local harness="$1" label="$2" want="$3" body="$4" out rc got; shift 4
  out="$(printf '%s' "$body" | env -u T3CODE_THREAD_ID -u HANDOVER_GATE_UI_SEGMENTS -u HANDOVER_GATE_CHILD_CHECK -u HANDOVER_GATE_REMOTE_ORIGIN -u HANDOVER_GATE_SELF_COMMIT HOME="$FX/home" "$@" "$PY" -I "$SUT" --harness "$harness")"; rc=$?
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
cmd_call = {"type": "response_item", "payload": {"type": "function_call", "call_id": "c2", "name": "exec_command",
            "arguments": json.dumps({"cmd": "video-contact-sheet /tmp/a.mp4"})}}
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
      {"text": "UI files changed after your last visual check (index.html)."}]}}}

write_rollout("ui-failed.jsonl", [meta, umsg, patch_ui, patch_ui_ok, cmd_call, cmd_fail])
write_rollout("ui-passed.jsonl", [meta, umsg, patch_ui, patch_ui_ok, cmd_call, cmd_ok])
write_rollout("ui-unverified.jsonl", [meta, umsg, patch_ui, patch_ui_ok])
write_rollout("ui-verified.jsonl", [meta, umsg, patch_ui, patch_ui_ok, snap_call, snap_ok])
write_rollout("ui-subagent.jsonl", [sub_meta, umsg, patch_ui, patch_ui_ok])
write_rollout("ui-exec.jsonl", [{"type": "session_meta", "payload": {"id": "cx3", "source": "exec"}}, umsg, patch_ui, patch_ui_ok])
write_rollout("bounce1.jsonl", [meta, umsg, patch_ui, patch_ui_ok, fb])
write_rollout("bounce2.jsonl", [meta, umsg, patch_ui, patch_ui_ok, fb, fb])

fc_ui = {"type": "event_msg", "payload": {"type": "item_completed", "item": {
    "type": "FileChange", "id": "exec-u1", "status": "completed",
    "changes": {"%s/home/plainweb/index.html" % fx: {"type": "update", "move_path": None}}}}}
ce_fail = {"type": "event_msg", "payload": {"type": "item_completed", "item": {
    "type": "CommandExecution", "id": "exec-2", "status": "failed", "exit_code": 1,
    "command": ["/bin/zsh", "-lc", "video-contact-sheet /tmp/a.mp4"], "cwd": "file://" + fx}}}
ce_ok = {"type": "event_msg", "payload": {"type": "item_completed", "item": {
    "type": "CommandExecution", "id": "exec-3", "status": "completed", "exit_code": 0,
    "command": ["/bin/zsh", "-lc", "video-contact-sheet /tmp/a.mp4"], "cwd": "file://" + fx}}}
mcp_snap = {"type": "event_msg", "payload": {"type": "item_completed", "item": {
    "type": "McpToolCall", "id": "exec-s1", "status": "completed",
    "server": "t3-code", "tool": "preview_snapshot", "arguments": {"includeImage": True}}}}

write_rollout("exec-ui-failed.jsonl", [meta, umsg, fc_ui, ce_fail])
write_rollout("exec-ui-passed.jsonl", [meta, umsg, fc_ui, ce_ok])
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
EOF

expect_h codex "UI patch with a failing visual check (exit 1) blocks" block "$(payload "$CX/ui-failed.jsonl" "$UI_VID")"
expect_h codex "UI patch with a passing visual check (exit 0) allows" silent "$(payload "$CX/ui-passed.jsonl" "$UI_VID")"
expect_h codex "UI patch without visual check blocks" block "$(payload "$CX/ui-unverified.jsonl")"
expect_h codex "UI patch with snapshot and embedded image allows" silent "$(payload "$CX/ui-verified.jsonl" "$UI_IMG")"
expect_h codex "UI patch in Codex subagent rollout skips UI gate" silent "$(payload "$CX/ui-subagent.jsonl")"
expect_h codex "UI patch in an unattended run skips UI gate" silent "$(payload "$CX/ui-exec.jsonl")"
expect_h codex "second stop after 1 HookPrompt bounce still blocks" block "$(payload "$CX/bounce1.jsonl" "$DONE" auto 1)"
expect_h codex "third stop after 2 HookPrompt bounces allows" silent "$(payload "$CX/bounce2.jsonl" "$DONE" auto 1)"
expect_h codex "FileChange with failing CommandExecution (exit_code 1) blocks" block "$(payload "$CX/exec-ui-failed.jsonl" "$UI_VID")"
expect_h codex "FileChange with passing CommandExecution (exit_code 0) allows" silent "$(payload "$CX/exec-ui-passed.jsonl" "$UI_VID")"
expect_h codex "FileChange UI edit without visual check blocks" block "$(payload "$CX/exec-ui-unverified.jsonl")"
expect_h codex "FileChange UI edit with McpToolCall snapshot and embedded image allows" silent "$(payload "$CX/exec-ui-verified.jsonl" "$UI_IMG")"
expect_h codex "UI patch in a dev loop typed as a UserMessage skips UI gate" silent "$(payload "$CX/dl-item.jsonl")"
expect_h codex "FileChange UI edit in a dev loop skips UI gate" silent "$(payload "$CX/dl-exec.jsonl")"
expect_h codex "UI patch in a dev loop typed as a user message skips UI gate" silent "$(payload "$CX/dl-message.jsonl")"
expect_h codex "a dev loop in the environment context does not skip UI gate" block "$(payload "$CX/dl-context.jsonl")"
expect_h codex "a dev loop in a T3 relay does not skip UI gate" block "$(payload "$CX/dl-relay.jsonl")"
expect_h codex "a dev loop in a tool output does not skip UI gate" block "$(payload "$CX/dl-output.jsonl")"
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
w_new = {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "write_file", "args": {"Path": json.dumps(fx + "/home/plainweb/index.html")}}]}
ok = {"type": "GENERIC", "status": "DONE", "content": "Created file."}
run_chk = {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command", "args": {"CommandLine": json.dumps("video-contact-sheet /tmp/a.mp4")}}]}
exit1 = {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 1.\nFAIL"}
exit0 = {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 0.\nOK"}
w_ui = {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": json.dumps(fx + "/home/plainweb/index.html")}}]}
snap = {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "mcp_t3-code_tool_call", "args": {"name": json.dumps("preview_snapshot"), "arguments": json.dumps({"includeImage": True})}}]}
say_plain = {"type": "PLANNER_RESPONSE", "content": "All done."}
say_img = {"type": "PLANNER_RESPONSE", "content": "Fixed.\n\n![Desktop](/tmp/ui-evidence/after.png)"}

write_tr("transcript.jsonl", [u, w_new, ok, say_plain])
write_tr("failed.jsonl", [u, w_ui, ok, run_chk, exit1, say_img])
write_tr("passed.jsonl", [u, w_ui, ok, run_chk, exit0, say_img])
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
EOF

ag_payload() {
  "$PY" -c 'import json, sys
print(json.dumps({"conversationId": "a1", "transcriptPath": sys.argv[1], "cwd": "/private/tmp",
                  "terminationReason": sys.argv[2], "executionNum": int(sys.argv[3]),
                  "continuationActive": int(sys.argv[3]) > 1, "fullyIdle": True}))' "$1" "${2:-NO_TOOL_CALL}" "${3:-1}"
}
expect_h antigravity ".db path resolves and a new UI file without visual check returns continue" continue "$(ag_payload "$AG/conversations/a1.db")"
expect_h antigravity "UI edit with a failing visual check (exit 1) returns continue" continue "$(ag_payload "$AG/brain/a1/.system_generated/logs/failed.jsonl")"
expect_h antigravity "UI edit with a passing visual check (exit 0) returns {}" silent "$(ag_payload "$AG/brain/a1/.system_generated/logs/passed.jsonl")"
expect_h antigravity "UI edit without visual check returns continue" continue "$(ag_payload "$AG/brain/a1/.system_generated/logs/ui-unverified.jsonl")"
expect_h antigravity "UI edit with snapshot but no embedded image returns continue" continue "$(ag_payload "$AG/brain/a1/.system_generated/logs/ui-no-embed.jsonl")"
expect_h antigravity "UI edit with snapshot and embedded image returns {}" silent "$(ag_payload "$AG/brain/a1/.system_generated/logs/ui-verified.jsonl")"
L="$AG/brain/a1/.system_generated/logs"
expect_h antigravity "UI edit in a dev loop returns {}" silent "$(ag_payload "$L/dl-ui.jsonl")"
expect_h antigravity "a dev loop in a T3 relay does not skip the UI gate" continue "$(ag_payload "$L/dl-relay.jsonl")"
expect_h antigravity "a dev loop said by the assistant does not skip the UI gate" continue "$(ag_payload "$L/dl-said.jsonl")"
expect_h antigravity "a dev loop in a tool output does not skip the UI gate" continue "$(ag_payload "$L/dl-output.jsonl")"
expect_h antigravity "ERROR termination never continues" silent "$(ag_payload "$AG/conversations/a1.db" ERROR 1)"
expect_h antigravity "executionNum 2 still continues (2-bounce cap)" continue "$(ag_payload "$AG/conversations/a1.db" NO_TOOL_CALL 2)"
expect_h antigravity "executionNum 3 stops (cap reached)" silent "$(ag_payload "$AG/conversations/a1.db" NO_TOOL_CALL 3)"

new e1; entry Edit "$WEB/index.html" e1; entry rejected x e1
expect "C an edit rejected in the permission prompt does not count" silent "$(payload "$T")"
new e2; entry Write "$WEB/index.html" e2; entry denied x e2
expect "C an edit denied by a hook does not count" silent "$(payload "$T")"
new e3; entry Edit "$WEB/index.html" e1; entry result ok e1; entry Edit "$WEB/index.html" e2; entry rejected x e2
expect "C an applied edit before a rejected one still counts" block "$(payload "$T")"
new e4; entry Edit "$WEB/index.html" e1; entry rejected x e1; entry Edit "$WEB/index.html" e2; entry result ok e2
expect "C an applied edit after a rejected one counts" block "$(payload "$T")"

new c1; entry Edit "$WEB/index.html"
expect "both reasons give one block" block "$(payload "$T" "$DECIDE")"
says "both: the visual check" "UI files"
says "both: the popup" "question popup"

BIG="$FX/big.jsonl"
"$PY" - "$BIG" "$WEB/early.html" "$WEB/late.html" <<'EOF'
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
says "cap: the late edit is named" "late.html"
lacks "cap: the early edit is cut off" "early.html"
secs=$("$PY" -c "print('%.2f' % ($t1 - $t0))")
if "$PY" -c "import sys; sys.exit(0 if $secs < 5 else 1)"; then pass "cap: a 31 MB transcript took ${secs}s"
else fail "cap: a 31 MB transcript took ${secs}s, over 5s"; fi

printf 'echo https://box.tail0.ts.net/\n' > "$FX/origin.sh"; printf 'exit 1\n' > "$FX/origin-none.sh"
ORIGIN="HANDOVER_GATE_REMOTE_ORIGIN=$FX/origin.sh"
new loop0
expect "L a loopback link is sent back" block "$(payload "$T" "Open http://localhost:8137/catalog/ to test it.")" "$ORIGIN"
says "L it names the loopback link" "http://localhost:8137/catalog/"
says "L it gives the same page on the remote origin" "https://box.tail0.ts.net:8137/catalog/"
for msg in "Served on 127.0.0.1:8138." "See http://127.0.0.1:8138/ now." "Listening at localhost:3000." \
  "Open [the page](http://localhost:5173/a?b=1)." "At http://[::1]:5173/x." "At \`http://0.0.0.0:8000\`."; do
  expect "L sent back: $msg" block "$(payload "$T" "$msg")" "$ORIGIN"
done
for msg in "Open https://box.tail0.ts.net:8137/catalog/ to test it." "The server listens on localhost only." \
  "Run it:

\`\`\`fish
curl http://localhost:8137/
\`\`\`" "See http://localhost.example.com:80/ for it." "See https://example.org/catalog/."; do
  expect "L passes: $(printf '%s' "$msg" | head -1 | cut -c1-40)" silent "$(payload "$T" "$msg")" "$ORIGIN"
done
LOOP="Open http://localhost:8137/ to test it."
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
fx = os.path.dirname(cx)
same = {"type": "response_item", "payload": {"type": "function_call", "call_id": "m1", "name": "exec_command",
        "arguments": json.dumps({"cmd": "sed -i '' 's/a/b/' %s/home/plainweb/index.html && video-contact-sheet /tmp/a.mp4" % fx})}}
same_ok = {"type": "response_item", "payload": {"type": "function_call_output", "call_id": "m1",
           "output": "Process exited with code 0\nOK"}}
write_rollout("same-command.jsonl", [{"type": "session_meta", "payload": {"id": "cx4", "source": "vscode"}}, umsg,
                                     same, same_ok])
EOF
expect_h codex "a visual check in the same command as the edit counts" silent "$(payload "$CX/same-command.jsonl" "$UI_VID")"

SELF="HANDOVER_GATE_SELF_COMMIT=the user is away"
COMMIT="Staged the port.

1. Commit the port.

\`\`\`fish
git -C /work/tree commit -m \"port the solver\"; and git -C /work/tree push origin HEAD
\`\`\`"
new g0
expect "G a git commit in a fenced block is sent back" block "$(payload "$T" "$COMMIT")" "$SELF"
COMMIT_REASON="$REASON"
says "G the value of HANDOVER_GATE_SELF_COMMIT is given as the reason" "but the user is away."
says "G it tells the agent to make the commit" "Make the commit yourself"
says "G it names the tool that reaches the parent thread" "\`t3_thread_send\` to your parent thread"
says "G it quotes the fenced line" "git -C /work/tree commit -m"
expect "G without the variable a git commit in a fenced block passes" silent "$(payload "$T" "$COMMIT")"
expect "G with an empty variable a git commit in a fenced block passes" silent "$(payload "$T" "$COMMIT")" \
  HANDOVER_GATE_SELF_COMMIT=
expect "G a hand-over that names the commit passes" silent \
  "$(payload "$T" "I committed the port as 1a2b3c4 and pushed it.")" "$SELF"
G_SENT_BACK=(
  $'```bash\ngit commit -m "port the solver"\n```'
  $'```\ncd /work/tree && git commit -am x\n```'
  $'~~~sh\ngit -c user.name=x --git-dir /a/.git commit\n~~~'
  $'```fish\ngit add -A; and git commit -m "port the solver\n\nIt is done."\n```'
  $'```console\n$ git commit\n```'
  $'1. Commit it.\n\n   ```fish\n   GIT_EDITOR=true /usr/bin/git commit --amend\n   ```'
  $'````zsh\ngit commit -F /tmp/message.txt\n````'
)
for msg in "${G_SENT_BACK[@]}"; do
  expect "G sent back: $(printf '%s' "$msg" | grep -m1 git | cut -c1-40)" block "$(payload "$T" "$msg")" "$SELF"
done
G_PASSES=(
  'Run git commit when the review is done.'
  'Run `git commit -m "port the solver"` when the review is done.'
  $'```fish\ngit -C /work/tree log --grep commit\ngit show commit\ngit commit-graph write\ngit push\n```'
  $'```diff\n-git add -u\n+git add -A\n git commit -m x\n```'
  $'````markdown\nRun it.\n\n```bash\ngit commit -m x\n```\n````'
  $'```bash\n# git commit is run by the daemon\necho "git commit"\nbin/check\n```'
  $'```python\nsubprocess.run(["git", "commit"])\n```'
)
for msg in "${G_PASSES[@]}"; do
  expect "G passes: $(printf '%s' "$msg" | grep -m1 git | cut -c1-40)" silent "$(payload "$T" "$msg")" "$SELF"
done

git init -q "$FX/tool"
printf 'git -C /work/tree add -A\ngit -C /work/tree commit -m "port the solver"\n' > "$FX/commits.zsh"
cp "$FX/commits.zsh" "$FX/tool/release.zsh"; cp "$FX/commits.zsh" "$FX/tool/replay.zsh"; cp "$FX/commits.zsh" "$FX/home/replay.zsh"
git -C "$FX/tool" add release.zsh
printf 'git -C /work/tree push\n' > "$FX/push.zsh"
printf 'git commit -m x\n\0\n' > "$FX/commits.bin"
for script in commits.zsh tool/replay.zsh home/replay.zsh; do
  expect "G sent back: a fenced line that runs the untracked script $script" block \
    "$(payload "$T" $'```fish\nzsh '"$FX/$script"$'\n```')" "$SELF"
done
says "G it quotes the line that runs the script" "zsh $FX/home/replay.zsh"
for script in push.zsh tool/release.zsh commits.bin none.zsh; do
  expect "G passes: a fenced line that runs $script" silent "$(payload "$T" $'```fish\nzsh '"$FX/$script"$'\n```')" "$SELF"
done

DENIED="Permission for this action was denied by the Claude Code auto mode classifier. Reason: [Unwanted Actions]. If you have other tasks that don't depend on this action, continue working on those."
new g-refused; entry bash "git -C /work/tree add -A && git -C /work/tree commit -m x" g1; entry error "$DENIED" g1
expect "G a thread without a parent passes after the permission check refused its commit" silent \
  "$(payload "$T" "$COMMIT")" "$SELF"
new g-rule; entry bash "git commit -m x" g1; entry error "Permission to use Bash with command git commit -m x has been denied." g1
expect "G a commit refused by a permission rule counts as well" silent "$(payload "$T" "$COMMIT")" "$SELF"
new g-hook; entry bash "git commit -m x" g1; entry error "PreToolUse:Bash hook error: Blocked by a hook." g1
expect "G a commit refused by a hook is sent back" block "$(payload "$T" "$COMMIT")" "$SELF"
new g-exit; entry bash "git commit -m x" g1; entry error $'Exit code 1\nnothing to commit' g1
expect "G a commit that failed is sent back" block "$(payload "$T" "$COMMIT")" "$SELF"
new g-rejected; entry bash "git commit -m x" g1; entry rejected x g1
expect "G a commit rejected by the user is sent back" block "$(payload "$T" "$COMMIT")" "$SELF"
new g-push; entry bash "git push origin HEAD" g1; entry error "$DENIED" g1
expect "G a refused command without a commit is sent back" block "$(payload "$T" "$COMMIT")" "$SELF"
new g-earlier; entry bash "git commit -m x" g1; entry error "$DENIED" g1; entry human "what is left?"
expect "G a commit refused in an earlier turn is sent back" block "$(payload "$T" "$COMMIT")" "$SELF"
T="$FX/t-g-started.jsonl"; : > "$T"; entry t3-relay "Port the solver."
entry bash "git commit -m x" g1; entry error "$DENIED" g1
expect "G a thread started by another thread is sent back after a refused commit" block "$(payload "$T" "$COMMIT")" "$SELF"
new g-relay; entry t3-relay "The port is staged."; entry bash "git commit -m x" g1; entry error "$DENIED" g1
expect "G a later message of another thread does not make a parent" silent "$(payload "$T" "$COMMIT")" "$SELF"

new g-child
expect "G is skipped in a delegated child" silent "$(payload "$T" "$COMMIT")" "$SELF" T3CODE_THREAD_ID=thread:delegated-task:abc
expect "G is skipped for a subagent" silent "$(payload "$T" "$COMMIT" auto 0 agent-1)" "$SELF"
expect "G applies in bypass mode" block "$(payload "$T" "$COMMIT" bypassPermissions)" "$SELF"
new g-b1; entry feedback "$COMMIT_REASON"; entry say "Trying."
expect "G the second stop is sent back too" block "$(payload "$T" "$COMMIT" auto 1)" "$SELF"
new g-b2; entry feedback "$COMMIT_REASON"; entry say "Trying."; entry feedback "$COMMIT_REASON"; entry say "It fails."
expect "G the third stop passes after two refusals" silent "$(payload "$T" "$COMMIT" auto 1)" "$SELF"

"$PY" - "$CX" "$L" <<'EOF'
import json, os, sys
cx, logs = sys.argv[1], sys.argv[2]
def write(folder, name, rows):
    with open(os.path.join(folder, name), "w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
write(cx, "plain.jsonl", [
    {"type": "session_meta", "payload": {"id": "cx5", "source": "vscode"}},
    {"type": "event_msg", "payload": {"type": "item_completed", "item": {
        "type": "UserMessage", "content": [{"type": "text", "text": "port it"}]}}}])
write(logs, "commit.jsonl", [
    {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<user_request>port it</user_request>"},
    {"type": "PLANNER_RESPONSE", "content": "Staged the port.\n\n```fish\ngit -C /work/tree commit -m x\n```"}])
EOF
expect_h codex "a git commit in a fenced block is sent back" block "$(payload "$CX/plain.jsonl" "$COMMIT")" "$SELF"
expect_h codex "without the variable a git commit in a fenced block passes" silent "$(payload "$CX/plain.jsonl" "$COMMIT")"
expect_h antigravity "a git commit in a fenced block returns continue" continue "$(ag_payload "$L/commit.jsonl")" "$SELF"
expect_h antigravity "without the variable a git commit in a fenced block returns {}" silent "$(ag_payload "$L/commit.jsonl")"

[ $FAIL -eq 0 ] && echo "all handover-gate tests passed" || { echo "handover-gate tests FAILED"; exit 1; }
