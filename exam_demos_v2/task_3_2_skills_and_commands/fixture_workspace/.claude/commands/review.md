---
# ── CONCEPT: command frontmatter ──
# `description` is what the command list shows; `argument-hint` documents
# the argument shape at the prompt; `allowed-tools` locks the workflow's
# tool surface — /review can read, grep, and run git, but it cannot Edit
# or Write. See CONCEPTS.md#command-slash-command
description: Run the team's PR review checklist on the current diff
argument-hint: "[base-branch]"
allowed-tools:
  - Bash
  - Read
  - Grep
  - Glob
---

# /review

<!-- ── CONCEPT: slash command (user-invoked, project-scoped) ──
This file IS the prompt: typing `/review main` injects this markdown as
the instruction, with `main` as the argument. Nothing here loads until a
human types the command. And because it lives in the PROJECT's
.claude/commands/, it ships with every clone — the Q4 answer. A copy in
~/.claude/commands/ would exist on one machine only.
See CONCEPTS.md#command-slash-command -->

Run the team's standard pre-merge review against the current branch.

If an argument is given, treat it as the base branch (default: `main`).

## Steps

1. Get the diff: `git diff <base-branch>...HEAD`.
2. For each changed file, check against the team checklist below.
3. Output findings grouped by file. Use the format:
   `<file>:<line>  <severity>  <issue>`
4. Severity is one of `blocker`, `major`, `nit`. Only block on `blocker`.

## Team checklist

### Correctness
- Functions that take user input validate before use.
- Error paths return structured errors (`{ error: { code, message } }`),
  never leak internal stack traces.
- Async functions handle rejection — no floating promises.

### TypeScript
- Exported functions have explicit return types.
- No `any` introduced. `unknown` + narrowing is fine.
- No `// @ts-ignore` without a `TODO(<owner>):` comment.

### Tests
- New code paths have at least one test.
- Tests use `vitest`, not `jest`.
- Bug fixes include a regression test that fails without the fix.

### Performance (only flag if the diff is in a hot path)
- No new N+1 database queries.
- Tight loops don't allocate inside the loop.

## Output contract

End with a one-line verdict:
- `VERDICT: approve` — no blockers
- `VERDICT: request-changes` — one or more blockers
- `VERDICT: comment` — only nits / majors, leave decision to author
