---
name: slop
description: 'Use only when the user sends bare "slop", "/slop", or "$slop" alone, either in chat or in the free-text answer of a question popup.'
---

# Slop

Sometimes you write an explanation or a question popup full of internal jargon, bare flag names, and abstract labels that I cannot act on. Rewrite what you wrote in plain, concrete words when I send bare `slop`, `/slop`, or `$slop` alone, without extra words next to it. This applies both to a chat message and to the free-text answer of a question popup. Ignore incidental mentions of the word `slop` inside a normal message or task prompt.

## How to rewrite

- Start from a concrete case in the project, e.g. a real file, command, or behavior, instead of an abstract summary. If you did not give a concrete case earlier, read the relevant files first and base the rewrite on a real example.
- Drop internal code names, flags, and implementation labels that I do not need in order to decide. For any term, flag, file name, or acronym that stays, explain what it does in plain words where it first appears.
- State why the point matters: what breaks, changes, or is at risk.
- For a decision, state for every option what changes in practice, whether I have to take an extra step, what I gain, and what I give up.
- When a question packs several independent choices or knobs together, split it into separate questions.
- Skip apologies, defenses, and recaps of what was wrong with the earlier wording, and show only the clear version.
- Follow the `writing` skill when it is installed.

## In a popup

- When I answer some questions of a multi-question popup and type bare `slop` on one question, record the answers I gave. Rewrite the flagged question and any remaining queued unasked questions (e.g. in a `clarify` record) in plain words before showing them, and open the new popup in the same turn.
- When I dismiss or interrupt an open popup with bare `slop` in chat, rewrite every open question of this popup and any queued unasked questions in plain words, and open the new popup in the same turn.
- Keep each rewritten popup self-contained whenever a few plain sentences are enough, since I often answer from a phone without earlier chat messages on screen. Put a short plain-word breakdown in chat directly above the popup only when several parts or flags need unpacking, while still keeping the popup understandable on its own.

## In normal chat

When I send bare `slop` in chat and a popup is not open, rewrite your previous message in plain, concrete words following the rules above, and stop so I can act on it. If the rewritten message leaves a decision for me, put this decision in a popup right away following the `hand-over` skill.

## Second pass

On the first `slop` for an item, write the rewrite yourself in the same turn. On a second `slop` for the same item, extract only the plain facts as bullets and leave out the failed wording. Include the concrete case, why it matters, what each option changes for me and its trade-offs, and plain definitions of any kept terms. Pass these bullets to `bin/qwen-writer --mode draft --register docs` from the `qwen-writer` repository (or the path given in my instruction file `AGENTS.md`). Check every fact, name, and symbol against the sources before showing the result. If `bin/qwen-writer --check` fails or `qwen-writer` is not installed, delegate the rewrite to a fresh subagent without this session's history. Pass it only the same plain fact bullets and the rules in `## How to rewrite`, and verify every fact before showing its result.

## For the rest of the thread

Once I trigger `slop` in a thread, keep the same plain, concrete standard for every remaining question and reply in the thread.
