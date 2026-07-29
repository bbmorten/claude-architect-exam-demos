# Prerequisite Gate + Structured Handoff

*(Task 1.4 / exam Q1)* Programmatic enforcement that `process_refund` cannot
be called until a verified `get_customer` has returned. The gate is a
mechanical state machine, not a prompt instruction — the model cannot bypass
it by being confidently wrong about who the customer is. When the gate
blocks, the agent emits a structured `HandoffPayload` the human-review queue
can consume directly.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Hook / prerequisite gate](../CONCEPTS.md#hook)** — a handler that runs
  at a fixed lifecycle point *regardless of what the model decides*. Here it
  intercepts every outgoing `process_refund` call. **Deterministic beats
  probabilistic**: a prompt instruction ("always verify first") works most
  of the time; the gate cannot be skipped.
- **`can_use_tool`** (see [Hook](../CONCEPTS.md#hook)) — the Agent SDK's
  interception mechanism the live demo uses: a callback that sees each tool
  call before it runs and returns allow or deny. The deny message rides back
  to the model so it can recover gracefully.
- **[Escalation & handoff](../CONCEPTS.md#escalation-and-handoff)** — when
  blocked, the agent emits a *tight structured payload* (case id, blocking
  reason, attempts, paste-ready customer summary) — **not** the chat
  transcript, because the human needs the decision-relevant facts.
- **[`tool_use` interception](../CONCEPTS.md#tool_use-and-tool_result-blocks)**
  — the gate sits between the model's `tool_use` request and the tool's
  execution; observing `get_customer` results is what advances the
  verification state machine.

## Exam connection

- **Task 1.4** — *multi-step workflows with enforcement and handoff.*
- **Maps to exam Q1** — "verify the customer before issuing a refund": when
  compliance must be *guaranteed*, use a deterministic hook / prerequisite
  gate, not a prompt instruction.
- **Anti-pattern this demo argues against:** prompt-only enforcement — the
  model usually complies, but occasionally takes the customer's identity
  claim at face value, and there is no way to audit which calls slipped
  through.

## Files

| File | What it shows |
|---|---|
| [handoff_payload.py](handoff_payload.py) | **Pure data model.** The `HandoffPayload` dataclass: case id, blocking reason, severity, customer-paste-ready summary, attempt log, partial results. |
| [prereq_gate.py](prereq_gate.py) | **Offline.** The state machine (`UNKNOWN → UNVERIFIED → VERIFIED`) + `verify_can_refund(state, order_id)` decision function + a four-scenario driver. No SDK. |
| [live_gate.py](live_gate.py) | **Live SDK.** Same rule, applied at runtime via the `can_use_tool` interception hook with streaming input + `ClaudeSDKClient` + `permission_mode="default"`. |

## Run

```bash
# Offline — drive the gate through four canned scenarios.
uv run python exam_demos_v2/task_1_4_prereq_gate_handoff/prereq_gate.py

# Live — same gate via the SDK's can_use_tool hook.
uv run python exam_demos_v2/task_1_4_prereq_gate_handoff/live_gate.py
```

## The four SDK constraints `can_use_tool` requires

All four must hold or the hook is silently skipped (see [live_gate.py](live_gate.py)):

1. **Streaming input** — the prompt is an `AsyncIterable` / async generator,
   not a `str`. A `query(prompt="...")` string call bypasses the hook.
2. **`ClaudeSDKClient`** as the driver (paired with the streaming prompt).
3. **`permission_mode="default"`**. Under `"bypassPermissions"` every tool
   call is auto-allowed and the hook never fires.
4. **Intercepted tool NOT in `allowed_tools`**. Tools listed in
   `allowed_tools` are pre-approved and skip the hook. In `live_gate.py`,
   `process_refund` is deliberately omitted from `allowed_tools` so the gate
   sees the call; `get_customer` is in `allowed_tools` because it's safe.

## The state machine

| State | How you get there | Refund decision |
|---|---|---|
| `UNKNOWN` | No `get_customer` yet | BLOCK — no_customer_lookup |
| `UNVERIFIED` | get_customer returned record with verified=False | BLOCK — prereq_unverified_customer |
| `VERIFIED` | get_customer returned record with verified=True | ALLOW (if order is on this account) |
| `VERIFIED` but order not on account | mismatched order id | BLOCK — order_not_on_account |

## The handoff payload contract

```jsonc
{
  "kind": "human_handoff",
  "case_id": "case-...",
  "blocking_reason": "prereq_unverified_customer",
  "severity": "high",
  "customer_message": "...",            // verbatim
  "customer_facing_summary": "...",     // paste-ready reply for the human
  "attempts": [ ... ],                   // every tool call tried, in order
  "partial_results": { ... }
}
```

The `customer_facing_summary` is written so a support rep can send it to the
customer with zero editing — that's the whole point of structuring the
handoff. A bare "escalating" message in chat would force the rep to
reconstruct what was tried and rephrase the explanation themselves.

## Anti-pattern contrast

**Prompt-only enforcement** ("only call `process_refund` after `get_customer`"):
the model usually complies, but occasionally takes the customer's claim about
their own identity at face value and refunds an unverified account. The
verification check is statistical, not programmatic — there is no way to
audit which calls passed and which slipped through.

**The gate**: the rule lives in `verify_can_refund` — a pure function with
tests. Every `process_refund` call goes through it. Failures emit a
structured payload, not a chat message.
