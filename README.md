# cstack

cstack is the set of skills I wrote for my own work with coding agents. A skill is a folder with a `SKILL.md` file, which an agent loads when a task calls for it. Each skill is written without anything of my own repositories, machines, or tools in it, and the facts of a repository are taken from its `AGENTS.md`.

## Skills

| Skill | What it is for |
|---|---|
| `clarify` | The agent questions me before a task and keeps a record of every question, hence a question is not lost when a popup is dismissed. |
| `hand-over` | A turn ends with my questions answered first, a numbered list of what is left for me, and a question popup for each decision. |
| `dev-loop` | I test small changes by hand on a preview, and they are published as one pull request once I approve every change. |
| `night-shift` | Nobody watches the work, which goes from a queue of requests to merged pull requests by a deadline. |
| `context-handoff` | The role of a session with a full context window is moved to a fresh session, with a brief. |

## Install

In Claude Code, cstack is a plugin.

```sh
claude plugin marketplace add ClouD-161803/cstack && claude plugin install cstack@cstack
```

With the plugin the skills are named `cstack:<name>`, and the Stop hook of `hand-over` is installed as well. `python3` is required for the hook. In any other harness, i.e. another program that runs a model (Codex, OpenCode, or Antigravity), install the skills with the command below.

```sh
npx skills add ClouD-161803/cstack
```

Use one route per harness, since with both every skill is installed twice. Update with `claude plugin update cstack@cstack` or with `npx skills update`.

## Always on

`hand-over` is followed in every session once the line below is in your global `AGENTS.md` or `CLAUDE.md`.

```
Load my `hand-over` skill before the first hand-over of a session, and follow it at the end of every turn.
```

In Claude Code the Stop hook `hooks/handover-gate.py` is the check of this skill. With it a session is returned to work in three cases.

- Files were changed after the last passing run of the check of their repository.
- A decision was left to you in the text of the message.
- The user interface was changed, and the agent did not look at the result.

The check of a repository is the command on the line ``Verify: `<command>` `` of its `AGENTS.md`. The third case is skipped in a session in which you asked for a dev loop, since you test each change by hand there.

The hook can be extended with two environment variables. `HANDOVER_GATE_UI_SEGMENTS` is a comma-separated list of folder names, and a `.js`, `.ts`, or `.mjs` file below one of them counts as a file of the user interface. `HANDOVER_GATE_CHILD_CHECK` is the path of a shell script that is run with the id of the session. With an exit status of 0 the session counts as one that another agent started, and the last two cases are skipped in it.

## Make them yours

Do not edit a skill for a private setting, since an update would overwrite it. Write the setting in your own `AGENTS.md` instead. In each skill, the facts below are taken from an instruction file.

| Skill | Facts |
|---|---|
| `hand-over` | the `Verify:` line of each repository, and your shell |
| `clarify` | a folder for the records |
| `dev-loop` | the preview command, the fast check, what is skipped in a dev loop, and who merges |
| `night-shift` | the checks, who merges, the issue templates, the path of the queue, and where a shift ends |
| `context-handoff` | a journal or the notes of the project |

## License

cstack is published under the MIT license. The rules of proof and of review in `night-shift` follow the `full-stop` and `full-send` skills of [tstack](https://github.com/t3dotgg/tstack) by Theo Browne.
