---
name: orchestrate
description: Use before starting a workflow, more than one implementer, or an unattended run. Use it as well when a delegated agent has gone quiet or hit the session limit, when another session may be working the same checkout, and when another session's transcript has to be read. Use on "fan out", "run a workflow", "spawn agents", "delegate this", "start a session for", "run it overnight", "the agent went idle", "it hit the session limit", "what is that session doing", and "read that session's transcript".
---

# Delegating work from a session

With the `context-handoff` skill a session moves its role to a fresh session. Start the new session by the rules of "Starting a session" below.

## Keep the check, delegate the reading

Delegate work whose raw material you do not want in this session's context: searches across many files, long transcripts, and edit-build-test loops. Keep the final build, the test run, and the staging in the orchestrator, because a "done" reported by a delegated agent is only a claim until you have run the check yourself.

## Size every fan-out to the usage window

- Start every fan-out with one unit. Run one agent on one item, read its result, and fix the brief before you start the rest.
- Keep a fan-out under ten agents. With one oversized fan-out, every session on the seat is stalled for hours, and the late stages, for which it was run, are lost.
- Verify findings in batches, one skeptic (an agent that tries to refute findings) per lens (one review angle, such as correctness or naming), because with one verifier per finding, the agent count is multiplied by the finding count.
- Split a review too large for one fan-out into small fan-outs run one after another, reading each result before starting the next, so that, when the limit is hit, only one stage is lost instead of the whole review.
- Run at most about three implementers in parallel, since each one can spend 200,000 to 350,000 tokens.

## Keep each long job inside the turn that started it

A job left in the background is killed when the agent that started it ends its turn. Tell a delegated agent in its brief to run every build, test suite, and demo in the foreground. A job longer than the time limit of the shell runs in the background, and the agent waits for it with the wait tool of its harness before ending its turn. The agent then gives the result of the job in its report, and the orchestrator checks this result again itself. Propose the cluster given in my instruction file for any build, test suite, or demo that is likely to run past about 30 minutes on this machine. Ask me for any approval of the cluster before writing the brief, since a delegated agent cannot ask me itself.

## When a delegated agent stops mid-task

An agent stopped at the usage limit, or for any other reason, leaves its files on disk unchecked. Never relaunch it blind: the relaunched agent neither knows what it wrote in the first run nor checks it. Run `git status` in its checkout, read what it wrote, then build and run its tests in the orchestrator.

Before a run that I will not watch, such as an overnight one, ask for the time at which the usage window is reset. Say that I have to send a message to resume a session halted at the limit.

## Check for a sibling before preparing work

Before preparing work on a resumed or handed-over task, check whether another session already works the same checkout. In T3 Code, `t3_thread_list` gives each thread's project and status. In any other harness, read the journal for start entries without an end, and ask me which sessions are open in the checkout. A sibling cannot be detected from a brief, because "resume X" is worded the same whether or not another session is already resuming X.

Two sessions in one checkout share one git index and one branch, and they stage over each other. A sibling there is thus a reason to stop and ask, not to race. Message the sibling with what changed under it, tell me, and let me choose which session continues.

## Starting a session

Start a sibling session with `t3_thread_launch` in T3 Code, giving it the T3 project of the directory it works in and a `workspaceStrategy` of type `root`, so that it does not open in a harness worktree. Where a worktree for the work is named in my instruction file, give it instead a `workspaceStrategy` of type `existing_worktree` whose `worktreePath` is this worktree. Where the harness cannot start a session, hand me the prompt to paste into a new session started in the same directory.

To give work to a session that already runs, send it the prompt with `t3_thread_send` in T3 Code, or with `SendMessage` for a subagent in Claude Code. Where the harness cannot message a session, hand me the prompt to paste into it.

A harness worktree is a git worktree on a generated branch created for a session by a harness, e.g. under `~/.t3/worktrees/` in T3 Code. When a sibling opened in one, its files are untracked there until copied out. Diff them against the main checkout before removing the worktree and branch, and read the sibling's progress from its transcript rather than waiting for messages.

## Coordinate sibling sessions

- End every brief for a sibling with the instruction to send its result, or what blocks it, to this session with `t3_thread_send`. Put this session's id on a line of its own in the brief, to be copied, since the report of a sibling is lost when the id is mistyped.
- Read a silent sibling's transcript instead of waiting for its report, because a report sent to this session in the middle of a turn is delivered only at the end of the turn.
- Read another session's transcript through reader agents, never into the orchestrator's context, using `references/session-transcripts.md` and `scripts/condense_transcript.py`.

## Tools by harness

### Which tool for which channel

| Channel | Claude Code | Use for |
|---|---|---|
| subagent | the Agent tool, continued with `SendMessage` | implementers, fixers, and any agent that edits, builds, stages, or journals |
| fan-out | the Workflow tool | read-only measurement, search, verification, and critic passes |
| sibling session | `t3_thread_launch` in T3 Code | work for which you need a separate context, a separate checkout, or a longer life than this session |
| delegated task | `delegate_task` in T3 Code | one task run by a child agent on another provider or seat, e.g. Codex for `codex-verify` |
| long job | a foreground shell call, or `run_in_background` with a wait on it before the turn ends | builds, `ctest`, Doxygen |

In T3 Code the thread tools (`t3_thread_launch`, `t3_thread_list`, `t3_thread_read`, `t3_thread_send`) are used with every provider. A child of `delegate_task` sees only its task, without this session's history, hence write the task as a full brief. Give a Codex child the newest model that is listed by `orchestrator_capabilities` and allowed in my instruction file. Fall back to an older model only after the task is refused on the newest, and report the fallback in the hand-over. Where an agent type for the build loop of the repository is given in my instruction file, use it for implementers. In a harness without this agent type, give a general subagent the same role in its brief.

### Workflows read, subagents write

A Workflow agent in Claude Code refuses to edit, build, stage, or journal. The workflow harness labels the prompt of the script as computed text without user authority, and the authority it checks is my last message, not the instruction of the orchestrator. Read-only agents in the same run deliver. For this reason, put implementers and fixers behind the Agent tool, and keep the Workflow tool for measurement, verification, and critic passes. When a writer must sit inside a workflow, open its prompt by quoting my instruction and the time it was given.
