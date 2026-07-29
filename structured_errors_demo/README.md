# Structured Error Responses for MCP Tools

*(Task 2.2)* A self-contained demo of how an MCP tool should report failure so
the **agent can make a recovery decision** — instead of returning a uniform
`"Operation failed"` that forces the agent to guess.

The core idea: an `isError: true` result should carry **structured metadata**
— an `errorCategory`, an `isRetryable` boolean, a human/customer-friendly
`description`, and (where relevant) `retryAfterMs` and `remediation`. With that,
the agent retries what's transient, fixes what's malformed, relays what a policy
rejected, and never wastes a retry on something a retry can't fix.

## Files

| File | What it shows |
|---|---|
| [errors.py](errors.py) | The structured-error model: the four `errorCategory` values, the `isRetryable` contract, `to_mcp()` (the `isError` + JSON shape), `Success`/`empty_result` (empty ≠ error), and `opaque_failure()` (the anti-pattern, for contrast). **Pure — no SDK.** |
| [mock_mcp.py](mock_mcp.py) | A mock order-fulfillment MCP server (`check_inventory`, `place_order`) that deterministically returns every category. Pure `do_*` logic + a lazily-built `create_sdk_mcp_server`. |
| [recovery.py](recovery.py) | The consumer side: `decide()` (pure policy) + `run_with_recovery()` (local retry loop), and an **offline driver that needs no API key**. |
| [coordinator.py](coordinator.py) | The live Claude Agent SDK demo: a coordinator delegates to a `fulfillment` subagent that recovers from transient errors **locally** and escalates only what it can't fix, with partial results. |

## Run

```bash
# Offline — the recovery policy classifying every scenario. NO API key needed.
uv run python structured_errors_demo/recovery.py

# Live — coordinator + fulfillment subagent (needs ANTHROPIC_API_KEY in .env
# and the @anthropic-ai/claude-code CLI, like every demo in this repo).
uv run python structured_errors_demo/coordinator.py
```

`recovery.py` imports only the pure logic, so it runs even where the Agent SDK
can't import. Start there to see the contract; run `coordinator.py` to see a
real agent apply it.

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

> **Access failure vs. empty result.** A timeout (`isError: true`, transient) and
> "0 rows" (`matchCount: 0`, success) look superficially similar — "I got
> nothing back" — but demand opposite reactions: *retry/escalate* vs.
> *report and continue*. Modelling the empty result as a `Success` makes the
> distinction structural, so the agent can't conflate them.

## The error shape on the wire

A failing tool returns the MCP `isError` flag **plus** a JSON body the model
parses (see `ToolError.to_mcp()`):

```jsonc
// isError: true, content[0].text =
{
  "ok": false,
  "errorCategory": "business",
  "isRetryable": false,
  "retriable": false,              // alias — some servers spell it this way
  "code": "order_limit_exceeded",
  "description": "This order of 2000 units exceeds the 1000-unit limit ...",
  "remediation": "Split it into orders of at most 1000 units, or ...",
  "attempted": { "sku": "WIDGET-100", "quantity": 2000, "...": "..." }
}
```

A transient error additionally carries `retryAfterMs`; when local retries are
exhausted, the propagated error carries `partialResults.attempts` — the log of
what was tried — so the coordinator knows the work was attempted, not skipped.

## Why uniform errors break the agent

`opaque_failure()` returns the thing to avoid:

```json
{ "isError": true, "content": [{ "type": "text", "text": "Operation failed" }] }
```

The agent sees *that something failed* but not *what kind*. It can only:
- **retry blindly** — burning calls (and latency, and money) on a validation or
  business error that will fail identically every time, or
- **give up** — abandoning a transient blip that one retry would have cleared.

Either way it can't tell the customer *why*, because there's no description to
relay. Structured metadata is what turns "it failed" into an actionable signal.

## Local recovery in the subagent (the multi-agent angle)

In `coordinator.py` the `fulfillment` subagent owns the recovery loop:

- **Transient** failures are retried **inside the subagent's own context**, so
  the coordinator never even sees them — the noisy retries don't pollute the
  parent's context window.
- Only failures the subagent **can't** resolve locally are escalated, and they
  go up with *what was attempted* and *any partial results*, not as a bare
  "it didn't work".
- The coordinator's final report sorts outcomes into **Completed**,
  **No matches**, **Cannot complete** (permanent, customer-friendly), and
  **Unresolved after retries** (transient, with the attempt log).

The mock server's deterministic "magic" inputs let you drive each path:

| Input | Path it triggers |
|---|---|
| `sku=FLAKY-07` | transient that **recovers** on the 3rd attempt (local retry) |
| `sku=DOWN-01` | transient that **never** recovers → escalates with attempt log |
| `region=XX` / `ZZ` | valid **empty result** (success, 0 units) |
| `sku=widget` (lowercase) | **validation** error |
| `customer_id=guest-…` | **permission** error |
| `region=KP/IR/SY` | **business** error (embargoed) |
| `quantity > 1000` | **business** error (over limit) |
