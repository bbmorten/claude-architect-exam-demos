"""Compute the end-to-end guaranteed SLA for a batched extraction workload.

Task 4.5: when product asks "can we offer same-business-day extraction with
the batch API?", the answer depends on (a) when documents arrive, (b) the
batch processing window, (c) the first-pass success rate, and (d) the
resubmission round trip. This calculator puts numbers on each stage so
planners commit to an SLA they can hit.

NO API key needed.

Run:
    uv run python exam_demos_v2/task_4_5_batch_api_strategy/sla_calculator.py
"""

from __future__ import annotations

from dataclasses import dataclass


# ── CONCEPT: the batch trade-off — 50% cost, ≤24h window, no SLA ───────────
# The Message Batches API costs half of real-time in exchange for a
# processing window of UP TO 24 hours with no per-message latency guarantee
# (most batches finish within an hour, but you cannot plan on that). Any SLA
# commitment must therefore be derived from the WINDOW, not the median.
# See CONCEPTS.md#message-batches-api
@dataclass(frozen=True)
class BatchSLAInputs:
    submission_cutoff_hours_after_arrival: float
    batch_processing_window_hours: float           # API contract: <= 24h
    first_pass_success_rate: float                 # 0..1
    resubmission_window_hours: float               # typically same as initial
    consumer_pickup_hours: float                   # downstream processing


@dataclass(frozen=True)
class BatchSLA:
    happy_path_hours: float          # all docs succeed on first pass
    worst_case_hours: float          # one resubmit cycle factored in
    coverage_at_happy_path: float    # fraction of docs covered by happy path
    notes: list[str]


def compute_sla(i: BatchSLAInputs) -> BatchSLA:
    """End-to-end SLA: arrival -> batch ready to use downstream."""
    happy = (
        i.submission_cutoff_hours_after_arrival
        + i.batch_processing_window_hours
        + i.consumer_pickup_hours
    )
    worst = (
        i.submission_cutoff_hours_after_arrival
        + i.batch_processing_window_hours
        + i.resubmission_window_hours        # the failed slice's second pass
        + i.consumer_pickup_hours
    )
    notes = [
        f"first-pass coverage: {i.first_pass_success_rate:.0%} of docs",
        f"resubmitted slice  : {1 - i.first_pass_success_rate:.0%} of docs",
        "Worst case applies ONLY to the resubmitted slice — others ship on happy-path.",
        "Batch processing window is an UPPER BOUND. Median is often much shorter.",
        "No SLA on individual messages within a batch — plan for the window, not the average.",
    ]
    return BatchSLA(
        happy_path_hours=happy,
        worst_case_hours=worst,
        coverage_at_happy_path=i.first_pass_success_rate,
        notes=notes,
    )


def _fmt_hours(h: float) -> str:
    if h < 24:
        return f"{h:.1f}h"
    days = h / 24
    return f"{h:.1f}h ({days:.2f} business days)"


def _worked_example(label: str, inputs: BatchSLAInputs) -> None:
    print(f"\n● {label}")
    print(f"  submission cutoff after arrival : {inputs.submission_cutoff_hours_after_arrival}h")
    print(f"  batch processing window         : {inputs.batch_processing_window_hours}h")
    print(f"  first-pass success rate         : {inputs.first_pass_success_rate:.0%}")
    print(f"  resubmission window             : {inputs.resubmission_window_hours}h")
    print(f"  consumer pickup                 : {inputs.consumer_pickup_hours}h")

    sla = compute_sla(inputs)
    print(f"\n  happy-path SLA    : {_fmt_hours(sla.happy_path_hours)}  "
          f"(covers {sla.coverage_at_happy_path:.0%} of docs)")
    print(f"  worst-case SLA    : {_fmt_hours(sla.worst_case_hours)}  "
          f"(for the {1 - sla.coverage_at_happy_path:.0%} that resubmit)")
    for n in sla.notes:
        print(f"    - {n}")


def main() -> None:
    print("=" * 74)
    print(" Batch API SLA calculator — OFFLINE worked examples")
    print("=" * 74)

    _worked_example(
        "Overnight extraction (typical batch use case)",
        BatchSLAInputs(
            submission_cutoff_hours_after_arrival=2.0,    # bundle late-arriving docs
            batch_processing_window_hours=12.0,           # observed median
            first_pass_success_rate=0.95,
            resubmission_window_hours=12.0,
            consumer_pickup_hours=0.5,
        ),
    )

    _worked_example(
        "Worst-case window (use the 24h API contract)",
        BatchSLAInputs(
            submission_cutoff_hours_after_arrival=5.0,
            batch_processing_window_hours=24.0,           # full window
            first_pass_success_rate=0.90,
            resubmission_window_hours=24.0,
            consumer_pickup_hours=1.0,
        ),
    )

    # ── CONCEPT: match the API to the latency need (exam Q11) ─────────────
    # A same-business-day promise — like a blocking pre-merge check — cannot
    # sit on an API whose only guarantee is a 24h window. Batch is for
    # overnight / latency-tolerant bulk work; real-time is for anything a
    # human is waiting on. See CONCEPTS.md#message-batches-api
    _worked_example(
        "Same-business-day attempt (FAILS — batch is the wrong tool)",
        BatchSLAInputs(
            submission_cutoff_hours_after_arrival=0.5,
            batch_processing_window_hours=12.0,
            first_pass_success_rate=0.95,
            resubmission_window_hours=12.0,
            consumer_pickup_hours=0.5,
        ),
    )

    print("\n" + "-" * 74)
    print(" Decision rule")
    print("-" * 74)
    print("  If product SLA > worst-case_hours: batch is safe. Commit to it.")
    print("  If product SLA < worst-case_hours but > happy_path_hours: risky;")
    print("    add a real-time fallback for the resubmitted slice, OR raise the")
    print("    first-pass success rate (fix prompt/schema) so the resubmitted")
    print("    slice is small enough to absorb.")
    print("  If product SLA < happy_path_hours: use the real-time API.")


if __name__ == "__main__":
    main()
