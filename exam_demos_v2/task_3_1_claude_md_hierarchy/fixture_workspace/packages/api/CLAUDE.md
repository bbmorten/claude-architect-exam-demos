# packages/api — API service rules

<!-- ── CONCEPT: directory scope ──
A CLAUDE.md in a subdirectory loads only when the edited file lives
under it. These Fastify/Drizzle rules never spend context on a web-app
edit — and never conflict with the Next.js guidance in packages/web/.
They ADD to the root file's rules; they don't replace them.
See CONCEPTS.md#claudemd-and-the-configuration-hierarchy -->

Loaded ONLY when Claude is editing files under `packages/api/`.

## Framework

- Fastify (not Express). All handlers are `async`.
- Routes register through `app.register(plugin)`; never call `app.get/post`
  directly outside a plugin module.

## Database

- Drizzle ORM over `postgres` driver. No raw SQL strings except in
  migrations under `packages/api/migrations/`.
- Every query that takes user input goes through `db.query.<table>.findFirst`
  / `findMany` with `where` clauses — never string-interpolated SQL.

## HTTP

- 4xx responses use `reply.code(...).send({ error: { code, message } })`.
- 5xx responses MUST NOT leak internal messages — log them, return a
  generic `{ error: { code: "internal_error" } }`.
