---
name: commit-sequence
description: Use at the end of any session that changed and verified more than a file or two. Use on "stage the changes", "how should I commit this", "give me a commit message", "one at a time", and "wrap this up". Use it as well for a merge staged with `git merge --no-commit`, a change across several repos, and work that ends in a refactor, move, or rename.
---

# Commit sequences

Whether you commit is given for each repository in my instruction file (`AGENTS.md`):

- In a repository where I commit myself, you stage, and you never run `git commit` or `git push`. Hand back a staged index plus a suggested message, and never offer to run the commit.
- In a repository whose changes are committed by a daemon or a script, leave them unstaged, and do not use this skill.
- In every other repository, commit each group directly after staging and checking it, instead of starting the waiter. Push where pushing is allowed in my instruction file, and otherwise only when I asked. Merge a pull request of yours once its checks pass and the review findings are settled, and bypass a required approval only when I asked for it.

Always use `git -C <repo>` rather than `cd`. After a `cd` earlier in a script, `git add` fails with `pathspec did not match any files`, which looks like a missing file instead of a wrong directory.

Before any step that leaves work only outside git (such as the replay loop below), save a copy with `git stash push -u` first and in a durable directory second.

## When to do this

Run this sequence once all three conditions are met:

1. Edits are complete, with further changes not planned for the same files.
2. Edits are verified rather than merely compiled: quote the passing suite count (`25/25`), or state which check was skipped and why.
3. There is enough to group (for a one-line fix, stage or commit it with a one-sentence message).

Do not wait to be asked, and do not stage mid-task while files are still moving.

Start a bug fix from the failing regression test before touching code under test, and confirm it fails for the reported reason in the same run. In the sequence, stage (or commit) the failing test alone as commit 1 with its quoted failure output, then stage (or commit) the fix as commit 2. If a test cannot reproduce the failure, stop and report instead of writing the fix.

## How small: smaller than feels natural

Most agent commits are too large. A typical commit of mine is 1 file and 17 lines, and a commit above four files is a pure move or a uniform sweep. Each of the following is a commit of its own:

- a dependency or version pin bump (1 file, 2 lines),
- a build-system change, separate from the code it builds,
- a test, separate from the code it tests (`add the __bool__ python binding` then `add unit test on the new binding`),
- a doc or comment improvement alone (the docs of one constructor took three consecutive commits of 9, 17, and 2 lines),
- a one-line correctness fix alone (e.g. `correct the size guard's from && to ||`),
- whitespace or style alone.

If you catch yourself writing "these are logically separate concerns, but I combined them", treat that thought as the signal to split. When splitting cleanly requires reordering, use the replay loop below. When unsure, propose the finer split.

## Ordering

Each commit must build standalone for bisection and review. Order by dependency, not edit order:

1. behavior changes (a fix, a new option, a guard)
2. docs and comments on what you changed
3. bindings, wrappers, or public interfaces exposing it
4. tests exercising it
5. mechanical moves, renames, and relocations, always last ("multiple, smaller commits and then a refactor commit")

For a bug fix, invert items 1 and 4 so commit 1 is the failing regression test and commit 2 is the fix. Verify a pure move is a no-op via sorted line multisets:

```bash
git -C <repo> diff --cached -- <file> | grep '^+' | grep -v '^+++' | sed 's/^+//' | sort > /tmp/a
git -C <repo> diff --cached -- <file> | grep '^-' | grep -v '^---' | sed 's/^-//' | sort > /tmp/b
diff /tmp/a /tmp/b && echo "PURE MOVE"
```

## Staging one group at a time

Before staging, inspect the repository state:

```bash
git -C <repo> rev-parse --show-toplevel && git -C <repo> branch --show-current && git -C <repo> status -s
```

Surface any modified file you did not change (e.g. a flipped pin or config line) rather than staging it.

When committing directly, stage, verify, commit, and move to the next group. Otherwise, stage only one group, start the commit waiter (below), and hand over its message while keeping the remaining queue visible.

## New files are staged in pieces too

