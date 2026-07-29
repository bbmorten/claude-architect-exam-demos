"""Offline scorer for the vague-vs-explicit prompt comparison.

Task 4.1: a vague review prompt ("be conservative", "only report high-confidence")
produces a lot of false positives, because the model has no concrete criterion to
distinguish "comment contradicts code" from "comment is fuzzy" — so it flags
borderline cases too. An explicit prompt with severity criteria + worked
examples narrows what counts as a finding, lifting precision substantially.

This script SIMULATES that difference deterministically against
`fixture_findings.json`. It is NOT calling Claude — it encodes the kind of
mistake each prompt typically makes:

  prompt_vague.txt    — flags everything that is contradictory, AND flags
                        roughly half of the "imprecise_but_compatible"
                        comments (the over-flagging FP pattern), AND flags
                        the stylistic "see RFC 7231" / "TODO: deprecated"
                        comments occasionally.

  prompt_explicit.txt — flags exactly the comments matching the explicit
                        severity criteria (contradicts_behavior + stale_reference),
                        skips everything else.

The encoded heuristics are pessimistic toward the vague prompt — and that
*is* the lesson. The point is to show the LIFT, not to claim a specific
numeric on real data.

What this teaches: explicit categorical criteria (with worked examples) beat
vague "be conservative" instructions and self-reported confidence scores.
Concept map: explicit criteria -> CONCEPTS.md#the-five-recurring-anti-patterns-exam-wide,
worked examples -> CONCEPTS.md#few-shot-prompting.

Run:
    uv run python exam_demos_v2/task_4_1_explicit_criteria_vs_vague/eval.py
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

FIXTURE = Path(__file__).parent / "fixture_findings.json"


@dataclass(frozen=True)
class PromptResult:
    name: str
    flagged_ids: set[int]


# ── CONCEPT: vague instructions are not criteria ──────────────────────────
# "Be conservative" and "only high-confidence" give the model an *attitude*,
# not a decision rule. With no categorical definition of what counts as a
# finding, borderline cases (imprecise-but-compatible comments) get flagged
# too — that is exactly where false positives come from.
# See CONCEPTS.md#the-five-recurring-anti-patterns-exam-wide (anti-pattern 3)
def simulate_vague(items: list[dict]) -> set[int]:
    """Vague prompt: catches real bugs but over-flags imprecise / stylistic
    comments because 'be conservative' is not a criterion the model can apply."""
    flagged: set[int] = set()
    for it in items:
        cat = it["category"]
        # Real contradictions and stale references — usually caught.
        if cat in ("contradicts_behavior", "stale_reference"):
            flagged.add(it["id"])
        # Imprecise-but-compatible comments — over-flagged. Deterministic FP
        # pattern: every other imprecise comment is mistakenly flagged.
        elif cat == "imprecise_but_compatible" and (it["id"] % 2 == 0):
            flagged.add(it["id"])
        # ── CONCEPT: self-reported confidence is noise ────────────────────
        # The vague prompt asks the model for a confidence score. But the
        # model generates both the finding AND the score, so "high
        # confidence" is not independent evidence — a stylistic FP (id 6)
        # sails through on it. See CONCEPTS.md#escalation-and-handoff
        elif cat == "stylistic" and it["id"] == 6:
            flagged.add(it["id"])
    return flagged


# ── CONCEPT: explicit categorical criteria ────────────────────────────────
# The explicit prompt defines two REPORT severities and two DO-NOT-REPORT
# severities, each with a worked code example (a few-shot technique). A
# finding either meets the contract or it doesn't — no confidence gradient
# needed; the severity contract IS the confidence.
# See CONCEPTS.md#few-shot-prompting
def simulate_explicit(items: list[dict]) -> set[int]:
    """Explicit prompt: only the two REPORT severities trip a finding."""
    return {
        it["id"]
        for it in items
        if it["category"] in ("contradicts_behavior", "stale_reference")
    }


# ── CONCEPT: precision vs. recall ─────────────────────────────────────────
# precision = of everything flagged, how much was real. False positives are
#             the precision killers — and what erodes reviewer trust.
# recall    = of everything real, how much was flagged. False negatives are
#             missed bugs.
# Task 4.1's fix lifts precision WITHOUT sacrificing recall: the explicit
# criteria drop the borderline flags but keep every real contradiction.
def score(name: str, flagged: set[int], items: list[dict]) -> dict:
    truth = {it["id"] for it in items if it["ground_truth_flag"]}
    tp = len(flagged & truth)
    fp = len(flagged - truth)
    fn = len(truth - flagged)
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return {
        "name": name,
        "tp": tp, "fp": fp, "fn": fn,
        "precision": precision, "recall": recall, "f1": f1,
        "flagged_count": len(flagged),
        "false_positive_ids": sorted(flagged - truth),
        "missed_ids": sorted(truth - flagged),
    }


def _row(s: dict) -> str:
    return (f"  precision={s['precision']:.2f}  recall={s['recall']:.2f}  "
            f"f1={s['f1']:.2f}  | TP={s['tp']}  FP={s['fp']}  FN={s['fn']}")


def main() -> None:
    items = json.loads(FIXTURE.read_text())["items"]
    truth_count = sum(1 for it in items if it["ground_truth_flag"])

    print("=" * 74)
    print(" Vague vs. explicit review prompt — OFFLINE scoring")
    print("=" * 74)
    print(f"  fixture: {len(items)} comments, {truth_count} are genuine "
          f"contradictions/stale references.")
    print()

    vague = score("VAGUE", simulate_vague(items), items)
    explicit = score("EXPLICIT", simulate_explicit(items), items)

    print("VAGUE prompt   (prompt_vague.txt):")
    print(_row(vague))
    print(f"  false positives: {vague['false_positive_ids']}")
    print(f"  missed         : {vague['missed_ids']}")
    print()
    print("EXPLICIT prompt (prompt_explicit.txt):")
    print(_row(explicit))
    print(f"  false positives: {explicit['false_positive_ids']}")
    print(f"  missed         : {explicit['missed_ids']}")
    print()

    lift_precision = explicit["precision"] - vague["precision"]
    lift_recall = explicit["recall"] - vague["recall"]
    print("-" * 74)
    print(f"  precision lift: {lift_precision:+.2f}")
    print(f"  recall    lift: {lift_recall:+.2f}")
    print("-" * 74)
    print("  Lesson: explicit severity criteria + worked examples shrink the")
    print("  false-positive set without sacrificing the real contradictions.")
    print("  'Be conservative' and 'self-reported confidence' do not.")


if __name__ == "__main__":
    main()
