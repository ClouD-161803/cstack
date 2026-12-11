---
name: hand-over
description: End a turn with a hand-over, the message in which the work is returned to the user, with a numbered list of what is left for the user and a question popup for each decision. Follow it at the end of every turn. Use on "hand over", "hand it over", "what is left for me", and "what do I need to run", and when a Stop hook returns the session to work. Not for moving a role to a fresh session, which is `context-handoff`.
---

# Hand-over

A hand-over is the message with which you end a turn and return the work to me. It is the first message I read, and often the only one. Follow these rules at the end of every turn.

## 1. Before the message

- When you changed files of a repository, run the check of this repository before you hand over. The check is the command on the line ``Verify: `<command>` `` of the nearest `AGENTS.md` above a changed file. Hand over only after a run of this command that passed after your last change.
- When you changed something I will look at, e.g. a page, a slide, a figure, or an app, look at the result yourself before you hand over, and embed an image or a recording of it in the message. This rule does not apply in a dev loop, in which I test each change by hand.

## 2. The message

- Answer every question I asked you since your turn started at the top of your hand-over message. Text written between tool calls is easily missed. Your promise to answer later is not an answer.
- End your hand-over message with a numbered list, one item per thing I have to do, decide, or run. Number the items 1, 2, 3, and so on, and do not skip a number.
- Put text that I read once or send to someone else (a verdict, a report, a message, a comment on a ticket) in the hand-over, never in a file. The text to send is a fenced block under its numbered item.

## 3. A decision goes through the popup

If in this list there is a decision for me to take, your turn does NOT end on text, since to me the session looks done. First, write the list. Then use the question popup of the harness: one self-contained question per item, each with its real options and at most one option marked "(Recommended)". If the question tool is missing, or does not return an answer, take the safe path and open the final message with these questions, under the header "Open questions".

Commands I still need to run and whose result you need each also become a question popup, with options such as "Ran it, verify" and "Not now". If the command fits in the popup, put it in the preview of the "Ran it, verify" option and leave it out of the final message. Wrap it in a fenced block even when it is one line, since a copy button is shown only on a fenced block where the preview is rendered as Markdown, as in T3 Code.

What does not need a question are readings for me, or commands whose result you do not need.

## 4. Choices that have to be experienced

- When choices have to be experienced instead of reasoned about (sounds, visual design), offer the whole set of candidates to audition, with metadata for me to identify each option.
- It is always better to build a mockup and show me than it is to go back on a decision I took without the necessary amount of context.
- Show me the images directly, putting your comparison side by side, as a rendered page, not as paths for me to open.

## 5. Commands for me to run

To hand over commands for me to run, end your turn without the popup, since the command only becomes runnable from the final message list. Then put any decisions of the turn in the same list. Put each command in its own fenced block under its numbered item, so that copying one block runs this item and nothing else, and print the whole list once.

Write each command for the shell I use, which is given in my instruction file when it is not the shell of your own commands.

A "done" from me gets a one-line answer with the ledger by number ("1 and 2 ran, 3 to 5 still to run"). NEVER reprint blocks I still need to run, because with each reprint I lose track of what I have run. Show a block again only when its result changed it, and only this block.

## 6. The last line

Only when you talk to me directly (you are not a subagent), and only when you have finished your work, end your turn with the line "That settles this thread ✅️". Finished means that every change is committed, every agent you started has ended, and there is nothing left for me to decide, read, or run.

## Always on

This skill is followed in every session when the line below is in my global instruction file.

```
Load my `hand-over` skill before the first hand-over of a session, and follow it at the end of every turn.
```

In Claude Code these rules are checked by the Stop hook `hooks/handover-gate.py`, which is installed with the plugin of this repository. With the hook a session is returned to work in three cases, at most twice per turn.

- Files were changed after the last passing run of the check of their repository.
- A decision was left to me in the text of the message.
- The user interface was changed, and the session did not look at the result.
