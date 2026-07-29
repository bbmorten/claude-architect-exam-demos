# Worked Scenarios — Plan vs Direct vs Combined

Each scenario lists the task, the right call, and the **why**.

> Concept primer: [plan mode](../CONCEPTS.md#plan-mode) ·
> [subagent](../CONCEPTS.md#subagent) ·
> [context window](../CONCEPTS.md#context-window). Scenario 1 is exam Q5.

---

### 1. Monolith → microservices (exam Q5)

**Task.** "Split the order-processing module out of the monolith into
its own service."

**Choice.** **Plan mode + Explore first.**

**Why.** Touches dozens of files; has multiple valid splits (HTTP vs
queue boundary, sync vs eventually consistent, what stays vs what
moves). The human needs to pick the boundary before any code is
written. Run an Explore subagent first to inventory every caller of
the order module; that inventory feeds the plan. Direct execution here
would commit to a boundary the team disagrees with.

---

### 2. Single-file bug fix with clear stack trace

**Task.** "Date validator throws on Feb 29 in non-leap years instead
of returning false. Stack trace points to `validators/date.ts:42`."

**Choice.** **Direct.**

**Why.** Single file, exact line, obvious fix. Plan mode is overhead.

---

### 3. Library migration affecting 45 files

**Task.** "Migrate from `moment` to `date-fns`."

**Choice.** **Explore + Plan mode + Direct execution per chunk.**

**Why.** 45 files = wide surface area. Multiple valid approaches:
big-bang single PR vs incremental per-feature PR vs codemod. Run an
Explore subagent to inventory every moment usage (which APIs, which
locales, edge cases). Plan mode produces a chunked plan with
verification between chunks. Direct execution per chunk after each is
reviewed.

---

### 4. Adding one conditional to a date validator

**Task.** "Reject dates more than 100 years in the past."

**Choice.** **Direct.**

**Why.** One function, one branch added, one test. The "should we?"
question was already answered before the task came in. Plan mode is
pure overhead.

---

### 5. Choosing between three integration approaches

**Task.** "Add Stripe Connect. We could use OAuth, direct accounts,
or destination charges — pick the right one for our marketplace."

**Choice.** **Plan mode.**

**Why.** Multiple valid approaches, tradeoffs the human cares about
(custody of funds, KYC obligations, dispute handling). Get the plan
written up with the comparison table BEFORE any code. The wrong
choice is expensive to undo because it leaks into the data model.

---

### 6. Renaming a private helper

**Task.** "Rename `validatePayload` to `parsePayload` in
`webhook.ts`."

**Choice.** **Direct.**

**Why.** One file, mechanical, reversible. Even if it's used in 20
places, the rename tool finds them. Plan mode is overhead.

---

### 7. Adding pagination to a list endpoint

**Task.** "Paginate the `/orders` list endpoint."

**Choice.** **Direct, with verification.**

**Why.** Localized change (one route, one DB query, one test). One
or two clarifying questions ("cursor or offset?") are fine inline —
no need for a full plan doc. After the change, verify with a manual
request to confirm `next_cursor` round-trips correctly.

---

### 8. Investigating a flaky test before fixing

**Task.** "The `WebhookProcessor` test fails ~10% of the time in CI."

**Choice.** **Explore subagent → then direct.**

**Why.** Need read-only discovery first: find the test, find its
dependencies, find what makes it non-deterministic (clock, random,
network, parallel state). Don't pollute the main session with the
grepping — let an Explore subagent come back with "here's the race
between the timer and the assertion". Then direct execution is a
2-line fix.

---

### 9. Adding a new field to a public API response

**Task.** "Add `currency` to every `/orders/*` response."

**Choice.** **Plan mode (short).**

**Why.** Even though the code change is small, the **decision space**
matters: backwards compatibility, default for old rows, OpenAPI doc
update, SDK regeneration, client communication. A short plan with
"here are the five places this lands" prevents shipping the API
change without the doc update.

---

### 10. Fixing a typo in a comment

**Task.** "Fix the typo `recieve` → `receive` in `webhook.ts:12`."

**Choice.** **Direct, no verification.**

**Why.** The smallest possible change. Anything more than "just edit
the file" is overhead.

---

## Pattern summary

| Signal | Lean toward |
|---|---|
| Stack trace points to a single file | Direct |
| > 3 files touched, > 1 service | Plan |
| Multiple valid approaches the human cares about | Plan |
| Read-heavy discovery before any decision | Explore subagent first |
| "Just fix it" + clear fix | Direct |
| Long-running migration | Explore → Plan → Direct (per chunk) |
| Tiny mechanical change | Direct |
| Public-API or data-model change | Plan (even if short) |
