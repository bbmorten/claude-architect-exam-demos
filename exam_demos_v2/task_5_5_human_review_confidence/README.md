# Human Review Routing for Structured Extraction — Confidence Calibration

*(Task 5.5)* A structured-extraction system reports a happy 97% accuracy in
aggregate. That number is misleading if a small segment — say, EU invoice
totals where the comma decimal is mis-handled — performs at 30% while the
*model's self-reported confidence on those wrong extractions is high*.

A working human-review router needs three things:

  1. **Segmented accuracy measurement** — per (doc_type, field), never just
     aggregate. The aggregate can pass a target while a critical segment fails.
  2. **Stratified sampling** for ongoing measurement — every (doc_type, field)
     bucket gets a sampling floor, otherwise small segments stay invisible.
  3. **Routing on multiple signals** — confidence alone is insufficient.
     High-risk segments and source-derived flags (`ambiguous`,
     `contradictory`, `low_quality_scan`) override confidence.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Escalation and handoff](../CONCEPTS.md#escalation-and-handoff)** —
  routing a case to a human when the system shouldn't decide alone. The exam's
  calibration point applies directly: a self-reported confidence score is an
  unreliable proxy — here the model reports ~0.93 confidence on extractions
  that are wrong 70% of the time. Confidence only means something after it has
  been checked against labeled ground truth, per segment.
- **[Structured output — syntax vs. semantics](../CONCEPTS.md#structured-output-tool-use--json-schema)**
  — a JSON schema guarantees the extraction *parses*; it cannot guarantee the
  value is *right*. `205.50` extracted for a ground truth of `205,50` is
  schema-valid and wrong — exactly the class of error only labeled validation
  data (and human review) can surface.
- **[The recurring anti-patterns](../CONCEPTS.md#the-five-recurring-anti-patterns-exam-wide)**
  — trusting a single global confidence threshold is anti-pattern #3: an
  elaborate proxy where measurement (per-segment accuracy on labeled data)
  fixes the root cause.

## Exam connection

- **Task 5.5** — *design human-review workflows with calibrated confidence
  routing.*
- **Anti-pattern argued against:** treating a healthy aggregate accuracy (or a
  high self-reported confidence) as permission to skip human review — the
  aggregate hides a 30% segment, and the model is confidently wrong on exactly
  that segment.

## Files

| File | What it shows |
|---|---|
| [confidence_eval.py](confidence_eval.py) | A labeled validation fixture (180 extractions, 6 segments) where the aggregate is 96.1% but `invoice_eu / total_amount` is at 30%. Shows that segment-level reporting exposes what the aggregate hides. **Pure — no SDK.** |
| [stratified_sampler.py](stratified_sampler.py) | Naive random sampling vs. stratified sampling. The naive sample gives the small problem segment 1 sample; stratified guarantees 20 per (doc_type, field). Deterministic with `seed=42`. **Pure — no SDK.** |
| [routing.py](routing.py) | `route_extraction(ctx)` decides auto vs. human based on segment denylist, confidence threshold, and source flags. 8 fixtures cover every combination. **Pure — no SDK.** |

## Run

```bash
uv run python exam_demos_v2/task_5_5_human_review_confidence/confidence_eval.py
uv run python exam_demos_v2/task_5_5_human_review_confidence/stratified_sampler.py
uv run python exam_demos_v2/task_5_5_human_review_confidence/routing.py
```

## Decision contract (routing)

| Signal | Action |
|---|---|
| `(doc_type, field)` ∈ `HIGH_RISK_SEGMENTS` | HUMAN (regardless of confidence) |
| `confidence < threshold` (default 0.92) | HUMAN |
| `source_flags ∋ {"ambiguous", "contradictory", "low_quality_scan"}` | HUMAN |
| none of the above | AUTO |

Multiple reasons can compound — the decision is HUMAN if any reason fires.

## Anti-pattern contrast

| Naive | Why it breaks | Replace with |
|---|---|---|
| Single global confidence threshold | model is confidently wrong on a poorly-calibrated segment | per-segment threshold + denylist for known-bad segments |
| Aggregate accuracy as the metric | a 30% segment hides under a healthy total | per (doc_type, field) breakdown, sorted ascending |
| Random sampling for ongoing measurement | small segments under-sampled → bugs invisible | stratified sampling with per-stratum floor |
| "We trust the model's confidence" | confidence is uncalibrated; high-confidence ≠ correct | combine confidence with independent source flags |
| "Once accuracy hits 97%, dial down human review" | aggregate has hidden a problem segment | dial it down per-segment, after segment-level numbers stabilize |
