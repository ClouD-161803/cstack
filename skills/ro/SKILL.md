---
name: ro
description: Use only when the user types /ro <question>, or $ro in Codex.
argument-hint: <question>
disable-model-invocation: true
disallowed-tools:
  - Edit
  - Write
  - NotebookEdit
  - SendMessage
  - Bash(git add *)
  - Bash(git -C * add *)
  - Bash(git checkout *)
  - Bash(git -C * checkout *)
  - Bash(git switch *)
  - Bash(git -C * switch *)
  - Bash(git restore *)
  - Bash(git -C * restore *)
  - Bash(git reset *)
  - Bash(git -C * reset *)
  - Bash(make *)
  - Bash(cmake --build *)
---

# /ro: answer only

- Read anything you need for the answer: files, git history, logs, issue trackers, notes, the web. Delegate only to agents that cannot write, e.g. Explore, Plan, and claude-code-guide in Claude Code. In a harness without a read-only agent type, read it yourself.
- Change nothing. Do not edit files, write files outside the session's scratch directory, stage, switch branches, stash, or build. Do not write to issue trackers, wikis, code hosts, notes, or memory, and do not message other sessions. A command that only reads is fine when the question cannot be answered without it, e.g. a test against an existing build or a script that only prints.
- Propose rather than apply. If the user asks for options or a fix, give them as text (a numbered list, a diff in a code block) and stop there.
- When a proper answer is impossible without a change (a build, a probe file, a branch switch), the change is not allowed in this mode. Say what and why in one line, and answer as far as you can by reading.

The mode is in force for this question and every follow-up question after it. It is lifted when the user asks for a change in plain words, e.g. "go ahead" or "apply option 2". A mention of a fix in a question is not a lift. Once the mode is lifted, work normally until the user types `/ro` again.

A denied call is the rule working. Never route around it with another tool, such as `sed -i`, a shell redirect, or a general-purpose subagent. For follow-up questions in Claude Code, and in every harness without such a block, this text is the only safeguard.
