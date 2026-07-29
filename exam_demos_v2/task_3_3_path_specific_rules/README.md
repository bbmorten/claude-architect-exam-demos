# Path-specific Rules with `.claude/rules/*.md`

*(Task 3.3 — exam Q6)* A self-contained demo of `.claude/rules/<topic>.md`
files with YAML `paths:` frontmatter — the load-on-demand mechanism for
**cross-cutting** conventions that don't follow the directory tree.

The exam scenario: test conventions are spread throughout the codebase
(component tests in `src/components/`, hook tests in `src/hooks/`, API
tests in `src/api/`). Putting `tests.md` rules in a per-directory
CLAUDE.md means duplicating them in three places — and they drift. The
right answer is **one** `.claude/rules/tests.md` with
`paths: ["**/*.test.tsx"]` — it loads anywhere the glob matches.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Path-scoped rules](../CONCEPTS.md#path-scoped-rules)** —
  `.claude/rules/*.md` files load alongside CLAUDE.md and can carry YAML
  frontmatter with a `paths:` glob. A path-scoped rule loads **only when
  the model touches a matching file** — keeping context lean until the
  rule is relevant.
- **[CLAUDE.md and the configuration hierarchy](../CONCEPTS.md#claudemd-and-the-configuration-hierarchy)** —
  the always-loaded alternative. A per-directory CLAUDE.md is bound to a
  single directory; a glob rule follows a file *type* wherever it lives.
  That difference is the whole exam question.
- **[Context window](../CONCEPTS.md#context-window)** — the finite working
  memory that load-on-match protects: Terraform conventions never spend
  tokens on a React edit.

## Exam connection

- **Task 3.3** — *implement path-specific rules for conditional convention
  loading.*
- **Maps to sample question Q6** — for a convention that applies to files
  *spread across the codebase by type* (all test files), a glob-scoped
  rule beats per-directory CLAUDE.md files, which are bound to a single
  directory.
- **Anti-pattern this demo argues against:** pasting the same conventions
  into three per-directory CLAUDE.md files — three copies that drift, and
  a fourth to remember whenever a new package appears.

## Files

| File | What it shows |
|---|---|
| [fixture_workspace/.claude/rules/tests.md](fixture_workspace/.claude/rules/tests.md) | Topic rule with `paths: ["**/*.test.tsx"]`. Activates for any `.test.tsx` regardless of where it lives. |
| [fixture_workspace/.claude/rules/api.md](fixture_workspace/.claude/rules/api.md) | Topic rule with `paths: ["src/api/**/*"]`. Subtree-scoped — could equally live as `src/api/CLAUDE.md`. Shown here for comparison. |
| [fixture_workspace/.claude/rules/terraform.md](fixture_workspace/.claude/rules/terraform.md) | Topic rule with `paths: ["terraform/**/*"]`. Activates for IaC edits — keeps Terraform conventions out of the always-loaded context. |
| [fixture_workspace/src/api/users.ts](fixture_workspace/src/api/users.ts) | Placeholder file used to demonstrate which rules match. |
| [fixture_workspace/src/components/Button.test.tsx](fixture_workspace/src/components/Button.test.tsx) | Placeholder used to demonstrate the test glob match. |
| [match_simulator.py](match_simulator.py) | Offline driver. Given a list of file paths, prints which rules activate for each. **Pure Python — no API key.** |

## Run

```bash
# Default demo set (no args)
uv run python exam_demos_v2/task_3_3_path_specific_rules/match_simulator.py

# Explicit file list — try mixing types
uv run python exam_demos_v2/task_3_3_path_specific_rules/match_simulator.py \
    src/api/users.ts src/components/Button.test.tsx terraform/main.tf
```

## Topic rules vs. directory CLAUDE.md vs. root CLAUDE.md

| Need | Use | Why |
|---|---|---|
| Rules that apply ANYWHERE a file pattern matches (`**/*.test.tsx`) | **`.claude/rules/<topic>.md` with `paths:`** | One file, one source of truth, no duplication. |
| Rules that apply to one subtree (`src/api/**/*`) | EITHER `.claude/rules/api.md` OR `src/api/CLAUDE.md` | Topic file is more discoverable; subtree CLAUDE.md is closer to the code. Pick one and stick to it. |
| Rules that apply to every file in the repo | **Root `CLAUDE.md`** | Always loaded — that's exactly the contract you want. |
| Rules whose scope is "personal preference, every project I work on" | **`~/.claude/CLAUDE.md`** | User-level, not in repo. |

## The exam Q6 trap

The bad answer: paste the same test conventions into `src/components/
CLAUDE.md`, `src/hooks/CLAUDE.md`, `src/api/CLAUDE.md`. **Three copies
that will drift.** The first one to grow a new rule gets it; the
others don't.

The right answer: one `.claude/rules/tests.md` with
`paths: ["**/*.test.tsx"]`. Loads on demand for ANY component test
file in the repo. Adding a new package later? It just works — no
CLAUDE.md to remember to create.

## Glob semantics (gitignore-style, as the simulator implements)

| Pattern | Matches |
|---|---|
| `**/*.test.tsx` | Any `.test.tsx` at any depth. |
| `src/api/**/*` | Every file under `src/api/` at any depth. |
| `src/api/*.ts` | Only direct children of `src/api/` — `src/api/foo/bar.ts` does NOT match. |
| `*.config.js` | Only top-level config files — nested ones don't match without `**/`. |

> Use `**/` when you mean "at any depth". Use a single `*` only for
> "direct children of one specific directory". Getting this wrong is
> the most common reason a rule that *looks* right never fires.

## Anti-pattern contrast

| Anti-pattern | What breaks |
|---|---|
| Per-directory CLAUDE.md repeating the same test conventions | Three copies. They drift. |
| Topic rule with no `paths:` frontmatter | Behaves like always-loaded for some clients; behaves like never-loaded for others. Either add globs or `@import` from root. |
| Glob `src/api/*` for "everything under api" | Misses `src/api/users/handler.ts`. Use `src/api/**/*`. |
| `paths: ["*.test.tsx"]` for "any test file" | Only matches tests at the workspace root. Use `**/*.test.tsx`. |
