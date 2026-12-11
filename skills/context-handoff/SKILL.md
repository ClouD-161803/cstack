---
name: context-handoff
description: Hand this session's work to a fresh session before its context window fills. Use on "hand off", "hand this off", "context handoff", "your context window is full", "your context is getting very full", "spawn a chip to act as a new orchestrator", "pass this to a fresh session", and "start a successor". Use it as well when this session's own context is close to full with work still owed, and when its opening prompt begins with HANDOFF. Not for the message at the end of a turn, which is `hand-over`.
---

# Context handoff

In a context handoff, a role (orchestrator, implementer, auditor) is moved from a session whose context is full to a fresh one, the successor. The successor starts with the instruction files and the skills already loaded, and with nothing else. Put the difference in the brief: the state of this work that is only in this session's head or is scattered across files the successor cannot guess.

Do the four steps in order. If you write the brief before the durable homes are current, you put state into it that belongs in the homes, and this state is lost with the brief.

## 1. Flush the durable homes first

Before writing the brief, put everything with a home of its own into this home, then link it:

- Write findings and measurements to the journal or the notes of the project, where a home for them is given in my instruction file (`AGENTS.md` or `CLAUDE.md`). You can then link to them from the brief instead of copying them into it.
- If there is a plan file or landing plan for the work, bring the live-state section of the plan up to date. When a plan file exists, the brief is a thin delta on top of it.
- Update ticket drafts and notes through the skill written for each, where there is one.
- Send any durable lesson (a tool trap, a preference of mine, or a new rule) to its instruction file, and show me the diff before you write it. If no durable file fits yet, leave it as an open lesson in the brief, and never write it to a memory file, since old briefs are not reopened automatically.

## 2. Write the brief

### What goes in

Put the state into the brief, with evidence. Every item is something the successor would otherwise have to ask me or re-derive:

1. Role and work. Name the ticket or task, the role handed over, and the label of this session where my sessions have labels. The successor's label is the same with a counter (`orchestrator-3` after `orchestrator-2`).
2. Where. Give the absolute path, branch, and head sha of each checkout. If the successor must run in a specific checkout, state it as a fact it can check (`git rev-parse --show-toplevel` prints this path), not as a rule.
3. Read first, in order. List the plan file, the journal days with the entries cited in this brief, and any notes. Give paths or links, never pasted content.
4. Finished, with evidence. Give shas, suite counts (`20/20`), PR numbers, and the command with which each was verified. A "done" without evidence is a claim the successor has to re-check anyway.
5. In flight. Say what is half-done, where it is (staged, working tree, a scratch checkout), and in what state. For a staged commit sequence, give the step number and how many steps are left.
6. Live sessions. Name every session that you coordinate or report to in this role, by name and session id, with what each is responsible for and who reports to whom.
7. Next concrete step. Give one action, specific enough to start without asking: the file, the command, and any decision that must be made first.
8. Open with me. List the decisions awaiting me, each with the recommendation and the date raised, and anything owed to me (a command to run, a message to send).
9. Traps met this session. List, one line each, the traps that are not yet in any instruction file, skill, or note. A trap that is relevant beyond this work should have been sent to the file where it belongs in step 1. Link to this file from the brief instead.

Mark every claim in items 4, 5, 8, and 9 with its source, e.g. `(ran: ctest 20/20)`, `(read: file:line)`, or `(assumed)`. The successor then checks the weakest claims first.

### What stays out

Leave out anything that the successor already loads from the instruction files or from skills, e.g. who commits in which repository, who reviews, the rules of writing, and how the project is built.

To make the successor use a skill, name the skill in the step where it is needed ("stage step 3 through `commit-sequence`") and do not restate what is written in the skill.

A rule this session saw broken, or one I stated today that is not yet written anywhere, is not state either. Write it to its durable home in step 1 and link the home.

### Where it is stored

The brief is the opening prompt of the successor. Where the harness keeps the opening prompt with the session, as T3 Code does with a thread, do not write the brief to a file. Write the nine items above as `##` sections, leaving out any that are empty. Aim for one screen. In a brief past about 4 KB there are usually rules or narrative, and you move them to their homes.

## 3. Start the successor

Start the successor, or give the role to a session that already runs, with the tools of the harness. Title a new session "Take over <role> for <ticket or topic>", and open its prompt with these two lines, followed by the brief:

```
HANDOFF - invoke the `context-handoff` skill (Taking over) before anything else.
You take over <role> for <ticket or topic> from session <label> (<session id>).
```

Where the harness cannot start a session, hand me the same prompt as one fenced block to paste into a new session.

Then message each session in the "Live sessions" list of the brief, by the same route or through me, to say that you are moving the role and that the successor will introduce itself.

## 4. Record it and stop

Where a journal is given in my instruction file, write one entry of one paragraph: what is handed over, the session of the successor, its first step, and what is still mine to do. With this entry the claim of this session on its checkouts ends as well.

After the entry, this session does no further work on the role. Answer a question if I ask one, and point anything else at the successor.

## Taking over

When this session's opening prompt begins with `HANDOFF`, take over in these steps:

1. Read the brief in your opening prompt, then everything in its read order.
2. Check that this session runs in the checkout and on the branch given in the brief. If it does not, stop and say so before touching anything.
3. Run `git log --oneline <head sha of the brief>..HEAD` in each checkout, and read what was committed since the brief was written.
4. Verify the load-bearing claims of the brief before acting on them, starting with those marked `(assumed)`: shas, counts, and what is staged. You can usually verify each with one command, and a stale claim caught here is cheap.
5. Where a journal is given in my instruction file, write an entry under your own session label, naming the session you take over from.
6. Message every session in the "Live sessions" list of the brief to say that you are responsible for the role now and where to report.
7. Start on the next concrete step.

If the brief was wrong or missing something you had to ask for, tell me in one line. This feedback is how the next brief is improved.
