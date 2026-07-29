# Acme Platform — Project Rules

<!-- ── CONCEPT: project scope ──
This file is CHECKED IN, so every teammate's clone loads it at the start
of every session (as a user message after the system prompt). Rules the
TEAM must follow belong here — never in ~/.claude/CLAUDE.md, which lives
on one machine only and is invisible to everyone else.
See CONCEPTS.md#claudemd-and-the-configuration-hierarchy -->

Project-root rules. Loaded for every file in this workspace.

## Languages and tooling

- TypeScript everywhere. No JavaScript (`.js`) files in `src/`.
- Package manager: `pnpm`. Never invoke `npm` or `yarn`.
- Node version: 22 LTS. CI uses `pnpm --frozen-lockfile`.

## Conventions

- All exported functions have explicit return types.
- Internal helpers are not exported. Co-locate them in the same file.
- Errors are `throw new Error(...)` with a structured message prefix:
  `"[<package>] <what failed>: <why>"`.

## Imports

<!-- ── CONCEPT: @import ──
The directive below pulls .claude/rules/testing.md in UNCONDITIONALLY:
the root file stays small, but the testing rules still load every
session. (That same file also carries a `paths:` glob — the simulator
dedupes; in a real repo pick ONE mechanism: import for always-load,
glob for load-on-match.) -->

@.claude/rules/testing.md
