# Batch API vs. Real-Time — Decision Matrix

*(Task 4.5)* The Anthropic Message Batches API costs **50% less** than
real-time messages, in exchange for a processing window that completes
**within 24 hours** with no SLA on individual messages. The economic
question is: for THIS workload, can you tolerate the latency?

## Use batch when…

| Property | Why batch fits |
|---|---|
| Latency tolerance is hours/overnight | The 24-hour window is acceptable. |
| Workload is large (thousands+) | 50% savings compound. |
| Each request is **independent and single-turn** | No back-and-forth needed — see "multi-turn" below. |
| You can correlate by `custom_id` | Out-of-order results are fine if you can join on the id. |
| Examples | Overnight document extraction, historical-data reprocessing, dataset re-labeling, bulk enrichment, evaluation runs. |

## DO NOT use batch when…

| Property | Why batch fails |
|---|---|
| Latency requirement < 1 hour | The 24-hour window may consume all of it. |
| **Multi-turn tool calling required** | Batch handles each request as a single fire-and-forget message. Tool use across turns requires the real-time API. |
| User is waiting | Interactive UX, support chat, code-gen-in-IDE — use real-time. |
| Pre-merge CI checks | A PR cannot block for hours. |
| Streaming responses needed | Batch results are returned as a single completed JSON. |

## Worked SLA calculation — see `sla_calculator.py`

End-to-end SLA for a batch workload is the SUM of:

  1. Submission window (when do you start? e.g. EOD = 5 hours after the
     latest doc arrives).
  2. Batch processing window (up to 24h; in practice often 1-6h).
  3. Failure-handling round trip (1-(success_rate)) * (resubmit + reprocess).
  4. Downstream consumer pickup time.

For a 24-hour processing window + a 95% first-pass success rate, a
resubmitted batch can add another 24h to the failed slice. The
`sla_calculator.py` worked example puts numbers on this so a planner can
verify the workload's tolerance up front, rather than discovering it at
3am the night of the deadline.

## Failure handling — `handle_failures.py`

A batch result file is a stream of per-`custom_id` outcomes. Failures fall
into a few buckets:

| Failure mode | What to do |
|---|---|
| `errored` — transient (timeout, rate limit) | Resubmit unchanged. |
| `errored` — oversized input (input_tokens cap) | Chunk the doc; resubmit each chunk with a derived `custom_id`. |
| `errored` — schema/validation rejection | Don't resubmit blindly; the prompt or schema needs adjusting. |
| `expired` (24h window ran out before processing) | Resubmit. Investigate quota / off-hours timing. |
| `canceled` | Operator action; don't resubmit. |

The pattern: parse the result by `custom_id`, partition by failure mode,
resubmit ONLY what is recoverable, and chunk what was rejected for size.

## The 50% headline number — sanity checks

- 50% applies to TOKENS, both input and output.
- A workload of 100k documents at 4k input + 1k output tokens, retail
  cost $X, costs ~$X/2 via batch.
- Cost savings only materialize if your failure-handling pipeline doesn't
  shadow them with re-runs. A 30% failure rate that triggers a resubmit
  eats most of the savings — invest in the prompt/schema first.

## See also

- [CONCEPTS.md — Message Batches API](../CONCEPTS.md#message-batches-api) —
  the primer entry: 50% cost, ≤24h window, `custom_id` correlation, no
  multi-turn tool calling (exam Q11).
- Task 4.3 (schema design) — batch needs the schema right the first time
  because per-request iteration is expensive.
- Task 4.4 (validation retry) — incompatible with single-turn batch; do
  the validation on the result-handling side instead, and resubmit failures.
