"""Stratified sampler for ongoing accuracy measurement.

Task 5.5: once a structured-extraction system is deployed, you still need an
ongoing measurement loop — sample a fraction of *auto-approved* (high-confidence)
extractions and have a human verify them. The sampling MUST be stratified by
the segments that matter (doc_type x field), otherwise a small but
problematic segment is sampled too rarely to detect.

Pure Python, deterministic with a fixed seed. Offline:

    uv run python exam_demos_v2/task_5_5_human_review_confidence/stratified_sampler.py
"""

from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class Item:
    id: str
    doc_type: str
    field: str
    confidence: float


# ── CONCEPT: stratified sampling keeps small segments measurable ──────────
# Ongoing measurement is what keeps confidence CALIBRATED after deploy. A
# naive random sample allocates by population size, so a 50-item problem
# segment gets ~1 human-verified sample — statistically invisible. A per-
# stratum floor guarantees every (doc_type, field) stays measurable.
# See CONCEPTS.md#escalation-and-handoff
def stratified_sample(
    items: list[Item],
    *,
    per_stratum: int,
    min_confidence: float = 0.90,
    seed: int = 42,
) -> list[Item]:
    """Sample `per_stratum` items from each (doc_type, field) stratum where
    confidence >= min_confidence. Deterministic for a given seed."""
    rng = random.Random(seed)
    by_stratum: dict[tuple[str, str], list[Item]] = defaultdict(list)
    for it in items:
        if it.confidence >= min_confidence:
            by_stratum[(it.doc_type, it.field)].append(it)
    out: list[Item] = []
    for (dt, field), pool in sorted(by_stratum.items()):
        n = min(per_stratum, len(pool))
        out.extend(rng.sample(pool, n))
    return out


def _fixture_population() -> list[Item]:
    items: list[Item] = []
    pop = {
        ("invoice_us", "invoice_number"): 500,
        ("invoice_us", "total_amount"):   500,
        ("invoice_eu", "invoice_number"): 200,
        ("invoice_eu", "total_amount"):    50,   # small — easy to under-sample
        ("receipt_pos", "receipt_id"):    1200,
        ("purchase_order", "po_number"):   80,
    }
    for (dt, fl), n in pop.items():
        for i in range(n):
            items.append(Item(f"{dt}_{fl}_{i:05d}", dt, fl, 0.92 + (i % 7) * 0.01))
    return items


def main() -> None:
    pop = _fixture_population()
    print("=" * 72)
    print(" Stratified sampling for ongoing accuracy measurement")
    print("=" * 72)
    print(f"  population (auto-approved, conf >= 0.90): {len(pop)}")

    print("\n--- NAIVE: 100 random items, NOT stratified ---")
    rng = random.Random(42)
    naive = rng.sample(pop, 100)
    naive_dist: dict[tuple[str, str], int] = defaultdict(int)
    for it in naive:
        naive_dist[(it.doc_type, it.field)] += 1
    for (dt, fl), n in sorted(naive_dist.items()):
        print(f"    {dt:<16} {fl:<18} {n:>3} sampled")
    print(f"  Note: invoice_eu / total_amount got {naive_dist.get(('invoice_eu','total_amount'), 0)} sample(s) —")
    print(f"  too few to detect a 30% accuracy segment with statistical power.")

    print("\n--- STRATIFIED: 20 per (doc_type, field) ---")
    sample = stratified_sample(pop, per_stratum=20, seed=42)
    strat_dist: dict[tuple[str, str], int] = defaultdict(int)
    for it in sample:
        strat_dist[(it.doc_type, it.field)] += 1
    for (dt, fl), n in sorted(strat_dist.items()):
        print(f"    {dt:<16} {fl:<18} {n:>3} sampled")
    print(f"  Every segment gets enough samples — including the tiny problematic one.")

    print("\n--- DETERMINISM CHECK ---")
    sample2 = stratified_sample(pop, per_stratum=20, seed=42)
    assert [it.id for it in sample] == [it.id for it in sample2]
    print("  same seed → same sample (audit-friendly).")

    print("\n--- WHY STRATIFICATION MATTERS HERE ---")
    print("  The small EU-total-amount segment is the very one with 30% accuracy")
    print("  (see confidence_eval.py). A naive random sample under-represents it")
    print("  so far that the bug stays invisible for weeks. Stratified sampling")
    print("  guarantees a floor of human-verified samples per segment, so a")
    print("  problem segment can't hide behind a healthy aggregate.")


if __name__ == "__main__":
    main()
