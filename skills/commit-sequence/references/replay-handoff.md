# Brief for a replay session

The session that prepared a commit sequence hands its replay to a cheap session, e.g. Claude Haiku at medium effort. Run the replay in one new top-level session per checkout that commits. In T3 Code, start it with `t3_thread_launch` in the T3 project of the same repo, with `modelSelection` set to the model. Set `workspaceStrategy` to `existing_worktree` bound to the checkout, so that the git panel of the bound checkout is shown. A thread with `existing_worktree` can be created without a run (zero items and no run id), hence send the first message with `t3_thread_send` in `auto` mode. Each session gets its own `ORDER-<checkout>.txt` queue and names its checkout in the first message.

Commit handling follows `commit-sequence`. In a repository where I commit myself, the replay session only stages and never commits. It ends every hand-over with one fenced `bash` block with `git commit -m '<subject>' -m '<body>'`, written for the shell given in my instruction file. The message is inline and without single quotes. Elsewhere, it runs `git commit` (and `git push` if specified) directly, and skips the waiter and the commit block of the hand-over.

Leave four artifacts on disk in `commit-steps/`, outside every repo, and pass the brief path in the first message:

1. `ORDER-<checkout>.txt`, one queue per checkout, one step name per line in replay order.
2. `<step>.txt`, one step file per commit: subject on line 1, body, and a final paragraph listing files (with full selection commands for intermediate versions).
3. `msg/<step>.msg`, the subject and body alone.
4. `stage/<step>.zsh`, a generated script that stages the step (plain `git add` or hash-object recipe) and ends with `git diff --cached --stat`.

Include these sections in the brief:

- Where everything is: the checkouts with branches and step counts, the four artifacts, the repo for each step prefix, and the waiter command when handing over to me.
- Start state: what is already staged, and (when waiting on me) the four opening sentences: the 20 s rule, green counts of the final tree (intermediate steps are not built individually), free message editing, and pausing on any message.
- The loop: pre-check that the index is clean and the last subject matches, then run the stage script and verify stats (only expected files, minimal diff in CRLF files, valid `ast.parse` for staged `.py`). Where the session commits, commit directly and push if requested. Otherwise, start the waiter, hand over in fixed order, and handle `LANDED`, `DIFFERS` (keeping my edits), and `WAITING` (verify unchanged HEAD and stat, then restart).
- When I write: stop the waiter, answer "done" with manual HEAD and index checks, write message edits into `.msg`, and send code edits back to the preparing session.
- After the final step: clean-status check, commit counts per repo against expected counts, a journal entry where a journal is given in my instruction file, and the closing line.
- Rules: forbidden git commands, do not edit checkout files besides `.msg`, do not `cd`, do not run builds, do not read sources, obey the hand-over size limit, and stop-and-ask on any mismatch.

Give the replay session only what the loop needs, omitting the design memo, acceptance file, and review. Turn every failure mode into an explicit check with a stop.
