# Hooks — Normalize + Outgoing-Call Compliance

*(Task 1.5)* Two complementary hook patterns on the same session:

- **PostToolUse normalize** — every tool result is rewritten into a canonical
  timestamp / status / currency shape before the model sees it. The model
  never has to guess whether *this* tool returned epoch seconds or ISO 8601.
- **PreToolUse compliance** — every outgoing `process_refund` is checked
  against a $500 auto-approve threshold. Over threshold is **denied** by the
  hook with a structured reason, so the agent escalates to manager review
  instead of issuing the refund.

The point of using hooks rather than prompt instructions is **determinism**:
"please convert timestamps" or "don't refund over $500" works most of the
time. Hooks make compliance impossible to fail.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Hook](../CONCEPTS.md#hook)** — a user-defined handler that runs
  automatically at a fixed lifecycle point. The defining property: hooks are
  **deterministic** — they fire regardless of what the model decides. Use
  one whenever you need a *guarantee*, not a probability.
- **PostToolUse normalization** (see [Hook](../CONCEPTS.md#hook)) —
  intercept a tool *result* and transform it (epoch → ISO 8601, `200` →
  `"ok"`, cents → dollars) *before the model sees it*. The model never has
  to guess which format this backend used.
- **Tool-call interception (PreToolUse)** (see
  [Hook](../CONCEPTS.md#hook)) — block or redirect an outgoing tool *call*
  that violates policy (refund > $500 → manager review), before it executes.
- **[`tool_result`](../CONCEPTS.md#tool_use-and-tool_result-blocks)** — the
  thing the PostToolUse hook rewrites; and a PreToolUse deny's reason rides
  back to the model the same way an `is_error` result does, so the agent
  can escalate instead of retrying.

## Exam connection

- **Task 1.5** — *use Agent SDK hooks for interception and normalization.*
- **Anti-pattern this demo argues against** (exam-wide anti-pattern #1):
  a prompt instruction where a guarantee is needed — "please convert
  timestamps" / "don't refund over $500" is probabilistic; a hook cannot be
  talked out of the policy.

## Files

| File | What it shows |
|---|---|
| [normalize_hook.py](normalize_hook.py) | **Pure transform.** Normalizes timestamp (epoch/ISO/numeric-string → ISO 8601), status (200/`"OK"`/`"delivered"` → `"ok"`), and currency (`amount_cents` → `amount_usd`). Includes a JSON-payload wrapper used by the live hook. Runs with `python normalize_hook.py`. |
| [compliance_hook.py](compliance_hook.py) | **Pure threshold gate.** `classify_refund(name, args)` returns `GateDecision(allow, reason, redirect_to)`. Drives fixtures for ≤ $500 / = $500 / > $500 / malformed / negative / non-gated. |
| [live_hooks.py](live_hooks.py) | **Live SDK.** Wires both pure functions into `ClaudeAgentOptions.hooks` via `HookMatcher`. |

## Run

```bash
# Offline — normalize fixtures.
uv run python exam_demos_v2/task_1_5_hooks_normalize_intercept/normalize_hook.py

# Offline — compliance decisions.
uv run python exam_demos_v2/task_1_5_hooks_normalize_intercept/compliance_hook.py

# Live — both hooks active end-to-end.
uv run python exam_demos_v2/task_1_5_hooks_normalize_intercept/live_hooks.py
```

## Normalize hook — field map

| Source shape | Normalized shape | Field aliases |
|---|---|---|
| Unix epoch (`1717286400`) | ISO 8601 (`"2024-06-02T00:00:00Z"`) | `timestamp`, `ts`, `created_at`, `updated_at`, `delivered_at`, `ordered_at` |
| ISO 8601 string | unchanged | (same) |
| Numeric string (`"1717286400"`) | ISO 8601 | (same) |
| HTTP code (`200`, `404`) | `"ok"`, `"not_found"` | `status`, `state`, `result` |
| Mixed-case status (`"OK"`, `"Success"`, `"delivered"`) | `"ok"` | (same) |
| `amount_cents` | also exposes `amount_usd` | n/a |

Raw values are preserved under `_raw_<field>` so the model can still see the
original if it ever needs to.

## Compliance hook — decision table

| Input | Outcome |
|---|---|
| `process_refund(amount=89.50)` | ALLOW |
| `process_refund(amount=500.00)` | ALLOW (boundary inclusive) |
| `process_refund(amount=500.01)` | DENY → `manager_review` |
| `process_refund(amount=1850.00)` | DENY → `manager_review` |
| `process_refund()` (no amount) | DENY → `validation_error` |
| `process_refund(amount=-22.0)` | DENY → `validation_error` |
| `lookup_order(...)` | ALLOW (non-gated tool) |

## Anti-pattern contrast

**Prompt-only normalization** ("if a timestamp is an integer, treat it as epoch
and convert it"): the model usually does it, but failures are silent. Two
calls into the same session, one tool returns `1717286400` and another
returns `"2024-06-02"`, and the model produces inconsistent numbers downstream
without ever flagging that the formats diverged.

**Prompt-only $500 threshold**: a single counter-example in the conversation
("the customer is upset so please just refund the $850") and the model
complies because it cannot disobey the policy more strongly than it can
soothe the user. The PreToolUse hook can't be talked out of it.
