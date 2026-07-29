---
description: API route conventions
paths:
  - "src/api/**/*"
---

# API conventions

<!-- ── CONCEPT: subtree-scoped rule ──
`src/api/**/*` is bound to ONE subtree, so this rule could equally live
as src/api/CLAUDE.md — for a single directory the two mechanisms are
equivalent. Pick one convention repo-wide and stick to it. The glob rule
only becomes the clear winner when the files are spread by TYPE (see
tests.md). See CONCEPTS.md#claudemd-and-the-configuration-hierarchy -->

Loaded only for files under `src/api/`.

## Route shape

- Routes live in `src/api/<resource>/<verb>.ts`. One handler per file.
- Every handler is `async` and returns the typed `Response` helper, not
  raw `Response` constructors.

## Validation

- Inputs are validated with `zod` before reaching the handler body.
- Reject invalid inputs with `400` and `{ error: { code: "invalid_input",
  fields: { <field>: <issue> } } }`.

## Authn / authz

- Every route imports `requireSession()` and calls it first. Public
  routes opt out explicitly via `requireSession({ public: true })`.
- Authz checks come AFTER validation — never trust user input to compute
  the resource being authorized.

## Errors

- Throw `HttpError(<status>, <code>, <message>)`. The error middleware
  serializes it.
- Never `console.error` user-facing failures — they go through
  `logger.error({ ...context })`.