Split a new untracked file by the same size rules as an edit (e.g. imports, fixtures, and first test in commit 1, then one test or tight group per commit). Because `git add -p` cannot split untracked files or contiguous added blocks, stage an intermediate version from the working file without modifying it:

```bash
P=tests/test_elliptic_orbits.py                       # repo-relative
mode=100644; [ -x "<repo>/$P" ] && mode=100755
blob=$(sed -n '1,40p' "<repo>/$P" | git -C <repo> hash-object -w --stdin --path="$P")
git -C <repo> update-index --add --cacheinfo "$mode,$blob,$P"
```

- Pick any coherent set of line ranges (e.g. `sed -n '1,12p;30,52p'`), cutting at function and test boundaries so every group parses, compiles, and runs standalone. Put each import in the group that uses it, since lint hooks delete unused imports.
- For later groups, run the same commands with a wider range, ending with `git -C <repo> add -- "$P"`. Seeing `AM` in `git status -s` is expected.
- Use the same recipe to split one large addition to a tracked file by combining HEAD lines with the next block.

Inspect the staged version rather than the working file:

```bash
git -C <repo> diff --cached --stat -- "$P"     # this group's size
git -C <repo> diff --stat -- "$P"              # what is still to come
git -C <repo> show ":$P" | python3 -c 'import ast,sys; ast.parse(sys.stdin.read())'   # a staged .py must parse
```

Note in the hand-over if an intermediate staged group was not compiled standalone.

## What never gets staged

Exclude local-only files ignored per repo or globally: generated stubs, per-machine config, local writeups, and symlinked instruction files. Name explicit paths rather than relying on `git add -u`, and check `git check-ignore -v <path>` where instruction files are symlinks.

## Handing it over

When committing directly, commit each group after its checks and report the commit list, SHAs, and push status. Otherwise, verify what is staged before writing the hand-over:

```bash
git -C <repo> diff --cached --stat
```

State the absolute checkout path from `git -C <repo> rev-parse --show-toplevel`, branch, staged files and line counts, suggested message in an untagged fenced block (so no Run button renders), and remaining queue. When a main checkout of the same repo exists, state that it was untouched.

Expect me to edit messages freely, and do not second-guess remaining steps when I do.

## Waiting for the commit

When handing over staged commits for me to run, start the waiter in the background (`run_in_background` in Claude Code) after `diff --cached --stat` and before writing the hand-over, recording its task or process id:

```bash
<this skill>/scripts/wait-for-commit.sh <repo>
```

Do not use the Monitor tool, with which a watch is limited to 30 minutes. In harnesses without background-command wakeup, skip the waiter and resume on my "done". Run the waiter after the final group too so you run wrap-up steps once it lands.

Respond by the first word printed on wake:

- `LANDED`: what was staged is committed. Run `status -s` (and HEAD-against-expected checks in a replay), then stage the next group, start a new waiter, and hand over.
- `DIFFERS`: handle by reason after the semicolons:
  - Tree differs, index clean, base is an ancestor of HEAD: I edited staged code or the IDE staged whole files. Re-derive remaining groups from the working tree against HEAD, drop swallowed groups, report what differed and whether the commit still builds standalone, and continue.
  - When changes are still staged, only part of the group was committed. Report what remains staged and restart the waiter without staging more.
  - Base is not an ancestor, branch changed, or commit subject is external (e.g. a `snapshot ...` commit): an amend, reset, rebase, switch, or outside commit happened. Do not stage, and instead report the state of HEAD and wait.
- `WAITING`: deadline passed. If the group is still staged, verify HEAD and `git diff --cached --stat` match, restart the waiter silently, and note it in one line.
- `NOTHING-STAGED`: a sequencing error, so inspect state before continuing.

If I send any message during a wait, stop the waiter first (`TaskStop` or `kill`), then respond. Handle "done" with manual checks (`HEAD` vs base, `git diff --cached --quiet`, `status -s`), restarting the waiter if still uncommitted. Ignore notifications from stopped or superseded waiters with a one-line acknowledgment. Stage group k+1 only when group k is in `HEAD` and the index is empty.

