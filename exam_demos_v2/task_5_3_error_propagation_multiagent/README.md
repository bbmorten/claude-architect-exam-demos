# Error Propagation in Multi-Agent Research

*(Task 5.3)* Exam Q8 scenario: a research-subagent search tool times out
mid-task. Three propagation modes are wrong, one is right.

  - **Silent infinite retry** — coordinator never learns, latency explodes.
  - **Raw exception up** — coordinator can't distinguish transient from
    permanent, can't decide whether to proceed with partial results.
  - **Swallow → empty list** — coordinator can't tell "searched and found
    nothing" from "couldn't search at all". These demand opposite reactions
    (report-empty vs. retry/proceed-with-partial).
  - **Structured escalation** ✓ — subagent retries transient locally and
    only escalates with a typed payload (`failure_type`, `attempted_query`,
    `attempts`, `partial_results`, `alternatives`). Coordinator routes on
    that.

The synthesis pass then has to annotate per-subtopic whether the section is
well-supported, partial, or a known gap — turning unknown unknowns into known
unknowns.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Structured tool errors](../CONCEPTS.md#structured-tool-errors-and-iserror)**
  — a failing tool reports a typed category (transient / validation / business
  / permission) and whether retrying could possibly help. A bare boolean or a
  raw exception strips the coordinator of exactly the information it needs to
  route the failure.
- **[tool_use / tool_result](../CONCEPTS.md#tool_use-and-tool_result-blocks)**
  — failures ride back on the same channel as successes, and a valid *empty*
  result (a successful search with 0 matches) is a **success**, not an error.
  Conflating the two makes the agent retry or escalate when nothing was wrong.
- **[Subagent](../CONCEPTS.md#subagent)** — each research subagent runs in its
  own context window and returns a summary. Local transient-retry noise stays
  inside the subagent; only what it cannot fix crosses the boundary to the
  coordinator.
- **[Escalation and handoff](../CONCEPTS.md#escalation-and-handoff)** — what
  crosses that boundary is a tight structured payload (failure type, attempted
  query, attempt log, partial results, alternatives) — not a raw exception and
  not the subagent's transcript.
- **[Provenance](../CONCEPTS.md#provenance)** — the synthesis pass annotates
  per-subtopic coverage (well-supported / partial / gap) so the reader can
  tell which sections are well-sourced and which failed silently.

## Exam connection

- **Task 5.3** — *design error propagation across a multi-agent system so
  failures inform decisions instead of corrupting them.*
- **Maps to Exam Q8** — a research subagent's search tool times out; the
  correct propagation is bounded local retry, then a structured escalation
  the coordinator can route on (proceed-with-partial vs. fail-fast).
- **Anti-pattern argued against:** swallowing the failure into an empty list —
  the coordinator can no longer distinguish "searched and found nothing" from
  "couldn't search at all", and those demand opposite reactions.

## Files

| File | What it shows |
|---|---|
| [propagation.py](propagation.py) | The full propagation contract: `run_subagent()` does local transient-retry; on exhaustion or non-transient error it returns a structured `EscalationPayload`. `coordinator_decide()` maps the payload (and the success of sibling subagents) to one of four actions: PROCEED_WITH_FULL / PROCEED_WITH_PARTIAL / REPORT_EMPTY / FAIL_FAST. Runs 6 canned scenarios. **Pure — no SDK.** |
| [synthesis_coverage.py](synthesis_coverage.py) | The synthesis-pass annotator: takes the list of requested subtopics + the findings actually produced and renders a coverage report distinguishing well-supported / partial / gap-from-unavailable-source. Differentiates a true empty result (Antarctica) from a backend failure (Vanuatu). **Pure — no SDK.** |

## Run

```bash
uv run python exam_demos_v2/task_5_3_error_propagation_multiagent/propagation.py
uv run python exam_demos_v2/task_5_3_error_propagation_multiagent/synthesis_coverage.py
```

## Decision contract (the coordinator)

| Subagent outcome | Sibling success? | Coordinator action |
|---|---|---|
| `ToolResult(ok=True)` with data | — | PROCEED_WITH_FULL |
| `ToolResult(ok=True, failure_type=empty)` | — | REPORT_EMPTY (search succeeded, 0 matches; do not retry) |
| `EscalationPayload(failure_type=transient)` | ≥ 1 | PROCEED_WITH_PARTIAL (synthesize with explicit gap) |
| `EscalationPayload(failure_type=transient)` | 0 | FAIL_FAST (no usable data anywhere) |
| `EscalationPayload(failure_type=validation/business/permission)` | — | FAIL_FAST (retrying won't change anything) |

## The escalation payload contract

```python
EscalationPayload(
    failure_type:     "transient" | "validation" | "business" | "permission",
    attempted_query:  str,
    attempts:         list[{attempt, ok, type, note}],   # full local log
    partial_results:  list[Any],                          # anything that DID work
    alternatives_suggested: list[str],                    # what the parent could try
    description:      str,
)
```

`attempts` is what stops the coordinator from re-doing the retries already
done. `partial_results` is what stops it from discarding work that succeeded
before a partial failure.

## Anti-pattern contrast

| Propagation mode | What goes wrong | Replace with |
|---|---|---|
| `while True: retry()` | latency unbounded, parent unaware | bounded retries + escalation |
| `raise Exception("search failed")` | category is lost | typed payload with `failure_type` |
| `return []` on error | empty success indistinguishable from access failure | `failure_type="empty"` for true empty; `EscalationPayload` for failure |
| `return {"error": "..."}` (free-form string) | parent re-parses prose | structured `payload()` with fixed keys |
| Drop missing subtopics silently from the final report | reader can't tell what's covered | `annotate_coverage()` with per-subtopic status |
