---
description: React component test conventions
paths:
  - "**/*.test.tsx"
---

# React component test conventions

<!-- ── CONCEPT: cross-cutting glob rule (the Q6 answer) ──
Component tests live in many folders, but they are all *.test.tsx — a
file TYPE, not a directory. One glob-scoped rule is the single source
of truth; per-directory CLAUDE.md copies would drift. Note the `**/` in
the frontmatter glob: a bare `*.test.tsx` would only match at the root.
See CONCEPTS.md#path-scoped-rules -->

Loaded only when the edited file matches `**/*.test.tsx`. Cross-cutting:
applies to every component test in the repo regardless of folder.

## Library

- `@testing-library/react` + `vitest`. Never enzyme. Never shallow rendering.

## Selectors (in priority order)

1. `getByRole(<role>, { name: <accessibleName> })`
2. `getByLabelText(...)`
3. `getByText(...)`
4. `getByTestId(...)` — last resort. If you reach for this, prefer adding
   an accessible label and using `getByRole` instead.

Never use class names or tag names as selectors.

## User interactions

- `userEvent.setup()` once per test, not per interaction.
- `await userEvent.click(...)`. Always `await`.

## Assertions

- Prefer `expect(element).toBeVisible()` over `toBeInTheDocument()` —
  visible is stricter and catches `hidden` / `display: none` regressions.
- Use `findBy*` to wait for async UI. Don't combine `getBy*` with
  `waitFor`.
