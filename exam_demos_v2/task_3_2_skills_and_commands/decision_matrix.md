# Skill vs. CLAUDE.md vs. Slash command

Three ways to extend Claude Code with project-specific behavior. They
look similar from a distance and are wildly different in practice.

> Concept primer: [skill](../CONCEPTS.md#skill) ·
> [command](../CONCEPTS.md#command-slash-command) ·
> [CLAUDE.md hierarchy](../CONCEPTS.md#claudemd-and-the-configuration-hierarchy)

## At a glance

| Mechanism | Loaded | Scope | Best for |
|---|---|---|---|
| **CLAUDE.md** | ALWAYS (root) / **on directory match** (subdir) / **on glob match** (`.claude/rules/`) | Per-edit context | Conventions Claude must follow whenever it touches matching code. |
| **Skill** (`.claude/skills/<name>/SKILL.md`) | ON DEMAND — only when the model decides to invoke it, based on its `description` | Whole-task | A reusable, self-contained procedure with its own scratchpad / forked context. |
| **Slash command** (`.claude/commands/<name>.md`) | ON USER INVOCATION — only when the user types `/<name>` | Per-invocation | Workflows the user explicitly triggers: review, release, scaffold-component. |

## When to use which

### Use CLAUDE.md when…
- the rule is **always relevant** for the files in its scope,
- it's about *how* code should be written (tooling, conventions, error
  shapes),
- you want Claude to follow it without having to think about whether
  to follow it.

Example: "use `pnpm`, not `npm`" → root CLAUDE.md.

### Use a Skill when…
- the procedure is **multi-step** with its own intermediate state,
- the model should choose **when** to run it based on context (the
  description field is what triggers selection),
- the work produces **a lot of intermediate output** that the parent
  context does not need to retain → use `context: fork` to isolate.

Examples: bundle-size audit, security-audit, migrate-component.

### Use a Slash command when…
- a human explicitly wants to run **this exact workflow**, now,
- the workflow has a clear name a teammate would type
  (`/review`, `/release`, `/onboard`),
- you want to lock down the tool surface for that workflow
  (`allowed-tools` frontmatter).

Examples: `/review`, `/release v1.2.0`, `/scaffold-component Button`.

## Scope: project vs. user

| File path | Who sees it |
|---|---|
| `<repo>/.claude/commands/<name>.md` | Everyone with the repo cloned. Shipped via git. **Use this for team commands.** |
| `~/.claude/commands/<name>.md` | Only the local user. **For personal shortcuts.** |
| `<repo>/.claude/skills/<name>/SKILL.md` | Everyone with the repo cloned. Team skills. |
| `~/.claude/skills/<name>/SKILL.md` | Only the local user. Personal skills. |

## SKILL.md frontmatter

| Field | What it does |
|---|---|
| `description` | The PRIMARY signal Claude uses to decide whether to invoke the skill. Write it like a search query: "use when …". A weak description means a skill that never fires. |
| `context: fork` | Run the skill in a forked context. The parent gets the **final answer**, not the intermediate noise. Use for noisy or read-heavy procedures. |
| `context: same` (default) | Run inline in the current context. Use for short procedures whose intermediate output the parent needs. |
| `allowed-tools` | Whitelist of tools the skill may call. **Locks down blast radius** — a skill marked `Bash(pnpm build:*)` cannot run arbitrary shell commands. |
| `argument-hint` | Hint shown when the user invokes via `/skill-name <args>`. Documents the argument shape. |

## Anti-patterns

| Pattern | What goes wrong |
|---|---|
| Putting a multi-step procedure in CLAUDE.md | Loads into context every session, eats tokens even when irrelevant. Make it a skill instead. |
| Skill with `description: "code-related stuff"` | Never fires — the model can't tell when it applies. Be specific about triggers. |
| Skill with no `allowed-tools` | Has full agent capability — defeats the safety win of skills. Always whitelist. |
| Slash command duplicated in CLAUDE.md as "instructions" | The CLAUDE.md copy will drift out of sync. Pick one home — slash command. |
| Personal `~/.claude/commands/<name>.md` for team workflow | Only you have it. Move it to `<repo>/.claude/commands/`. |
