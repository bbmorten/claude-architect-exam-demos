# CLAUDE.md Hierarchy & @import

*(Task 3.1)* A self-contained demo of how Claude Code resolves the
CLAUDE.md hierarchy — user-level → project root → walked-down directory
files → topic rules under `.claude/rules/`.

The core diagnosis: when a teammate joins and "doesn't see the team
rules", it's almost always because the rules live in **their own**
`~/.claude/CLAUDE.md` (user-level, machine-local) instead of in the
project's checked-in `CLAUDE.md`. The fix is to relocate them into the
repo so they ship with every clone.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[CLAUDE.md and the configuration hierarchy](../CONCEPTS.md#claudemd-and-the-configuration-hierarchy)** —
  a markdown file of persistent instructions, loaded at the start of every
  session (as a user message after the system prompt). There are three
  scopes — user, project, directory — and all discovered files are
  **concatenated**, broadest → most specific; nothing overrides anything.
  `@import` pulls in external files to keep the root file modular.
- **[Path-scoped rules](../CONCEPTS.md#path-scoped-rules)** —
  `.claude/rules/*.md` files whose YAML `paths:` glob makes them load
  **only when the model touches a matching file**, keeping context lean
  until the rule is relevant.
- **[Context window](../CONCEPTS.md#context-window)** — the model's finite
  working memory for a session. It is *why* the scoping machinery exists:
  an always-loaded rule costs tokens in every session, so rules should
  load only where they apply.

## Exam connection

- **Task 3.1** — *configure CLAUDE.md files with hierarchy, scoping, and
  modular organization.*
- **Q4-style diagnosis** — "a new teammate doesn't see the team rules" →
  because the rules live in *user* scope (`~/.claude/CLAUDE.md`), which is
  never shared via version control. The fix is to move them to *project*
  scope, where every clone gets them.
- **Anti-pattern this demo argues against:** putting team conventions in
  user-scope CLAUDE.md (they exist on one machine only) — or dumping every
  topic into one enormous always-loaded root file instead of scoping by
  directory or glob.

## Files

| File | What it shows |
|---|---|
| [fixture_workspace/CLAUDE.md](fixture_workspace/CLAUDE.md) | Project-root rules: monorepo-wide tooling and conventions. Imports the testing rules via `@.claude/rules/testing.md`. |
| [fixture_workspace/packages/api/CLAUDE.md](fixture_workspace/packages/api/CLAUDE.md) | Directory-level rules. Loaded only when the edited file lives under `packages/api/`. |
| [fixture_workspace/packages/web/CLAUDE.md](fixture_workspace/packages/web/CLAUDE.md) | Directory-level rules for the Next.js app. Loaded only for files under `packages/web/`. |
| [fixture_workspace/.claude/rules/testing.md](fixture_workspace/.claude/rules/testing.md) | Topic rules with YAML frontmatter (`paths: ["**/*.test.*"]`). Activates **on demand** when an edited path matches the glob, regardless of which package the file lives in. |
| [diagnose.py](diagnose.py) | Offline driver. Given a file path inside `fixture_workspace/`, prints the exact load order Claude Code would use. **Pure Python — no API key.** |

## Run

```bash
# An API source file: root + api/ rules
uv run python exam_demos_v2/task_3_1_claude_md_hierarchy/diagnose.py packages/api/users.ts

# A web source file: root + web/ rules
uv run python exam_demos_v2/task_3_1_claude_md_hierarchy/diagnose.py packages/web/app/page.tsx

# An API test file: root + api/ + testing topic rule
uv run python exam_demos_v2/task_3_1_claude_md_hierarchy/diagnose.py packages/api/users.test.ts
```

## The four layers of CLAUDE.md → four placement decisions

| Layer | Where | Loaded when | What goes here |
|---|---|---|---|
| User-level | `~/.claude/CLAUDE.md` | Always, every session | **Personal preferences only.** "Use `rg` not `grep`", "prefer concise answers". Never team rules. |
| Project root | `<repo>/CLAUDE.md` | Always, in this repo | Repo-wide rules every contributor must follow: language, package manager, error formats. |
| Directory | `<repo>/<subdir>/CLAUDE.md` | Only when editing files **under that directory** | Rules specific to one package or service: framework, ORM, response shape. |
| Topic rule | `<repo>/.claude/rules/<topic>.md` with `paths:` frontmatter | When an edited file matches the glob | Cross-cutting concerns that don't follow the directory tree: test conventions, accessibility, security checklist. |

## The trap (the diagnosis pattern)

**Symptom.** "Claude keeps using `npm` in PRs from my new teammate even
though we agreed on `pnpm`."

**Wrong reflex.** Tell the teammate to "remind Claude" every session.
That works once and then drifts.

**Diagnosis.** Run `/memory` (in Claude Code) — it lists which CLAUDE.md
files were loaded. If the `pnpm` rule isn't in the list, it isn't in a
checked-in CLAUDE.md. It probably lives in the original author's
`~/.claude/CLAUDE.md` — which is on **their machine only**.

**Fix.** Move the rule from `~/.claude/CLAUDE.md` into the repo's
`CLAUDE.md`. Now every clone gets it.

## `@import` — keeping the root file small

The root `CLAUDE.md` imports `.claude/rules/testing.md` with the
`@.claude/rules/testing.md` directive. That makes the root file readable
while still loading test conventions repo-wide. (You could equally rely
on the topic-rule glob match to load it on demand — `@import` is the
right call when the rules should ALWAYS load, glob match is the right
call when they should load **only** for matched files.)

## Anti-pattern contrast: dumping everything in the root

| Anti-pattern | Why it bites |
|---|---|
| Putting `packages/api/` framework rules in the root `CLAUDE.md` | Every web edit also loads them — wasted context, conflicting Fastify vs. Next.js guidance. |
| Putting team conventions in `~/.claude/CLAUDE.md` | They live on one machine only. New teammates see none of them. |
| One enormous root `CLAUDE.md` with every topic inline | Hard to review, hard to keep current. Split into `.claude/rules/<topic>.md` and `@import` what should always load. |
| Topic rule with no `paths:` frontmatter | Behaves like always-loaded — defeats the load-on-demand point. Either add a glob, or put it in root and `@import` it deliberately. |
