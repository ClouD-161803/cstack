---
name: dev-loop
description: Make small changes that the developer tests by hand on a preview, and publish them as one pull request on the green light. Use on "dev loop", "/dev-loop", "I will test it myself", "serve me a preview", and on "ship", "fix", or "drop" as the verdict on a change of a running dev loop. Not for work that nobody watches, which is `night-shift`.
---

# Dev loop

I asked for a dev loop because I will test every change by hand on a preview. My test is the check of the user interface in this mode, hence you skip your own. Aim for a short time from my message to a preview that I can open. If I did not ask for a dev loop in so many words, work as usual.

Take the facts of the repository from its instruction file (`AGENTS.md` or `CLAUDE.md`): the preview command, the fast check, what is skipped in a dev loop, and who merges. Where a rule of the instruction file is stricter than this skill, follow the instruction file. Where these facts are not given, ask me once for the preview command.

## 1. Stack the changes

- Work on one branch for the whole loop, with one commit per change, in the order I asked.
- Do not open an issue per change, and do not wait for my approval of a plan.
- Ask before a change only when you would build two different changes from two readings of my request.
- Treat a new request during the loop as a new change on the same branch.
- When you find that a change is large, e.g. a new dependency or a change against a rule of the repository, stop this change and tell me. Offer to add it to the queue.

## 2. Check little

- Run the fast check of the repository and the test files of the code you touched.
- Fix a bug test first.
- Never run a whole test suite on my machine. The whole suite is run on the pull request, in continuous integration (CI).
- Do not verify the user interface yourself: do not take screenshots at many sizes, start a grader agent, or open a phone simulator. Open the preview yourself only to take the images of section 5 or to reproduce what I report.

## 3. Serve the preview

- Build and serve every change of the branch with the preview command of the repository.
- Keep the preview up after your turn ends. Start it detached, never as a server that is stopped with the turn.
- Give me the address for this machine and the address for a phone. For each change, give me one line on what to look at and on which page.
- After each fix, rebuild the same preview at the same address, and tell me which changes are new in it.

## 4. My verdict on each change

| I say | you do |
|---|---|
| ship | keep the commit on the branch |
| fix, and what is wrong | fix it, fold the fix into the commit of this change, rebuild the preview, and ask me again about this change only |
| drop | remove the commit from the branch, and add the change to the queue with what I said about it |

The queue is my raw list of requests for the next night shift, as defined in the `night-shift` skill. The green light is my "ship" on every change that is left on the branch. Do not push or merge before the green light.

## 5. Publish on the green light

- Take the before and after images of each change of the user interface from the preview, where such images are required for a pull request in the repository. Add a changelog line where a changelog is kept.
- Push the branch and open one pull request. In its description, write one line per change, and say that I tested each change by hand.
- Wait for the required checks without polling. On a red check, read its log, fix, and push. After three such rounds, stop and tell me.
- Do not wait for the review of a bot. Read the findings that have arrived by the time the checks are green, and fix those that are right.
- Merge once the required checks are green, if I may merge alone under the instruction file. Use my right to bypass the approval of a second person only where this is allowed in the instruction file. Never bypass a red check.
- When I may not merge, stop at "tested and green" and name the person who has to merge.
- After the merge, check that the deployment succeeded where there is one, stop the preview, and delete the branch.

## 6. The final reply

Write one line per change: shipped, with the link of the pull request, or dropped onto the queue. Then give the state of the checks and of the deployment, and what is left for me to do.
