"""Offline scorer for the zero-shot vs. few-shot prompt comparison.

Task 4.2: When document formats vary, a prose-only ('zero-shot') instruction
gives the model no guidance on how to handle ambiguous cases — informal
phrasing, fraction-based numbers, bibliographic references etc. — so output
quality drops on those formats.

A few-shot prompt with 2-4 examples chosen to cover the ambiguous formats
teaches the disambiguation strategy itself, not just the schema. Few-shot
generalizes to novel formats that share characteristics with the examples.

This script uses a fake-LLM STUB that returns canned outputs per (prompt,
document) pair encoding the typical mistake pattern:

  zero-shot:  - misses the citation in the bibliography doc (doesn't connect [1]).
              - returns the wrong decline for narrative ("just shy of two
                hundred ... two hundred and twenty" -> can't convert without
                guidance, picks something plausible).
              - mishandles informal "12ish%" (rounds, drops uncertainty).

  few-shot:   - handles all five formats consistently using the example patterns.

Score = (# of (basin, decline_pct, citation, uncertainty_note) fields matching
ground truth) / total fields.

Run:
    uv run python exam_demos_v2/task_4_2_few_shot_examples/eval.py
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

DOC_DIR = Path(__file__).parent / "fixture_documents"


@dataclass(frozen=True)
class Extraction:
    basin: str | None
    decline_pct: float | None
    citation: str | None
    uncertainty_note: str | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "basin": self.basin, "decline_pct": self.decline_pct,
            "citation": self.citation, "uncertainty_note": self.uncertainty_note,
        }


# Ground truth — what an ideal extraction looks like per document, for the
# *primary* basin discussed (Lake Okanagan in every doc).
GROUND_TRUTH: dict[str, Extraction] = {
    "doc1_inline_citation.txt": Extraction(
        basin="Lake Okanagan", decline_pct=12.0,
        citation="Patel et al. (2024)", uncertainty_note=None,
    ),
    "doc2_bibliography.txt": Extraction(
        basin="Lake Okanagan", decline_pct=12.5,
        citation="Patel et al., 2024",
        uncertainty_note="fraction phrase 'one-eighth' converted to 12.5%",
    ),
    "doc3_narrative.txt": Extraction(
        basin="Lake Okanagan", decline_pct=9.1,  # ~200 from 220 ≈ 9.1%
        citation=None,
        uncertainty_note="narrative phrasing 'just shy of two hundred ... roughly two hundred and twenty'",
    ),
    "doc4_table.txt": Extraction(
        basin="Lake Okanagan", decline_pct=11.5,
        citation="BC Wildlife Annual Tally (2024)", uncertainty_note=None,
    ),
    "doc5_informal.txt": Extraction(
        basin="Lake Okanagan", decline_pct=12.0,
        citation="Patel",
        uncertainty_note="informal estimate '12ish%' in field-notes",
    ),
}

# ── CONCEPT: fake-LLM stub (the offline-driver pattern) ───────────────────
# No API call happens in this file. The canned outputs below encode the
# TYPICAL mistake pattern of each prompt so the comparison runs
# deterministically with no key and no network. What the demo teaches is the
# STRUCTURE of the lift, not a specific numeric on real data.
#
# ── CONCEPT: hallucination on ambiguous formats ───────────────────────────
# Without examples, the model fills ambiguous fields with plausible-looking
# values (doc3: decline_pct=10.0 invented rather than converted), drops
# fields it should have inferred (doc2: the [1] citation), and strips
# uncertainty (doc5: "12ish%" becomes a confident 12.0 with no note).
# Few-shot reduces this because the examples SHOW what handling each
# ambiguous shape correctly looks like. See CONCEPTS.md#few-shot-prompting
# Canned zero-shot output. Encodes the typical mistakes a no-example prompt
# makes on these varied formats.
FAKE_ZERO_SHOT: dict[str, Extraction] = {
    "doc1_inline_citation.txt": Extraction(
        # Easy format - gets it right.
        basin="Lake Okanagan", decline_pct=12.0,
        citation="Patel et al. (2024)", uncertainty_note=None,
    ),
    "doc2_bibliography.txt": Extraction(
        # Misses the [1] -> bibliography resolution; misses fraction conversion.
        basin="Lake Okanagan", decline_pct=None,
        citation=None, uncertainty_note=None,
    ),
    "doc3_narrative.txt": Extraction(
        # Picks something plausible-sounding without conversion.
        basin="Lake Okanagan", decline_pct=10.0,
        citation=None, uncertainty_note=None,
    ),
    "doc4_table.txt": Extraction(
        # Tables are easy — gets it.
        basin="Lake Okanagan", decline_pct=11.5,
        citation="BC Wildlife Annual Tally (2024)", uncertainty_note=None,
    ),
    "doc5_informal.txt": Extraction(
        # Strips approximation, doesn't normalize the lowercase author,
        # drops the note that the source was informal.
        basin="okanagan basin", decline_pct=12.0,
        citation="pat patel", uncertainty_note=None,
    ),
}

# ── CONCEPT: generalization from examples ─────────────────────────────────
# The few-shot run matches ground truth on ALL FIVE documents even though
# only three shapes appeared as examples — the reasoning in the examples
# teaches the strategy, and the strategy transfers to novel formats that
# share characteristics with the examples. See CONCEPTS.md#few-shot-prompting
# Canned few-shot output. The examples taught the model how to handle all
# three ambiguous patterns, so the output is consistent across formats.
FAKE_FEW_SHOT: dict[str, Extraction] = {
    name: gt for name, gt in GROUND_TRUTH.items()
}


def _field_score(predicted: Extraction, truth: Extraction) -> tuple[int, int]:
    p, t = predicted.as_dict(), truth.as_dict()
    matched = 0
    for k in t:
        if p[k] == t[k]:
            matched += 1
        elif isinstance(p[k], float) and isinstance(t[k], float):
            if abs(p[k] - t[k]) < 0.05:
                matched += 1
    return matched, len(t)


def score(canned: dict[str, Extraction]) -> dict[str, Any]:
    per_doc = {}
    total_matched = 0
    total_fields = 0
    for name, pred in canned.items():
        m, n = _field_score(pred, GROUND_TRUTH[name])
        per_doc[name] = (m, n)
        total_matched += m
        total_fields += n
    return {
        "per_doc": per_doc,
        "accuracy": total_matched / total_fields,
        "total_matched": total_matched,
        "total_fields": total_fields,
    }


def main() -> None:
    print("=" * 74)
    print(" Zero-shot vs. Few-shot extraction — OFFLINE scoring")
    print("=" * 74)
    zs = score(FAKE_ZERO_SHOT)
    fs = score(FAKE_FEW_SHOT)

    docs = sorted(GROUND_TRUTH.keys())
    print(f"\n  {'document':32s}  zero-shot   few-shot")
    print(f"  {'-' * 32}  ---------   --------")
    for d in docs:
        zm, zn = zs["per_doc"][d]
        fm, fn = fs["per_doc"][d]
        print(f"  {d:32s}  {zm}/{zn}         {fm}/{fn}")
    print(f"  {'-' * 32}  ---------   --------")
    print(f"  {'overall accuracy':32s}  {zs['accuracy']:.2f}        {fs['accuracy']:.2f}")
    print()
    print(f"  field-accuracy lift: {fs['accuracy'] - zs['accuracy']:+.2f}")
    print()
    print("-" * 74)
    print("  Lesson: 2-4 worked examples covering the ambiguous formats teach")
    print("  the disambiguation strategy — fractional phrases, informal")
    print("  approximations, bibliographic resolution — not just the schema.")
    print("  Zero-shot prose works on easy formats (doc1, doc4) and fails on")
    print("  the rest. The examples are what bridges the gap.")


if __name__ == "__main__":
    main()