At a stack boundary with a `git diff --cached --quiet && git switch -c <next branch>` block in the hand-over, pass `--branch <next branch>` to the waiter so it waits until the switch completes before reporting `LANDED`.

When staging multiple repos in one hand-over (e.g. merges), pass all of them (`wait-for-commit.sh <repo 1> <repo 2>`). When staging repo by repo, watch only the active repo.

In the first hand-over of a sequence, note once that the next group is staged about 20 s after the commit and that I can edit messages freely. Ask me to bring code edits back through you, and tell me that you pause the loop on any message from me.

## Hand the replay to a cheap session

Once a multi-step sequence is designed, you do not need judgment to execute it. Write the queue, step files, message files, and staging scripts into `commit-steps/` outside the repos, then launch one new top-level session per checkout on a cheap model per `references/replay-handoff.md`. Keep the first hand-over in the preparing session only for one or two commits.

## Commit messages

Write lowercase-leaning, imperative, concrete subjects explaining why when nonobvious:

- `add opt-in major step limit to the SNOPT options and wire it into the interface`

Prefix an issue key where one is asked for in my instruction file, and otherwise only when multiple distinct concerns share one branch. Keep subjects to one line.

## Merge commits

When a merge is staged with `git merge --no-ff --no-commit`, you do not need `git add`. Name both branches and summarize any conflict choices:

```
merge feature/orbit-fit (with integrations) into feature/orbit-plot
```

Include the checkout path and branch in the hand-over. When handing over to me, give `git -C <checkout> commit -m "<message>"` in its own numbered `bash` block, and where you commit, run it directly.

## The replay loop, for work ending in a refactor

When refactoring, moving, or renaming leaves edits tangled in the final tree, snapshot first and replay history cleanly from `HEAD`.

1. Snapshot into `.git/` (safe from temporary-file cleaners) and restore immediately:
   ```bash
   git -C <repo> stash push -u -m "replay snapshot <ticket>"
   git -C <repo> stash apply                 # tree restored, stash@{0} keeps the copy
   git -C <repo> rev-parse HEAD              # record the base
   ```
   Verify with `git -C <repo> stash list` and `git -C <repo> stash show --stat stash@{0}`. Stop if empty or missing.

2. Save a second independent copy outside the repo (in the folder given in my instruction file, and in the parent directory of the checkout otherwise, never `/tmp` or scratchpad):
   ```bash
   S=<durable dir> && mkdir -p $S
   git -C <repo> rev-parse HEAD > $S/<repo>.base
   git -C <repo> diff HEAD > $S/<repo>.final.patch
   git -C <repo> status --porcelain | awk '$1=="??"{print $2}' \
     | tar czf $S/<repo>.untracked.tgz -C <repo> -T -
   ```
3. Verify both copies before resetting:
   ```bash
   git -C <repo> apply --check --reverse $S/<repo>.final.patch
   tar tzf $S/<repo>.untracked.tgz
   ```

4. Reset to `HEAD`, then apply pieces in dependency order (behavior first, mechanical move last).
5. Build each step so every commit compiles, and run the full test suite once at the end.
6. Stage each step, and commit it where you commit, or start the waiter and hand over.

Before every step, run the safety check:

```bash
git -C <repo> rev-parse HEAD          # compare against $S/<repo>.base
git -C <repo> status -s               # anything modified unexpectedly?
git -C <repo> stash list              # snapshot still intact?
```

If the snapshot vanishes mid-replay, stop and re-snapshot from the current tree immediately. If `HEAD` moved or I edited a file, treat `HEAD` and the live tree as authoritative, rebuild remaining steps from them (never overwrite live edits with snapshot files), and report what you picked up.

If a snapshot is lost, check session transcripts before reporting loss (see the `orchestrate` skill). Verify reconstructions against a recorded `wc -l` or diffstat, and never fabricate lines to make the counts match. Stop and re-derive from `HEAD` if a step diff has an implausible size (e.g. 3 lines instead of ~30).

## Rules of a repository

Apply the staging rules of the instruction file of the repository on top of everything above. Such rules are e.g. the order of dependent repositories, files that are never staged, checks of comments, and a journal entry after the final commit.
