#!/bin/sh

branch=""
max_minutes=120
settle=20
poll=2

usage() { echo "usage: wait-for-commit.sh [--branch NAME] [--max-minutes N] [--settle-seconds N] REPO [REPO ...]" >&2; exit 64; }

while [ $# -gt 0 ]; do
    case $1 in
        --branch) [ $# -ge 2 ] || usage; branch=$2; shift 2 ;;
        --max-minutes) [ $# -ge 2 ] || usage; max_minutes=$2; shift 2 ;;
        --settle-seconds) [ $# -ge 2 ] || usage; settle=$2; shift 2 ;;
        --) shift; break ;;
        -*) usage ;;
        *) break ;;
    esac
done
[ $# -ge 1 ] || usage

DIFF="diff --binary --full-index --no-color --no-ext-diff --no-textconv --no-renames"

short() { echo "$1" | cut -c1-7; }

repo_count=0
for repo in "$@"; do
    repo_count=$((repo_count + 1))
    top=$(git -C "$repo" rev-parse --show-toplevel 2>/dev/null) || { echo "not a git checkout: $repo" >&2; exit 64; }
    gitdir=$(git -C "$top" rev-parse --absolute-git-dir)
    base=$(git -C "$top" rev-parse HEAD) || exit 64
    head_branch=$(git -C "$top" symbolic-ref -q --short HEAD || echo "(detached)")
    if [ -z "$branch" ] && git -C "$top" diff --cached --quiet \
        && ! git -C "$top" rev-parse -q --verify MERGE_HEAD >/dev/null; then
        echo "NOTHING-STAGED $top: the index matches HEAD $(short "$base") on $head_branch, so no commit is coming"
        exit 3
    fi
    staged=$(git -C "$top" $DIFF --cached | shasum | cut -c1-40)
    eval "top_$repo_count=\$top gitdir_$repo_count=\$gitdir base_$repo_count=\$base branch_$repo_count=\$head_branch staged_$repo_count=\$staged"
done

snapshot() {
    all_done=1
    state=""
    i=0
    while [ $i -lt $repo_count ]; do
        i=$((i + 1))
        eval "repo_top=\$top_$i git_dir=\$gitdir_$i base_commit=\$base_$i"
        head=$(git -C "$repo_top" rev-parse -q --verify HEAD)
        cur=$(git -C "$repo_top" symbolic-ref -q --short HEAD || echo "(detached)")
        lock=0; [ -e "$git_dir/index.lock" ] && lock=1
        if [ -n "$branch" ]; then
            [ "$cur" = "$branch" ] || all_done=0
        else
            [ "$head" != "$base_commit" ] || all_done=0
        fi
        state="$state $head:$cur:$lock"
    done
}

report() {
    i=0
    while [ $i -lt $repo_count ]; do
        i=$((i + 1))
        eval "repo_top=\$top_$i base_commit=\$base_$i start_branch=\$branch_$i staged_hash=\$staged_$i"
        head=$(git -C "$repo_top" rev-parse HEAD)
        cur=$(git -C "$repo_top" symbolic-ref -q --short HEAD || echo "(detached)")
        want=${branch:-$start_branch}
        if { [ -n "$branch" ] && [ "$cur" != "$branch" ]; } || { [ -z "$branch" ] && [ "$head" = "$base_commit" ]; }; then
            if git -C "$repo_top" diff --cached --quiet; then left="nothing staged"; else left="changes still staged"; fi
            echo "WAITING $repo_top: HEAD still $(short "$head") on $cur, $left"
            continue
        fi
        why=""
        if ! git -C "$repo_top" merge-base --is-ancestor "$base_commit" "$head" 2>/dev/null; then
            why="$why; $(short "$base_commit") is not an ancestor of HEAD (amend, reset, rebase or switch)"
        fi
        [ "$cur" = "$want" ] || why="$why; branch is $cur, expected $want"
        if [ "$(git -C "$repo_top" $DIFF "$base_commit" "$head" | shasum | cut -c1-40)" != "$staged_hash" ]; then
            why="$why; the committed tree differs from what was staged"
        fi
        git -C "$repo_top" diff --cached --quiet || why="$why; the index still holds staged changes"
        count=$(git -C "$repo_top" rev-list --count "$base_commit..$head" 2>/dev/null || echo "?")
        subject=$(git -C "$repo_top" log -1 --format=%s "$head")
        what="$(short "$base_commit")..$(short "$head") on $cur, $count commit(s), HEAD \"$subject\""
        if [ -z "$why" ]; then
            echo "LANDED $repo_top: $what, exactly as staged"
        else
            echo "DIFFERS $repo_top: $what$why"
        fi
    done
}

deadline=$(( $(date +%s) + max_minutes * 60 ))
stable_since=""
last=""
while :; do
    snapshot
    now=$(date +%s)
    if [ $all_done -eq 1 ]; then
        if [ "$state" != "$last" ] || [ -z "$stable_since" ]; then
            stable_since=$now
        elif [ $((now - stable_since)) -ge "$settle" ]; then
            report
            exit 0
        fi
    else
        stable_since=""
    fi
    last=$state
    if [ "$now" -ge "$deadline" ]; then
        echo "deadline: stopped waiting after $max_minutes minutes"
        report
        exit 2
    fi
    sleep $poll
done
