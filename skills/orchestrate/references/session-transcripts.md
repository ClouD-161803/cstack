# Reading another session's transcript

Read a sibling session's transcript when its context is full, when it has gone silent, or when what it did is needed for a status hand-over. A transcript can be tens of megabytes long, hence the orchestrator finds the file, condenses it, and hands the condensed parts to reader agents, never reading the raw file into the orchestrator context.

## Finding the file

| Harness | Transcripts |
|---|---|
| Claude Code | `~/.claude/projects/<cwd>/<uuid>.jsonl`, described below |
| Codex | `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl`, one rollout per thread, with the `cwd` in its first `session_meta` record |
| OpenCode | the SQLite database `~/.local/share/opencode/opencode.db` |
| Antigravity | `~/.gemini/antigravity/brain/<id>/.system_generated/logs/transcript.jsonl`, and the same under `~/.gemini/antigravity-cli/` |
| T3 Code | `t3_thread_read` returns any thread's messages, whatever its provider |

Claude Code writes each session to `~/.claude/projects/<cwd>/<uuid>.jsonl`, where `<cwd>` is the session's working directory with every `/` replaced by `-`. A session in `/home/me/app` therefore writes under `~/.claude/projects/-home-me-app/`. A wrapper home of Claude Code keeps its sessions in `~/.config/<name>/claude-home/projects` with the same layout, and every such folder is found by `transcripts.stores()` in `scripts/`.

Match a session to its file in three steps:

1. Pick the folder from the session's `cwd`.
2. Compare the modification time of each file with the session's last activity.
3. Confirm the candidate by its first user turn.

A forked session's file is a near byte-identical copy of its parent's. The transcripts of a session's subagents and workflows are stored beside its file, in `<uuid>/subagents/` and `<uuid>/workflows/`.

## Condensing it

```bash
python3 <this skill>/scripts/condense_transcript.py ~/.claude/projects/<cwd>/<uuid>.jsonl --parts 3 --out <folder>
```

Write the parts outside the session scratchpad, which is wiped between days, and outside any repo, since everything the session read is in its transcript. Hand each part to a reader agent with the question it has to answer, merge their summaries in the orchestrator, and check each claim that matters against the files before acting on it.
