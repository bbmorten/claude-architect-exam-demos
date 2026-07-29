# Task 2.2 — Structured Error Responses for MCP Tools

> **Task statement.** When an MCP tool fails, it must report failure in a
> shape that lets the **agent make a recovery decision** — not as an opaque
> `"Operation failed"` string that forces the agent to guess between
> retrying blindly and giving up.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Structured tool errors and `isError`](../CONCEPTS.md#structured-tool-errors-and-iserror)**
  — MCP tools report failure with an `isError` flag (the API-level equivalent
  is `is_error: true` on a `tool_result`). A boolean isn't enough for good
  recovery, so a well-designed error also carries structured metadata:
  - **`errorCategory`** ∈ *transient* (timeout, unavailable) / *validation*
    (bad input) / *business* (policy violation) / *permission* (access
    denied) — each category implies a different recovery move.
  - **`isRetryable`** — whether retrying could possibly help. This is what
    prevents wasted retries: retrying a *validation* error never helps.
- **Access failure vs. valid empty result** — "the query succeeded and found
  nothing" is a **success** (`Success` with `matchCount: 0`), not an error.
  Conflating the two makes the agent retry or escalate when nothing was
  wrong. See [CONCEPTS.md](../CONCEPTS.md#structured-tool-errors-and-iserror).
- **[`tool_use` / `tool_result`](../CONCEPTS.md#tool_use-and-tool_result-blocks)**
  — failures ride back on the same channel as successes: you still return a
  `tool_result`, never drop it or throw the error away. That is how the
  model *learns* the call failed and can recover.
- **[Subagent](../CONCEPTS.md#subagent)** — recovery is owned by the
  subagent: transient retries happen inside the subagent's own context
  window, so the coordinator only ever sees the de-noised outcome.

## Exam connection

- **Task 2.2** — *design structured error responses that let the agent make
  a recovery decision.*
- **Maps to sample question Q8** — the "generic errors hide context"
  anti-pattern: a structured `isError` with a category and retryability
  beats `"Operation failed"`. The same contract is reused cross-cutting in
  Task 5.3 (error propagation in multi-agent systems).
- **Anti-pattern this demo argues against:** the opaque failure string. It
  tells the agent *that* something failed but not *what kind*, so the agent
  can only retry blindly (burning calls on validation/business errors that
  fail identically every time) or give up entirely (abandoning a transient
  blip one retry would have cleared).

## What this demo teaches

- MCP tool failures should carry **structured metadata** (an `errorCategory`,
  an `isRetryable` boolean, a customer-friendly `description`, optional
  `retryAfterMs`, and `remediation`) — not free-form prose.
- The agent then routes by category: **transient** → back off + retry,
  **validation** → fix the input, **business** → relay the reason,
  **permission** → never retry with the same identity.
- A **successful empty result** is *not* an error. Modelling it as a
  `Success` with `matchCount: 0` makes the distinction structural so the
  agent never confuses "0 rows" with "I couldn't reach the service".
- Recovery is owned by the **subagent**: transient retries happen in the
  subagent's context, so the coordinator only sees the de-noised outcome —
  Completed / No matches / Cannot complete / Unresolved-after-retries.

## Where the code lives

This task was implemented before the exam-demo folder existed, so rather
than duplicate it, this README points at the canonical implementation:

➡️ **[../../structured_errors_demo/](../../structured_errors_demo/)**

### Files in that folder

| File | What it shows |
|---|---|
| [errors.py](../../structured_errors_demo/errors.py) | The structured-error data model — four `errorCategory` values, the `isRetryable` contract, `to_mcp()` serialization, `Success` / `empty_result()` (empty ≠ error), and `opaque_failure()` for contrast. **Pure — no SDK.** |
| [mock_mcp.py](../../structured_errors_demo/mock_mcp.py) | A mock order-fulfillment MCP server (`check_inventory`, `place_order`) that deterministically returns every category. Pure `do_*` logic + a lazily-built `create_sdk_mcp_server`. |
| [recovery.py](../../structured_errors_demo/recovery.py) | Pure recovery policy `decide()` + local retry loop `run_with_recovery()`, plus an **offline driver that needs no API key**. |
| [coordinator.py](../../structured_errors_demo/coordinator.py) | The live Claude Agent SDK demo: a coordinator delegates to a `fulfillment` subagent that recovers from transient errors locally and escalates only what it can't fix. |

## Run

```bash
# Offline — recovery policy classifying every scenario. NO API key needed.
uv run python structured_errors_demo/recovery.py

# Live — coordinator + fulfillment subagent (needs ANTHROPIC_API_KEY).
uv run python structured_errors_demo/coordinator.py
```

## The four error categories → four recovery strategies

| `errorCategory` | `isRetryable` | Example | What the agent does |
|---|---|---|---|
| `transient` | **true** | warehouse `503`, timeout, rate limit | Back off `retryAfterMs`, retry (≤ N). Resolve locally; escalate only if it never clears. |
| `validation` | false | malformed SKU, negative quantity | Fix the input, then call once more. A blind retry is wasted. |
| `business` | false | order over the limit, embargoed region | **Never retry.** Relay the customer-friendly `description` + `remediation`. |
| `permission` | false | account not authorized to order | **Never retry** with the same identity. Report that authorization is needed. |

Plus the case that is **not** an error at all:

| Outcome | Shape | What the agent does |
|---|---|---|
| valid empty result | `Success` with `matchCount: 0` (**no `isError`**) | Report "no matches" and move on. Never retry — nothing failed. |

## Anti-pattern contrast

`opaque_failure()` in `errors.py` returns the shape to avoid:

```json
{ "isError": true, "content": [{ "type": "text", "text": "Operation failed" }] }
```

The agent sees that *something* failed but not *what kind*. It can only
retry blindly (burning calls on validation/business errors that will fail
identically every time) or give up entirely (abandoning a transient blip
that one retry would have cleared). Structured metadata is what turns
"it failed" into an actionable signal.
