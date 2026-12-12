---
name: ui-verify
description: Use by default on nontrivial UI changes and on "verify the UI", "ui-verify", "test the UI", "check on mobile", "record a walkthrough", and "hunt for UI bugs".
---

# UI verification

## When to run

Run builder self-verification on every UI edit (HTML, CSS, styles, frontend components, viewers, and slide decks). Run the independent UI bug-hunter by default on every nontrivial UI change, including interactive flows, animations, responsive layouts, Safari or touch fixes, and multi-file edits. Single-line static text or color tweaks may stop once builder before-and-after screenshots pass.

## Stage 1: builder self-verification

1. Run the `Verify:` command in `AGENTS.md` and confirm exit code 0.
2. Start or reuse the dev-server script of the project (or the local serve command) so a live local URL is reachable.
3. Inspect the live page with the preview tools of the harness (`preview_*` in T3 Code). Call `preview_status`, open or navigate to the URL, and confirm zero console or uncaught page errors. Check desktop width and a phone width (`390x844` via `preview_resize`), check both light and dark appearance (`preview_set_appearance`), and click through every changed control, route, and animation. Leave the preview tab open for me.
4. Save visual evidence in the folder given for UI evidence in my instruction file (`AGENTS.md`), and in a folder `ui-evidence/` of the temporary folder of the system otherwise:
   - For interactive or animated changes, record a short walkthrough clip (`preview_recording_start` and `preview_recording_stop`, or `agent-device record start` and `record stop`) plus desktop and phone screenshots (`preview_snapshot` with `includeImage: true` and `save: true`). Where the model cannot read video (Claude or Codex), render the clip as a contact sheet and read the PNG to inspect every motion phase. Use the tool given in my instruction file, and `ffmpeg -i <video> -vf fps=2,scale=480:-1,tile=4x4 -frames:v 1 <sheet>.png` otherwise. A Gemini model is given the video directly.
   - For pure static layout changes, desktop and phone before-and-after screenshots suffice.
5. Run tiered iOS Simulator checks whenever an available iOS host is listed by `device_list`, and skip them on hosts without Xcode. Real iOS Simulator Mobile Safari checks are required on the sites named as mobile-facing in my instruction file, and on responsive, touch, scroll, safe-area, or Safari/WebKit edits. Call `device_open` with the host and simulator id, drive Mobile Safari via the returned `agent-device` command (`open com.apple.mobilesafari <url>`, `snapshot -i`, `screenshot <evidence folder>/<name>.png`, and `record start <evidence folder>/<name>.mp4 --fps 15` when motion changed), and inspect screens with `device_screenshot` or by reading the saved PNG directly. Never copy `device_screenshot` files out of the `tool-results` folder of the harness, since in Claude Code a sensitive-file approval prompt is then raised. Run `agent-device record stop` in its own shell command before handling files, and shut the simulator down right afterward with `device_close` (`shutdown: true`).
6. If the repository configures Bombadil (`@antithesishq/bombadil`), run the Bombadil check against the local dev server before PR hand-over or on major interactive edits. On macOS, launch Chrome through a wrapper passing `--disable-features=MacAppCodeSignClone` and assert that the `code_sign_clone` count does not grow across the run. Fix every violated invariant or browser error before continuing.

## Stage 2: independent UI bug-hunter

Never grade nontrivial UI work solely from the builder context. Call `orchestrator_capabilities` first and pick a live grader from a different vendor than the builder, among the seats allowed for the repository in my instruction file:

- For UI built by Claude or Codex, use the strongest Gemini model listed. This grader can watch the walkthrough video directly and inspect the live preview or simulator.
- For UI built by Gemini, use a Claude Opus or Sonnet seat, or the newest Codex model at `high` reasoning effort.

Launch the grader with `delegate_task` (`role: review`, `mode: async`, `title: ui-verify: <slug>, round <n>`, `clientRequestId: ui-verify-<slug>-round-<n>`). Give the grader only five items:

1. The user request and acceptance criteria, plus the feature map or `VERIFY.md` path if present.
2. The live local URL and checkout path.
3. Absolute paths to the captured walkthrough video, contact sheet, and desktop and phone screenshots.
4. Clear read-only limits: inspect the live UI and artifacts, and do not edit tracked files.
5. Required output: numbered findings with severity (`blocker`, `major`, `minor`), exact reproduction steps, viewport or device affected, and observed visual evidence.

Omit builder rationale and implementation narratives from the brief. End the turn to wait for completion rather than polling.

## Fix loop

Check every finding and repair all confirmed `blocker` and `major` bugs in the builder checkout. Re-run `Verify:` and Stage 1 visual capture after each fix, then launch a fresh `delegate_task` for round 2 with the updated artifacts and a concise summary of fixes. Run at most 2 fix-and-recheck rounds, reporting any remaining minor items or disagreements honestly to me.

## Hand-over

Embed the desktop screenshot, phone screenshot, and walkthrough video (when recorded) directly in the final chat message using Markdown image syntax with absolute paths, e.g. `![Desktop](<evidence folder>/desktop.png)` and `![Walkthrough](<evidence folder>/walkthrough.mp4)`. State what ran (`Verify:`, preview, iOS Simulator, and Bombadil if configured), name the grader provider, model, and round count, list bugs found and fixed, and leave the preview tab open for me.
