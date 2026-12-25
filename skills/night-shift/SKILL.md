---
name: night-shift
description: 'Use on "night shift", "/night-shift", "run it overnight", "nobody will watch this", "grill the queue", and before any run that nobody watches. Use it as well on "queue: ...", with which one item is added to the queue and nothing else is done.'
---

<!-- The rules of proof and of review follow the full-stop and full-send skills of tstack by Theo Browne, https://github.com/t3dotgg/tstack. -->

# Night shift

I asked for a night shift because nobody will watch this work. You merge what passes the checks, and you stop at the deadline. I read your questions before I leave and your final reply when I am back, and nothing in between. If I did not ask for a night shift in so many words, work as usual.

Take the facts of the repository from its instruction file (`AGENTS.md`): the checks, who merges, the issue templates, the preview command, and where a shift ends. Where a rule of the instruction file is stricter than this skill, follow the instruction file.

Three words are used below.

- The queue is my raw list of requests, with one line per item. It is a note whose path is given in my instruction file.
- A queued issue is an open issue with the label `queue`. You write the queued issues from the queue after the grill.
- The deadline is the time by which the merged work is live. It is 10:00 of the next morning unless I say otherwise.

## 1. The queue, by day

When I say "queue: ..." in any thread, add this line to the queue with the screenshots I attached, confirm in one line, and do nothing else. By day, do not grill me, investigate, or open an issue, since I may change my mind before the evening.

## 2. The grill, in the evening

When I start the night shift, interview me once over the whole queue. Use the `grill-me` skill where it is installed, and rounds of questions otherwise.

- Settle these points beside the design: the stopping criterion of each item, every approval that I would be asked for during the run, and where the shift ends.
- Act on nothing until I confirm the closing block, in which each decision is one line.

## 3. The issues

After my confirmation, file one issue per item, in the agreed order and in the feature or bug template of the repository.

- These issues are my decisions, and I do not read them before they are filed. Hence do not mark them as written by an agent, where this is allowed in the repository for the issues of a grill.
- Give each issue the label `queue`, and empty the queue.

## 4. The preflight

Run the preflight while I am still here. Spend about two minutes on it, and report it in one message, in which each line below is true or false.

- You can edit, run, push, and merge without a prompt of the harness. Try each kind of action once now.
- You know which checks are required, and my account may merge without the approval of a second person.
- The usage limit of the harness is not reached during the run, or it is reset in time.
- The machine is on mains power and is not put to sleep.
- The default branch is green.
- You can finish the queued issues in the hours before the deadline. Otherwise name the items you would leave out.
- The wake-up of section 6 is scheduled.

Put each line that is false to me as a question now. If you meet a refusal after I left, the whole night is lost.

## 5. The run

Work the queued issues in their order, with one pull request per item, each from its issue and in a checkout of its own. Run at most as many implementers at once as allowed in the instruction file, and two otherwise.

- With a night shift I grant every test method you need for the proof, such as running the app or a preview.
- Do not run a whole suite on my machine where it is run in continuous integration (CI) for the repository.
- Have each pull request reviewed by an agent that did not write it, e.g. the review bot of the repository. Run one reviewer at a time, and at most three rounds.
- A timeout of the reviewer is not an approval.
- Merge each pull request once its required checks are green, in the order of the queued issues, and bring the next branch up to date. Use my right to bypass the approval of a second person only where this is allowed in the instruction file.
- On a red check, read its log, reproduce the failure, fix it test first, and push. Run at most three such rounds.
- Never bypass a red check, and never merge past one. Rerun once a check that failed for a reason outside the change. If it fails again, leave the pull request open and take the next item.
- Do not ask me anything during the night, since I do not read it. Decide alone, and give each decision with its reason in the final reply.
- Leave an item open with a question, and take the next item, when you need a decision of mine outside the agreed design or lack access. Do the same when a dispute with the reviewer is still open after two replies. Do the same before a step in which you would delete data, touch production, or change anything outside the repository.

## 6. Waking up

- Schedule a wake-up of the coordinating session every 30 minutes until the deadline, with the scheduler of the harness.

## 7. The deadline

- Do not start a new item in the last hour before the deadline.
- At the deadline, check that the deployment of what was merged succeeded. Leave every other pull request open, each with one line of status. Remove the wake-up.

## 8. Where a shift ends

I say where the shift ends, unless it is given in the instruction file of the repository.

| the shift ends | done when |
|---|---|
| at the merge, by default | the work is merged and live |
| at open pull requests | the branches are pushed, the checks are green, and each pull request is open in front of its reviewer |
| at the commits | you made the commits, or staged them where I make the commits myself, and pushed nothing |

Where I commit straight to the default branch of a repository, push to this branch at the end of the shift. Otherwise push a branch and open a pull request. Never push with force.

A shift may also be of one item that I give in my message. Then you do not read the queue, and the grill is on this item only. Skip the grill when we already share one understanding of the item: a record of a grill, a plan I approved, or my answers to your questions in this thread.
