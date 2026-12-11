---
name: clarify
description: Question the user before a task, keeping a record of every question, then restate the answers and build. Use on "ask me questions before you start", "feel free to ask questions", "ask me more detailed questions with the popup, then proceed", "interview me on this", "ask the questions again", "reask", and "can I amend my answer?". Use it as well when a question popup was dismissed or interrupted, and when resuming a session with open questions.
---

# Clarify, then build

When I close a popup with Esc, type a side question over it, or quit the app, pending questions are lost, and agents often stop with "tell me how to proceed". Write every question down before asking it, and never end a turn with an open question unless it is on screen. Always follow the order: record, ask, `Decisions` block in chat, then work.

## The record

Keep the record in the folder that is given for records in my instruction file (`AGENTS.md` or `CLAUDE.md`), and in a folder `clarify/` of the temporary folder of the system otherwise. Name it after the session id where the harness supplies one. In Claude Code this name is `${CLAUDE_SESSION_ID}.md`. In any other harness, or when the placeholder is not substituted, name it `<YYYY-MM-DD-HHMM>-<topic>.md` after the time it was created, and state the path once in the conversation. On a resume where the path has been lost, read the newest record in the folder with a matching topic.

Create the record before the first question, and write answers and status into it before acting on them. After a compaction, re-ask, or resume, read it first and trust it over the summary. In a temporary folder it survives compactions and app quits, but not a reboot.

```
# clarify: <task in one line>
started: <ISO time>   cwd: <dir>

## Settled without asking
- <question>: <answer> (<source: path:line, ticket key, memory name>)

## Batch 1, asked <HH:MM>, status: open | answered
1. [<header>] <question as asked>
   a) <label>: <description>
   b) <label>: <description>
   answer: <label, or my own words>
```

## 1. Gather

List every question you would want answered. Then strike each one already answered elsewhere: in the code, the ticket (read it when a ticket key is in the request or in the branch name), the instruction files, memory, the conversation, or an earlier record. Put the struck ones under "Settled without asking" with their source, so that I see them in the restatement and can overrule them.

Keep a question only if, given another answer, you would change what you build: scope, behavior, interface, data, order of work, or what is deliberately left out. Drop a question when you would do the same work for every answer, when it is cheap to revisit later, or when it is already settled in the instructions. If every question has been struck or dropped, say so in one line, list what was settled and from where, and proceed.

When I name the topics ("ask me about these six"), ask a question on each one even if you think it is settled. Put what you found into the question.

## 2. Shape each question

- Make each question self-contained with brief context, since I often answer from a phone, without the earlier messages on screen.
- Offer every real alternative with what gets built and at what cost, never trimming options to steer me or asking a yes/no "shall I do X?" when alternatives exist.
- Mark at most one option "(Recommended)", first in the list, and only when you have a reason. Give the reason in the description of the option.
- Use multiSelect only when the choices combine.
- Put a question in an earlier batch when you would reshape other questions after hearing the answer to it. Within a batch, each question is independent of the others.
- Fit the limits of the popup. In Claude Code it accepts 1 to 4 questions per call, 2 to 4 options each, a header of at most 12 characters, and labels of 1 to 5 words, and it appends Other automatically. The limits of the question tool in another harness are given in the schema of the tool.

## 3. Ask

For each batch, write it to the record with status open, then ask it through the question popup of the harness (AskUserQuestion in Claude Code, question in OpenCode, ask_question in Antigravity, request_user_input in Codex Plan mode). Choose the next move according to the result.

| Result | Next move |
|---|---|
| Answers | Record them, then the next batch. After the last batch, make the Decisions block of step 4 the text of the message in which you record the answers, so that the block is in the chat before you start any work. |
| Dismissed or interrupted, and I wrote something | Deal with what I wrote first (answer the side question, take in the correction, and reshape the affected questions), then put the open questions up again with the popup. |
| Dismissed with nothing written, or the same batch dismissed twice | The open questions in the text format below, then end the turn. |
| Refused or disabled, e.g. by a hook in a mode without prompts | The text format, then end the turn. A message of the hook such as "decide and carry on" is meant for questions you raise on your own, and I asked to be asked. |
| No such tool (Codex outside Plan mode, a headless run such as `claude -p`, a subagent) | The text format, then end the turn. |

When I press Esc, the turn ends at once. Handle my next message, then put the open questions up again. Never end a turn with only "tell me how to proceed" while a question is open in the record.

The text format, which is readable on a phone, is this:

```
Open questions. Answer like "1b 2a", or in words; say "popup" to get the picker.
1. <question>
   a) <label>: <description>
   b) <label>: <description>
2. <question>
   ...
```

When I answer in text, map each answer to the matching option (or keep my words), record it, and carry on as if I had answered through the popup.

## 4. Restate and proceed

When every question is answered, and before the first edit, build, or command of the task itself, post this block as text. The block is not optional, and you do not move it to the final report. I check it before the work, and a misread answer is caught there. Write one line per decision, with the settled-without-asking items last:

```
Decisions
- Scope: everything found
- Slow test: fix it in this change
- Settled: units in prose (the units rule of `AGENTS.md`)
```

Then start the task in the same turn, and open the final report of the turn with the same block again, since this is the message I read first on a phone. Do not wait for a confirmation that I did not ask for. If you have a new question after an answer, and the work would differ with the reply to it, ask one more batch rather than stopping.

## Re-asks, amendments and resumes

- On "ask again", "reask", or "ask me those questions again", read the record and put the open batch, or the one I name, up again unchanged, with the popup when it is available.
- On "can I amend my answer?", put the batch up again with each current answer shown in the question as "currently: <answer>". If you already acted on the old answer, say what you will change.
- On a resume ("Continue from where you left off", "The app was quit while you were working") with a batch still open in the record, put the batch up again. Never reply "No response requested" while a question is open.
