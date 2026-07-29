# packages/web — Web app rules

<!-- ── CONCEPT: directory scope ──
Loaded only for edits under packages/web/. The api/ and web/ files can
give CONFLICTING framework guidance safely (Fastify vs. Next.js) because
they never load for the same edit — that is the point of directory scope.
See CONCEPTS.md#claudemd-and-the-configuration-hierarchy -->

Loaded ONLY when Claude is editing files under `packages/web/`.

## Framework

- Next.js App Router (`app/` directory). No `pages/` router.
- Server Components by default; mark `"use client"` only when needed
  (state, effects, browser APIs).

## Styling

- Tailwind utility classes only. No CSS modules, no styled-components.
- Color tokens come from `tailwind.config.ts` `theme.colors` — never
  hard-coded hex.

## Data fetching

- Server Components call internal API via the typed `api` client in
  `packages/web/lib/api.ts`. No direct `fetch` to external URLs from
  components.
