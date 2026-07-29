# Skills and Slash Commands

*(Task 3.2)* A self-contained demo of the three project-extension
mechanisms — CLAUDE.md, Slash commands, and Skills — and the rationale
for `context: fork` on a skill that's noisy enough to pollute the
parent context.

The core teaching: each mechanism has a **different load trigger**.
CLAUDE.md loads automatically; slash commands fire on user invocation;
skills fire when the model decides their `description` matches the
task. Putting team rules in the wrong mechanism is the #1 source of
"why isn't Claude doing the thing we agreed on?"

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Skill](../CONCEPTS.md#skill)** — a `SKILL.md` file of instructions or a
  workflow that the agent **loads on demand** when relevant (or that you
  invoke with `/name`). Unlike CLAUDE.md (always loaded), a skill's *body*
  only enters context when it's used. Frontmatter levers: `context: fork`,
  `allowed-tools`, `argument-hint`.
- **[Command (slash command)](../CONCEPTS.md#command-slash-command)** — a
  reusable instruction invoked by typing `/name`. Project-scoped commands
  live in `.claude/commands/` (shared via version control); personal ones
  in `~/.claude/commands/`.
- **[CLAUDE.md and the configuration hierarchy](../CONCEPTS.md#claudemd-and-the-configuration-hierarchy)** —
  the always-loaded contrast: persistent instructions loaded at the start
  of every session. The wrong home for a multi-step, sometimes-relevant
  procedure.
- **[Subagent](../CONCEPTS.md#subagent)** — a specialized assistant in its
  own context window that returns a **summary** to the main conversation.
  `context: fork` on a skill is the skill-level equivalent of that
  isolation.
- **[Context window](../CONCEPTS.md#context-window)** — the finite working
  memory both `context: fork` and load-on-demand are protecting: build
  noise and always-loaded procedures both spend it.

## Exam connection

- **Task 3.2** — *create custom slash commands and skills for repeated
  workflows.*
- **Maps to sample question Q4** — a team `/review` command that "every
  developer gets when they clone the repo" belongs in the project's
  `.claude/commands/` — not user scope, not CLAUDE.md, not a made-up
  config key.
- **Anti-pattern this demo argues against:** pasting an on-demand,
  multi-step procedure into the always-loaded CLAUDE.md (it eats tokens
  every session), or keeping a team workflow in `~/.claude/commands/`
  where only one person has it.

## Files

| File | What it shows |
|---|---|
| [fixture_workspace/.claude/commands/review.md](fixture_workspace/.claude/commands/review.md) | A **project-scoped slash command**. Ships in git, every teammate gets it. Tool surface locked down via `allowed-tools`. Argument hint, structured output contract. |
| [fixture_workspace/.claude/skills/audit-bundle-size/SKILL.md](fixture_workspace/.claude/skills/audit-bundle-size/SKILL.md) | A **forked-context skill**. `description` is written as a trigger query so the model knows when to invoke. `context: fork` isolates the noisy build output so only the summary reaches the parent. |
| [fixture_workspace/.claude/skills/audit-bundle-size/eval.py](fixture_workspace/.claude/skills/audit-bundle-size/eval.py) | Placeholder script the skill invokes. Real implementation would diff `dist/stats.json` against a cached base ref. |
| [decision_matrix.md](decision_matrix.md) | The three-way comparison: skill vs. CLAUDE.md vs. slash command — when each is the right home. |

## Run

This demo is configuration + walk-through; there is no Python driver.
Read the fixture files (they're the deliverable), then the decision
matrix.

```bash
# Inspect the fixture
ls -R exam_demos_v2/task_3_2_skills_and_commands/fixture_workspace/.claude
```

In a real repo, with these files in place, `/review main` would run
the team's review checklist against the diff with `main`, and the
model would invoke `audit-bundle-size` autonomously when a PR touches
the web bundle entry points.

## Decision: which mechanism for which need

| You want… | Use |
|---|---|
| Rule that applies to every edit in `packages/api/` | **CLAUDE.md** at `packages/api/CLAUDE.md` |
| Rule that applies to every `*.test.ts` file regardless of location | **CLAUDE.md** topic rule with `paths:` glob |
| A workflow a teammate explicitly triggers — `/review`, `/release` | **Slash command** at `.claude/commands/<name>.md` |
| A reusable procedure the model invokes based on context | **Skill** at `.claude/skills/<name>/SKILL.md` |
| The above, but the procedure is noisy and clutters the parent context | **Skill with `context: fork`** |
| Personal "use `rg` not `grep`" preference | `~/.claude/CLAUDE.md` (user-level, **not** in repo) |
| Personal `/my-stuff` shortcut | `~/.claude/commands/my-stuff.md` (user-level) |

## Why `context: fork` on the bundle audit

A bundle audit involves:

- a build (lots of stdout),
- parsing a large `stats.json`,
- walking a dependency graph,
- comparing against a cached base.

If that all lands in the parent context, two things go wrong:

1. **The parent's window fills with build noise** — by the time it
   answers the next question, half its context budget is gone.
2. **Subsequent reasoning gets distracted** by the intermediate
   artifacts that were only useful to the audit itself.

With `context: fork`, the skill runs in its own context window,
returns ONLY the structured summary (the table + suggestions), and the
parent stays clean. This is the same isolation principle as
delegating to a subagent — `context: fork` is the skill-level
equivalent.

## Anti-pattern contrast

| Anti-pattern | What goes wrong | The fix |
|---|---|---|
| Bundle audit procedure pasted into root `CLAUDE.md` | Loads every session even when not relevant. Eats tokens. | Make it a skill with a sharp `description`. |
| Skill with `context: same` for noisy procedure | Build output pollutes the parent context window. | `context: fork`. |
| Slash command duplicated as "/review checklist" in CLAUDE.md | The two copies drift apart over time. | One home: the slash command. |
| `description: "audits things"` on a skill | Never fires — too generic. | Trigger-query phrasing: "use when a PR touches the web entry point". |
| Team `/review` command in `~/.claude/commands/` | Only one person has it. | Move to `<repo>/.claude/commands/` and commit. |
