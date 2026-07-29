"""Segmented accuracy — why aggregate 97% can hide a poor segment.

Task 5.5: a structured-extraction system reports 97% accuracy in aggregate.
That number is a lie if it masks 70% accuracy on one document type or one
field. Confidence calibration is per-segment, not global.

This module is pure. Run offline:

    uv run python exam_demos_v2/task_5_5_human_review_confidence/confidence_eval.py
"""

from __future__ import annotations

from dataclasses import dataclass
from collections import defaultdict
from typing import Literal

DocumentType = Literal["invoice_us", "invoice_eu", "receipt_pos", "purchase_order"]


# ── CONCEPT: confidence must be calibrated on labeled data ────────────────
# `model_confidence` is what the model SAYS; `ground_truth` is what a human
# VERIFIED. Calibration means comparing the two on a labeled validation set —
# a self-report is meaningless until it has been checked against ground truth.
# See CONCEPTS.md#escalation-and-handoff
@dataclass(frozen=True)
class Extraction:
    doc_type: DocumentType
    field: str
    extracted: str
    model_confidence: float       # what the model self-reported (0..1)
    ground_truth: str             # the human-verified answer

    @property
    def correct(self) -> bool:
        return self.extracted.strip().lower() == self.ground_truth.strip().lower()


# Fixture: 60 extractions across 4 doc types x 3 fields, with the
# invoice_eu / total_amount segment seeded to perform poorly.
def _fixture() -> list[Extraction]:
    items: list[Extraction] = []
    # invoice_us — high accuracy across the board (60 items)
    for i in range(30):
        items.append(Extraction("invoice_us", "invoice_number", f"INV-{1000+i}", 0.98, f"INV-{1000+i}"))
    for i in range(30):
        gt = f"{100 + i}.00"
        items.append(Extraction("invoice_us", "total_amount", gt, 0.95, gt))
    # invoice_eu — invoice_number ok, total_amount POOR (EU comma decimals tripping the model)
    for i in range(30):
        items.append(Extraction("invoice_eu", "invoice_number", f"FR-{2000+i}", 0.94, f"FR-{2000+i}"))
    # receipt_pos — high accuracy
    for i in range(60):
        gt = f"R-{3000+i}"
        items.append(Extraction("receipt_pos", "receipt_id", gt, 0.99, gt))
    # purchase_order — high accuracy
    for i in range(20):
        gt = f"PO-{4000+i}"
        items.append(Extraction("purchase_order", "po_number", gt, 0.97, gt))
    # ── CONCEPT: semantic errors pass schema validation ───────────────────
    # "205.50" for a ground truth of "205,50" parses fine — a JSON schema
    # eliminates SYNTAX errors, not SEMANTIC ones. Only labeled ground truth
    # catches this class. See CONCEPTS.md#structured-output-tool-use--json-schema
    # THE POOR SEGMENT: only 10 items, 70% wrong — small enough to hide in aggregate
    for i in range(10):
        gt = f"{200 + i},50"
        wrong = gt.replace(",", ".")
        items.append(Extraction("invoice_eu", "total_amount", gt if i >= 7 else wrong, 0.93, gt))
    return items


def aggregate_accuracy(items: list[Extraction]) -> float:
    if not items:
        return 0.0
    return sum(1 for e in items if e.correct) / len(items)


# ── CONCEPT: aggregate accuracy hides per-segment failure ─────────────────
# One number over 180 items lets a 10-item, 30%-accurate segment hide behind
# healthy siblings. Reliability is judged per (doc_type, field) — sorted
# ascending so the worst segment is the first thing you read. The routing
# decision that acts on this lives in routing.py.
# See CONCEPTS.md#escalation-and-handoff
def segmented_accuracy(items: list[Extraction]) -> list[tuple[str, str, int, float]]:
    """Returns rows of (doc_type, field, n, accuracy) sorted by accuracy asc."""
    groups: dict[tuple[str, str], list[Extraction]] = defaultdict(list)
    for e in items:
        groups[(e.doc_type, e.field)].append(e)
    rows = [
        (dt, f, len(es), sum(1 for e in es if e.correct) / len(es))
        for (dt, f), es in groups.items()
    ]
    rows.sort(key=lambda r: r[3])
    return rows


def main() -> None:
    items = _fixture()
    print("=" * 72)
    print(" Confidence calibration — aggregate vs. per-segment accuracy")
    print("=" * 72)

    agg = aggregate_accuracy(items)
    print(f"\n  AGGREGATE accuracy:  {agg*100:.1f}%   (n={len(items)})")

    print("\n  PER-SEGMENT accuracy (lowest first):")
    print(f"    {'doc_type':<16} {'field':<18} {'n':>4}  acc")
    print(f"    {'-'*16} {'-'*18} {'-'*4}  {'-'*5}")
    for dt, f, n, acc in segmented_accuracy(items):
        flag = "  ← outlier" if acc < 0.80 else ""
        print(f"    {dt:<16} {f:<18} {n:>4}  {acc*100:.1f}%{flag}")

    print("\n--- WHAT THIS REVEALS ---")
    print("  The aggregate hides a serious failure mode: EU invoice totals are")
    print("  extracted wrong 70% of the time (comma decimal handled as period).")
    print("  And the model's self-reported confidence on those wrong extractions")
    print("  is HIGH (~0.93) — i.e. it is confidently wrong. This is exactly the")
    print("  pattern that defeats a single global confidence threshold.")
    print()
    print("  Mitigation: segment-specific thresholds. Always pass EU invoice")
    print("  totals through human review until the segment-level metric closes")
    print("  the gap. Trust the global threshold only when segments concur.")


if __name__ == "__main__":
    main()
