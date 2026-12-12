# cstack

Enforcing agentic behavior to make your interactions pleasant.

## Skills

I do not believe blindly copying somebody else's skills is beneficial. The _ideas_ contained in these skills may, however, be useful for your workflow, once adopted to your environment.

| Skill | What |
|---|---|
| `clarify` | The primitive for asking questions with the harness pop-up tool, with enough context for you to take a meaningful decision without reading anything else. Heavily composed into other skills.
| `hand-over` | This is by far my best skill. The agent should only communicate what you NEED to know. And clearly tell you when it is done. |
| `dev-loop` | Testing small production changes by hand on an offline preview, with rapid turnover. |
| `night-shift` | Overnight runs that self-verify their work. Remove the daily back and forth. |
| `context-handoff` | Old thread -> New thread |
| `orchestrate` | Delegating to subagents, sibling sessions, and long jobs, while staying in control of them. |
| `ui-verify` | Every UI change is clicked through, recorded, and then bug-hunted by a model of another vendor. |
| `codex-verify` | An adversarial second opinion from another vendor, for a result you cannot check against reference data. |
| `commit-sequence` | Small commits, one concern each, in an order that builds at every step. |
| `paper-search` | arXiv, Crossref, and OpenAlex from the shell, with the full text of an arXiv paper. No MCP server. |
| `youtube` | The transcript and the details of a YouTube video, from the shell. No MCP server. |
| `ro` | `/ro <question>`: an answer, and nothing changed. |

## Installing

If you really do want to copy them blindly, you can.

In Claude Code:

```sh
claude plugin marketplace add ClouD-161803/cstack && claude plugin install cstack@cstack
```

In any other harness (Codex, OpenCode, Pi, and Antigravity are the ones I use and respect):

```sh
npx skills add ClouD-161803/cstack
```

## License

`cstack` is [MIT](/LICENSE.md).

I make public ideas that are both _novel_ and _generalizable_.

The rest, you do not need to see, or at least not from me: I would strongly recommend [tstack](https://github.com/t3dotgg/tstack), [pstack](https://github.com/cursor/plugins/tree/main/pstack/skills), and [mattpocock/skills](https://github.com/mattpocock/skills)
