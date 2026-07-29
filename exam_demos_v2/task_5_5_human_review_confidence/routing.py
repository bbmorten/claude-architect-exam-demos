"""Auto vs. human routing — confidence is necessary but not sufficient.

Task 5.5: routing each extraction to auto-accept vs. human review can't be
done on confidence alone. The model's self-reported confidence is uncalibrated:
on the "EU total_amount" segment the confidence is high but accuracy is poor.
Additional source-derived flags — `ambiguous`, `contradictory`, low-quality
scan — must also force human review.

Pure rule-based. Offline:

    uv run python exam_demos_v2/task_5_5_human_review_confidence/routing.py
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Route = Literal["auto", "human"]


@dataclass(frozen=True)
class ExtractionContext:
    doc_type: str
    field: str
    confidence: float
    source_flags: list[str] = field(default_factory=list)  # "ambiguous", "contradictory", "low_quality_scan"


# ── CONCEPT: routing to humans on multiple signals ────────────────────────
# Confidence alone cannot route: on the segment below the model reports ~0.97
# while being wrong 70% of the time (confidence_eval.py). A deny-list built
# from MEASURED per-segment accuracy, plus source flags independent of the
# model's self-report, override it. See CONCEPTS.md#escalation-and-handoff

# Segments known to require human review regardless of confidence (per
# confidence_eval.py — the poorly-calibrated ones).
HIGH_RISK_SEGMENTS: set[tuple[str, str]] = {
    ("invoice_eu", "total_amount"),
}


@dataclass(frozen=True)
class RoutingDecision:
    route: Route
    reasons: list[str]


def route_extraction(ctx: ExtractionContext, *, threshold: float = 0.92) -> RoutingDecision:
    reasons: list[str] = []
    if (ctx.doc_type, ctx.field) in HIGH_RISK_SEGMENTS:
        reasons.append(f"segment ({ctx.doc_type}, {ctx.field}) is on the high-risk list")
    if ctx.confidence < threshold:
        reasons.append(f"confidence {ctx.confidence:.2f} below threshold {threshold:.2f}")
    for flag in ctx.source_flags:
        if flag in ("ambiguous", "contradictory", "low_quality_scan"):
            reasons.append(f"source flag: {flag}")
    return RoutingDecision("human" if reasons else "auto", reasons or ["high confidence, clean source, segment trusted"])


FIXTURES: list[tuple[ExtractionContext, Route, str]] = [
    (ExtractionContext("invoice_us", "total_amount", 0.98), "auto",
     "high conf + trusted segment"),
    (ExtractionContext("invoice_us", "total_amount", 0.85), "human",
     "below threshold"),
    (ExtractionContext("invoice_eu", "total_amount", 0.97), "human",
     "high-risk segment overrides confidence"),
    (ExtractionContext("invoice_eu", "invoice_number", 0.96), "auto",
     "EU invoice number is fine; only the total_amount segment is high risk"),
    (ExtractionContext("receipt_pos", "receipt_id", 0.99, ["low_quality_scan"]), "human",
     "source flag forces review even with high confidence"),
    (ExtractionContext("purchase_order", "po_number", 0.96, ["ambiguous"]), "human",
     "ambiguous source"),
    (ExtractionContext("receipt_pos", "receipt_id", 0.91), "human",
     "below threshold"),
    (ExtractionContext("purchase_order", "po_number", 0.94, ["contradictory"]), "human",
     "two values in source contradict — never auto"),
]


def main() -> None:
    print("=" * 78)
    print(" Auto vs. human routing — confidence is necessary but NOT sufficient")
    print("=" * 78)
    correct = 0
    for ctx, expected, why in FIXTURES:
        d = route_extraction(ctx)
        ok = d.route == expected
        if ok:
            correct += 1
        mark = "OK" if ok else "X "
        print(f"\n  [{mark}] route={d.route:<6}  expected={expected}")
        print(f"       ctx: doc={ctx.doc_type} field={ctx.field} conf={ctx.confidence}"
              + (f" flags={ctx.source_flags}" if ctx.source_flags else ""))
        print(f"       reasons: {'; '.join(d.reasons)}")
        print(f"       note: {why}")

    print(f"\n  {correct}/{len(FIXTURES)} routing decisions matched expectations.")

    print("\n--- WHY NOT JUST A CONFIDENCE THRESHOLD? ---")
    print("  - 'invoice_eu / total_amount' returns 0.97 confidence WHILE being")
    print("    wrong 70% of the time. A pure threshold passes it through.")
    print("  - Source-derived signals ('low_quality_scan', 'ambiguous',")
    print("    'contradictory') are independent of model confidence and can")
    print("    force a review even on a 0.99 extraction.")
    print("  - Calibration is local. Trust per-segment numbers (confidence_eval.py)")
    print("    not the aggregate, and keep a known-bad segment on a deny-list")
    print("    until its segment-level accuracy recovers.")


if __name__ == "__main__":
    main()
