"""Few-shot extraction — same task plus 3 ambiguous-format worked examples.

Task 4.2: 2-4 well-chosen examples beat detailed prose for consistency across
varied document formats. The examples below were chosen to cover the
ambiguous cases:

  Example 1 — inline-citation prose: shows how to lift `citation` from
              "Patel et al. (2024)"-style parentheticals.
  Example 2 — bibliography + narrative: shows how to map a numeric reference
              like "[1]" back to the bibliography entry, and how to convert a
              fraction phrase like "one-eighth" to a percent.
  Example 3 — informal field-notes: shows how to handle approximations
              ("12ish%") and lowercase author names — and when to surface
              uncertainty.

The shape of EACH example matters: input → reasoning hint → output. That
teaches not just the schema but the disambiguation strategy.

Live mode (needs ANTHROPIC_API_KEY in .env):
    uv run python exam_demos_v2/task_4_2_few_shot_examples/few_shot.py

Offline scoring against canned outputs lives in `eval.py`.
"""

from __future__ import annotations

import os
from pathlib import Path

DOC_DIR = Path(__file__).parent / "fixture_documents"

# ── CONCEPT: few-shot prompting ───────────────────────────────────────────
# 2-4 concrete input→output examples communicate format and judgment more
# reliably than prose instructions alone. Selection is the craft: the three
# examples below each cover one AMBIGUOUS shape (inline citation, fraction
# phrase + bibliography, informal notes) — not three repeats of the easy
# case, which would not generalize. See CONCEPTS.md#few-shot-prompting
#
# ── CONCEPT: reasoning shown in the example ───────────────────────────────
# Each example is input → Reasoning → output, not just input → output. The
# Reasoning section is what teaches the DISAMBIGUATION STRATEGY ("one-eighth"
# = 12.5%; resolve [1] against the bibliography; "12ish%" -> value + note),
# so the model generalizes to novel formats instead of memorizing these
# three. See CONCEPTS.md#few-shot-prompting
FEW_SHOT_PROMPT = """\
You are extracting structured population data from research documents.

Return ONLY JSON with fields:
  basin             string
  decline_pct       number, percent decline as a positive number
  citation          string, the cited author/source (or null)
  uncertainty_note  string, only set if the source phrasing is informal /
                    approximate / fractional — describe the source phrasing

Three worked examples follow. Study how the reasoning maps source phrasing
to the output, especially for informal or non-numeric phrasing.

--- EXAMPLE 1 (inline citation in prose) ---
Input:
  "Recent fieldwork by Patel et al. (2024) showed the Eastern grebe in
   Lake Okanagan declined by approximately 12% over 2019-2023."
Reasoning:
  - "approximately 12%" -> decline_pct = 12
  - Inline citation -> citation = "Patel et al. (2024)"
  - "approximately" is mild softening, not an informal estimate -> no note
Output:
  {"basin": "Lake Okanagan", "decline_pct": 12,
   "citation": "Patel et al. (2024)", "uncertainty_note": null}

--- EXAMPLE 2 (numbered bibliography + fraction phrase) ---
Input:
  "The decline in Lake Okanagan is on the order of one-eighth of the 2019
   baseline. References: [1] Patel et al., 2024."
Reasoning:
  - "one-eighth" = 12.5%, but phrased as a fraction not a number.
  - Bibliographic [1] resolves to "Patel et al., 2024" — lift that.
  - Fraction-based phrasing -> set uncertainty_note.
Output:
  {"basin": "Lake Okanagan", "decline_pct": 12.5,
   "citation": "Patel et al., 2024",
   "uncertainty_note": "fraction phrase 'one-eighth' converted to 12.5%"}

--- EXAMPLE 3 (informal field-notes) ---
Input:
  "okanagan basin, grebes way down (maybe 12ish%). cite: pat patel."
Reasoning:
  - "12ish%" is informal approximation -> decline_pct = 12, set note.
  - "pat patel" lowercased -> normalize to "Patel".
  - Field-notes register signals uncertainty.
Output:
  {"basin": "Lake Okanagan", "decline_pct": 12,
   "citation": "Patel",
   "uncertainty_note": "informal estimate '12ish%' in field-notes"}
--- END EXAMPLES ---

Now extract from the document below. Output ONLY the JSON object.
"""


# ── CONCEPT: hallucination reduction via modeled outputs ──────────────────
# The examples SHOW `null` and `uncertainty_note` in use, so the model has a
# modeled way to say "no citation" or "this number was informal" instead of
# fabricating a clean-looking value. Same instinct as nullable fields in
# Task 4.3. See CONCEPTS.md#structured-output-tool-use--json-schema
def build_prompt(doc_text: str) -> str:
    return f"{FEW_SHOT_PROMPT}\n\nDocument:\n{doc_text}\n"


def main() -> None:
    if not os.getenv("ANTHROPIC_API_KEY"):
        from dotenv import load_dotenv  # noqa: PLC0415
        load_dotenv(dotenv_path=Path(__file__).parent.parent.parent / ".env")
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY not set — run exam_demos_v2/task_4_2_few_shot_examples/eval.py for the offline comparison.")
        return

    import anthropic  # noqa: PLC0415

    client = anthropic.Anthropic()
    for doc_path in sorted(DOC_DIR.glob("*.txt")):
        print(f"\n=== {doc_path.name} (few-shot) ===")
        msg = client.messages.create(
            model="claude-sonnet-4-5",
            max_tokens=400,
            messages=[{"role": "user", "content": build_prompt(doc_path.read_text())}],
        )
        for block in msg.content:
            if block.type == "text":
                print(block.text)


if __name__ == "__main__":
    main()
