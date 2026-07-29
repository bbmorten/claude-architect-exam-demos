# Agentic Loop Lifecycle — `stop_reason`-driven

*(Task 1.1)* The exit condition of an agentic loop is the API's
`response.stop_reason`, not regex on the assistant's prose and not the
iteration counter. The iteration cap exists ONLY as a safety valve.

**Scenario:** customer-support refund — the model must call `lookup_order`
first, then *decide* whether `process_refund` is appropriate based on
eligibility, return window, and delivery state. A fixed `lookup → refund`
pipeline would refund ineligible orders.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Turn](../CONCEPTS.md#turn)** — one complete response from Claude: it
  begins when a message is sent and ends when the model finishes responding,
  with any number of tool calls in between. Each pass of the loop in
  `loop.py` is one round trip; turns continue until Claude produces output
  with no tool calls.
- **[Message (user / assistant)](../CONCEPTS.md#message-user--assistant)** —
  the conversation is a list of role-tagged messages, and the API is
  *stateless*: the loop resends the full history on every request.
- **[Agentic loop](../CONCEPTS.md#agentic-loop)** — the cycle the agent works
  through: gather context → take action → verify results → repeat until done.
  This whole demo is that loop, made explicit in ~40 lines of control flow.
- **[`stop_reason`](../CONCEPTS.md#stop_reason)** — the field the API returns
  to say *why* the model stopped. `tool_use` means "run my tools and
  continue"; `end_turn` means "I'm done". The loop's exit condition is this
  field — nothing else.
- **[`tool_use` / `tool_result` blocks](../CONCEPTS.md#tool_use-and-tool_result-blocks)**
  — the model asks to act via `tool_use` blocks; results ride back as
  `tool_result` blocks (matched by `tool_use_id`) in a single `user` message.
  Failures use the same channel with **`is_error: true`** so the model can
  recover — they are never dropped.

## How the loop works

```text
send full message history
  → inspect response.stop_reason
       ├─ "tool_use"  → execute the tools, append tool_results, loop again
       ├─ "end_turn"  → done — return the assistant's text
       ├─ "max_tokens" / "refusal" / "pause_turn" → explicit handling
       └─ anything else → surface, never silently loop
```

The model decides *what* to do next (lookup, refund, apologize, ask for
clarification) based on each tool result; the code decides nothing except
*whether to keep looping* — and it takes that answer from `stop_reason`.

## Exam connection

- **Task 1.1** — *design and implement agentic loops for autonomous task
  execution.* The `stop_reason` decision table below **is** this task.
- **Anti-pattern this demo argues against** (exam-wide anti-pattern #2):
  ending the loop by string-sniffing the assistant's prose for "done" or by
  a fixed iteration cap — the API already tells you when to stop via
  `stop_reason`; the cap is only a safety valve.

## Files

| File | What it shows |
|---|---|
| [tools.py](tools.py) | Mock `lookup_order` / `process_refund` with deterministic state (refund-once, return windows, delivery status). **Pure — runs directly as `python tools.py`.** |
| [loop.py](loop.py) | The recommended loop: `stop_reason` drives control flow; tool errors flow back as `tool_result` with `is_error=True` so the model can recover. Lazy `anthropic` import. |
| [anti_patterns.py](anti_patterns.py) | Two broken exit strategies driven by canned assistant responses (no API key): string-sniffing for "done", and a hard iteration cap. |

## Run

```bash
# Offline — exercise every tool branch deterministically.
uv run python exam_demos_v2/task_1_1_agentic_loop_lifecycle/tools.py

# Offline — see the two anti-patterns misbehave on canned scripts.
uv run python exam_demos_v2/task_1_1_agentic_loop_lifecycle/anti_patterns.py

# Live — full refund flow (needs ANTHROPIC_API_KEY in .env).
uv run python exam_demos_v2/task_1_1_agentic_loop_lifecycle/loop.py
```

## Tool inputs that drive each branch

| Input | What it shows |
|---|---|
| `lookup_order(ORD-1001)` | Happy-path delivered order, refundable. |
| `lookup_order(ORD-1002)` | Past 30-day return window — refund must be refused. |
| `lookup_order(ORD-1003)` | Not yet delivered — refund must be refused. |
| `lookup_order(ORD-9999)` | Unknown id — structured `order_not_found` error. |
| `process_refund(ORD-1001, 89.50)` | Success. |
| `process_refund(ORD-1001, 89.50)` again | `already_refunded` — single-session idempotency. |
| `process_refund(ORD-1001, 9999)` | `amount_exceeds_total`. |

## Stop-reason contract (the loop's decision table)

| `stop_reason` | What the loop does |
|---|---|
| `tool_use` | Execute every `tool_use` block, append a `user` turn with the `tool_result`s, **continue**. |
| `end_turn` | Return the assistant's text — task complete. |
| `pause_turn` | Server-side tool paused; re-send unchanged. |
| `max_tokens` | Genuine per-response cap; surface, don't loop blindly. |
| `refusal` | Surface refusal details. |
| anything else | Surface — never silently loop. |

## Anti-pattern contrast

[anti_patterns.py](anti_patterns.py) runs both broken strategies against canned
assistant responses:

- **String-sniffing for "done"** — the model says *"I'm done verifying the
  policy, so now I'll fetch the order"* in the middle of a tool-using turn.
  A regex-based exit fires on that text and the loop returns BEFORE
  `process_refund` is ever called. The customer is told the refund happened,
  but it never did.
- **Hard iteration cap as PRIMARY exit (cap=3)** — when the first lookup
  returns `order_not_found`, the agent needs ≥4 turns (retry lookup → refund
  → end_turn). A 3-iteration cap exits before `process_refund` runs.

In both cases the `stop_reason`-driven loop in `loop.py` completes correctly.
Iteration caps are a *safety valve* (catastrophic infinite loop), not a
control-flow primitive.
