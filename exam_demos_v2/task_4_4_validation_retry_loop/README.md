# Validation + Retry-With-Feedback Loop

*(Task 4.4)* A self-contained demo for the Structured Extraction scenario:
the schema from Task 4.3 prevents syntactic errors, but **semantic** errors
(line items don't sum to total, dates in the wrong format, currency
inconsistent) still slip through. The fix is a bounded retry loop where
each retry feeds the model the SPECIFIC errors and remediation hints —
not a blind re-call.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Syntax vs. semantic errors](../CONCEPTS.md#structured-output-tool-use--json-schema)**
  — the schema (Task 4.3) guarantees the output *parses*: types, required
  fields, enums. Semantic validation checks what the schema can't express:
  cross-field arithmetic (line items sum to total), format meaning (ISO
  dates), real-world constraints (ISO 4217 currency codes).
- **[Structured errors with remediation](../CONCEPTS.md#structured-tool-errors-and-iserror)**
  — each `ValidationError` carries field + reason + remediation +
  `resolvable_by_retry`, the same design as a well-built MCP tool error
  (`errorCategory`, `isRetryable`, `remediation`). A bare "validation
  failed" strips the model of the information it needs to correct itself.
- **Retry with error feedback** — the retry prompt contains the document,
  the model's own failed extraction, and the per-field errors. A blind retry
  re-rolls the dice; a feedback retry changes the input so the model can see
  *what* to fix.
- **When retry is wasted** — retry-with-feedback fixes "the model made a
  mistake"; it can never fix "the information is not in the source". The
  detected pattern: the **same error signature repeating** after a feedback
  round means the bottleneck is the source — classify as unresolvable and
  stop (the retryable/non-retryable split from
  [structured errors](../CONCEPTS.md#structured-tool-errors-and-iserror)).
- **[Bounded loop with a principled exit](../CONCEPTS.md#agentic-loop)** —
  like the agentic loop, `max_attempts` is a *safety valve*; the real exits
  are "validators pass" and "unresolvable detected", never the counter.
- **[Forced `tool_choice`](../CONCEPTS.md#tool_choice)** — the live path
  forces `{"type": "tool", "name": "extract_invoice"}` so every attempt
  returns schema-valid JSON, leaving the loop only semantic errors to fight.

## Exam connection

- **Task 4.4** — *Build validation, retry, and feedback loops around
  structured extraction.*
- This is the second half of the exam's "syntax vs. semantics" split:
  Task 4.3's schema handles syntax; these validators + the feedback loop
  handle semantics.
- **Anti-patterns argued against:** blind retry (same prompt, hoping for a
  different roll), unbounded retry (an unresolvable error becomes unbounded
  cost), and generic feedback ("validation failed, try again") — recurring
  anti-pattern 4 in
  [the primer](../CONCEPTS.md#the-five-recurring-anti-patterns-exam-wide):
  generic errors hide the context recovery needs.

## Files

| File | What it shows |
|---|---|
| [validators.py](validators.py) | Pure semantic validators: `line_items_sum_to_total`, `dates_parse`, `currency_consistent`, `required_field_present`. Each returns `ValidationError` with field + reason + remediation. **No SDK.** |
| [retry_loop.py](retry_loop.py) | The loop. `extract_with_retry(document, extractor, ...)` is parametric in `extractor` so the same loop runs offline (canned responses) or live (Anthropic SDK + tool_use). Includes `build_feedback_prompt` and the "stop on repeated identical errors" unresolvable detection. Live `main()` uses Task 4.3's `INVOICE_TOOL_SCHEMA`. |
| [offline_demo.py](offline_demo.py) | Offline driver. Three scenarios: converges_on_attempt_2 (sum mismatch fixed by feedback), malformed_date_recovers (date format fixed), unresolvable_missing_info (same error twice → stop). **No API key needed.** |

## Run

```bash
# Offline — three scenarios, no API key.
uv run python exam_demos_v2/task_4_4_validation_retry_loop/offline_demo.py

# Live — extract one sample invoice using Task 4.3's schema and validate.
uv run python exam_demos_v2/task_4_4_validation_retry_loop/retry_loop.py
```

## The decision contract

| Validation outcome | Action |
|---|---|
| All validators pass | Return SUCCESS. |
| Errors found, ≤ max_attempts | Build a feedback prompt (document + previous extraction + per-error reason + remediation), call the extractor again. |
| Same error signature repeats | Classify as UNRESOLVABLE — info is absent from source. Stop. Don't waste more calls. |
| Exhausted max_attempts | Return failure with the last error set so the caller can decide what to do. |

## Why "the SAME error twice" is the unresolvable signal

If feedback (which contains the failed extraction + the specific error +
the remediation hint) does not change the model's answer, the bottleneck
is not understanding — it's that the information is not in the source.
More retries can't help. The loop classifies that as UNRESOLVABLE and
stops, instead of burning the full retry budget.

## What the feedback prompt looks like

```text
Your previous extraction (attempt 1) failed validation. Re-extract from
the document, addressing each error below.

Document:
  <original text>

Previous extraction:
  { ...the model's previous JSON... }

Validation errors:
  - field=line_items / total_amount
    reason: line_items sum to 1050.00, but total (1220.40) - tax (90.40)
            = 1130.00. Off by 80.00.
    fix: Re-extract the line items — one is likely missing, duplicated,
         or has the wrong line_total. Then re-confirm tax and total.

Return a corrected extraction matching the schema.
```

The previous extraction is **in the prompt** — the model sees what it
produced before, not just that something failed.

## Anti-patterns this demo contrasts against

- **Blind retry.** Same prompt, hoping the model rolls differently. Wastes
  tokens; usually fails identically.
- **Unbounded retry.** No max_attempts means an unresolvable error becomes
  an unbounded cost.
- **Generic feedback** ("validation failed, try again"). The model can't
  correct what it doesn't know failed. Per-field reason + remediation is
  the part that does work.
- **Treating "info absent" the same as "model made a mistake".** The
  retry-with-feedback strategy can fix the latter but never the former.
  Detect repeated identical errors and stop.
