---
description: Test file conventions
paths:
  - "**/*.test.ts"
  - "**/*.test.tsx"
  - "**/*.spec.ts"
---

# Test conventions

<!-- ── CONCEPT: path-scoped rule ──
The `paths:` globs in the frontmatter above make this file load ON MATCH:
any *.test.ts / *.test.tsx / *.spec.ts edit, in ANY package, pulls these
conventions in. One source of truth for a convention that follows a file
TYPE, not a directory. See CONCEPTS.md#path-scoped-rules -->

Loaded on-demand when an edited path matches `paths`.

- Test runner: `vitest`. Never use `jest`.
- Test files mirror their source: `foo.ts` → `foo.test.ts` in the same
  directory.
- Use `describe(<unitName>) > it(<behavior>)`. Top-level `it()` is
  banned.
- Mocks go through `vi.mock(...)` at the top of the file — never inside
  `beforeEach`.
- Each `it` block contains exactly one logical assertion path. If you
  need multiple, split into separate `it` blocks.
- No snapshot tests for anything non-trivial — they rot. Prefer explicit
  assertions.
