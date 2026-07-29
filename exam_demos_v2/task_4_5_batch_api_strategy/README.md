# Message Batches API — Strategy & Failure Handling

*(Task 4.5)* A self-contained demo for the Structured Extraction scenario:
overnight bulk processing. The Anthropic Message Batches API saves **50%**
vs. real-time in exchange for a 24-hour processing window with no per-message
SLA. The job is to know **when** the trade-off is right, **how** to
correlate results back to inputs via `custom_id`, and **how to triage
failures** without burning the savings on blind resubmits.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Message Batches API](../CONCEPTS.md#message-batches-api)** — processes
  many requests asynchronously at **50% of standard cost**, with up to a
  **24-hour** processing window and **no latency SLA** on individual
  messages (most batches finish within an hour, but you cannot plan on
  that).
- **[`custom_id` correlation](../CONCEPTS.md#message-batches-api)** — every
  request carries a `custom_id`; results come back in **any order**, so you
  key results by `custom_id`, never by position. It is also how a
  resubmission plan names exactly the failed slice.
- **[No multi-turn tool calling](../CONCEPTS.md#message-batches-api)** —
  each batch request is a single fire-and-forget Messages call. There is no
  way to send a [`tool_result`](../CONCEPTS.md#tool_use-and-tool_result-blocks)
  back mid-request and continue, so agentic workflows need the real-time
  API.
- **[Failure classification before resubmission](../CONCEPTS.md#structured-tool-errors-and-iserror)**
  — the same retryable/non-retryable instinct as structured tool errors:
  transient failures resubmit unchanged, oversized inputs get chunked, and
  validation failures must **not** be blind-resubmitted — they fail
  identically until the prompt or schema is fixed.
- **[Match the API to the latency need](../CONCEPTS.md#the-five-recurring-anti-patterns-exam-wide)**
  — recurring anti-pattern 5: batch for overnight/latency-tolerant bulk
  work; real-time for anything a human or a merge is waiting on.

## Exam connection

- **Task 4.5** — *Choose efficient batch processing strategies.*
- **Maps to exam Q11:** match the API to the workload's latency needs —
  Message Batches for the overnight report generation, the synchronous API
  for a blocking pre-merge check a developer waits on.
- **Anti-patterns argued against:** using batch for blocking/interactive
  work, resubmitting *all* failures blindly (validation failures repeat
  identically; successes are already paid for), and committing to the
  happy-path SLA instead of the worst-case one.

## Files

| File | What it shows |
|---|---|
| [batch_decision_matrix.md](batch_decision_matrix.md) | When to use batch vs. real-time. The latency-tolerance test, the "no multi-turn tool calling" constraint, the 50%-of-tokens math, the failure-mode taxonomy. Covers exam Q11. |
| [submit_batch.py](submit_batch.py) | Live submission: builds N requests with stable `custom_id`s and calls `client.messages.batches.create(...)`. Lazy SDK import. Needs `ANTHROPIC_API_KEY`. |
| [handle_failures.py](handle_failures.py) | **Offline-capable** result triage: parses a batch result JSON, classifies each failure (transient / oversized / validation / expired / canceled), and prints a resubmission plan. Oversized docs are chunked. |
| [fixture_batch_result.json](fixture_batch_result.json) | A sample result file with 8 outcomes — 3 successes, 5 failures covering every failure mode. |
| [sla_calculator.py](sla_calculator.py) | **Offline.** Given submission cutoff + processing window + first-pass success rate + resubmission window + consumer pickup, computes happy-path and worst-case end-to-end SLA. Three worked examples (overnight, worst-case, same-day-fails). |

## Run

```bash
# Offline — triage a sample batch result file (no API key needed).
uv run python exam_demos_v2/task_4_5_batch_api_strategy/handle_failures.py \
    exam_demos_v2/task_4_5_batch_api_strategy/fixture_batch_result.json

# Offline — SLA calculator with worked examples.
uv run python exam_demos_v2/task_4_5_batch_api_strategy/sla_calculator.py

# Live — submit a small batch.
uv run python exam_demos_v2/task_4_5_batch_api_strategy/submit_batch.py
```

## Failure modes → resubmission plan

| Failure mode | Detected via | Action |
|---|---|---|
| `transient` | "rate limit" / "timeout" / "overloaded" | **Resubmit unchanged.** |
| `oversized` | "max context" / "exceeds" / "too long" | **Chunk the doc, resubmit each chunk** with a derived `custom_id`. |
| `validation` | "schema" / "validation" / "invalid" / "required field" | **Do NOT blind-resubmit.** Fix the prompt or schema; the request as-formed will fail identically. |
| `expired` | result.type == `"expired"` | Resubmit unchanged. Investigate timing / quota. |
| `canceled` | result.type == `"canceled"` | Skip. Operator intent. |

## SLA worked example (overnight, 95% first-pass)

```
submission cutoff   :  2.0h
processing window   : 12.0h
first-pass success  :  95%
resubmission window : 12.0h
consumer pickup     :  0.5h
                      ------
happy-path SLA      : 14.5h   (covers 95% of docs)
worst-case SLA      : 26.5h   (the 5% resubmitted)
```

Commit to the worst-case SLA, not the happy-path. The headline 50% cost
saving evaporates if you're resubmitting half the batch.

## What the batch API does NOT do — the exam-Q11 pitfall

- **No multi-turn tool calling.** Each request is a single fire-and-forget
  message. A tool_use → tool_result round trip across turns requires the
  real-time API.
- **No streaming.** Results are returned as one completed JSON per request.
- **No SLA on individual messages.** The 24h window is the only guarantee.

If any of those are required, the workload belongs on real-time even if
the savings look appealing on paper.

## Anti-patterns this demo contrasts against

- **Blind-resubmit-all-failures.** Validation failures will fail identically
  the second time; oversized failures fail identically. You need the
  failure-mode classification first.
- **Headline-50% math on a 30% failure-rate pipeline.** Resubmits eat the
  savings. Fix the prompt/schema first (Task 4.3, 4.4).
- **Same-business-day SLA on the batch API.** Don't. Use real-time, or
  accept "next business day" as the SLA.
- **Forgetting `custom_id`.** Results come back out of order. Without a
  stable per-doc id you cannot rejoin to source documents.
