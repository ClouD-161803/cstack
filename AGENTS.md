# cstack

cstack is a public repository of agent skills. A skill is a folder `skills/<name>/` with a `SKILL.md`, and with the scripts and the tests of the skill in the same folder. The Stop hook of `hand-over` is in `hooks/`, and the manifest of the Claude Code plugin is in `.claude-plugin/`.

## Public form

- Write a skill without private lines, i.e. lines on the repositories, machines, tools, or people of one user. Write a private line into the `AGENTS.md` of this user instead, and say in the skill which fact is taken from the instruction file.
- In a skill, "I" is the user and "you" is the agent.
- Write each rule in one skill, and point at it from another skill by the name of the skill.
- Name a harness only where the mechanisms differ.
- Where you wrote a skill after the work of another person, give the credit in a comment below the frontmatter.
- Give each new skill a row in both tables of `README.md`.

## Changes

- Fix a bug test first, with the test in the `tests/` folder of the skill or of `hooks/`.
- Commit a finished change in small commits, each with a message of its own, and push them to `main`.

Verify: `scripts/check`
