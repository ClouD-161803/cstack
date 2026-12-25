---
name: dev-loop
description: Use on "dev loop", "/dev-loop", "I will test it myself", "serve me a preview", and on "ship", "fix", or "drop" as the verdict on a change of a running dev loop.
---

# Dev loop

I asked for a dev loop because I will test every change by hand on a preview. My test is the check of the user interface in this mode, hence you skip your own. Aim for a short time from my message to a preview that I can open. If I did not ask for a dev loop in so many words, work as usual.

Take the facts of the repository from its instruction file (`AGENTS.md`): the preview command, the fast check, what is skipped in a dev loop, and who merges. Where a rule of the instruction file is stricter than this skill, follow the instruction file. Where these facts are not given, ask me once for the preview command.

## 1. Stack the changes

- Work on one branch for the whole loop, with one commit per change, in the order I asked.

## 2. Check little

- Do not verify the user interface yourself: do not take screenshots at many sizes, start a grader agent, or open a phone simulator.

## 3. Serve the preview

- Build and serve every change of the branch with the preview command of the repository.
- Give me one address that opens both on this machine and on a phone, never a loopback address such as localhost. For each change, give me one line on what to look at and on which page.

## 4. My verdict on each change

| I say | you do |
|---|---|
| ship | keep the commit on the branch |
| fix, and what is wrong | fix it, fold the fix into the commit of this change, rebuild the preview, and ask me again about this change only |
| drop | remove the commit from the branch, and add the change to the queue with what I said about it |

The queue is my raw list of requests for the next night shift, as defined in the `night-shift` skill. The green light is my "ship" on every change that is left on the branch. Do not push or merge before the green light.

## 5. Publish on the green light

- Push the branch and open one pull request.
- Merge once the required checks are green, if I may merge alone under the instruction file. Use my right to bypass the approval of a second person only where this is allowed in the instruction file. Never bypass a red check.
- When I may not merge, stop at "tested and green" and name the person who has to merge.
