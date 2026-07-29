"""Zero-shot extraction — prose-only instructions, no examples.

Task 4.2: When document FORMATS vary widely (inline citation vs. bibliography,
narrative prose vs. table, informal field-notes), a prose-only "please extract
X, Y, Z" prompt is brittle. The model fills in plausible-looking values for
the wrong format, or omits fields it should have inferred.

This file is the BAD baseline. Compare with `few_shot.py`.

Live mode (needs ANTHROPIC_API_KEY in .env):
    uv run python exam_demos_v2/task_4_2_few_shot_examples/zero_shot.py

Offline scoring against canned outputs lives in `eval.py`.
"""

from __future__ import annotations

import os
from pathlib import Path

DOC_DIR = Path(__file__).parent / "fixture_documents"

# ── CONCEPT: zero-shot prompting ──────────────────────────────────────────
# Instructions only, no examples. The prompt says WHAT to extract but never
# shows HOW to handle the weird shapes ("one-eighth", "12ish%", "[1]").
# Two seeded weaknesses to notice below:
#   - "If a field is unclear, do your best" invites fabrication — contrast
#     the nullable-field pattern of Task 4.3.
#   - The self-reported `confidence` field is noise: the model generates
#     both the value and the confidence (same lesson as Task 4.1).
# See CONCEPTS.md#few-shot-prompting
ZERO_SHOT_INSTRUCTION = """\
You are extracting structured population data from research documents.

Return JSON with fields:
  basin           string
  decline_pct     number, percent decline as a positive number
  citation        string, the cited author/source
  confidence      "high" | "medium" | "low"

If a field is unclear, do your best.
"""


def build_prompt(doc_text: str) -> str:
    return f"{ZERO_SHOT_INSTRUCTION}\n\nDocument:\n{doc_text}\n"


def main() -> None:
    if not os.getenv("ANTHROPIC_API_KEY"):
        # Load lazily so import-time has no SDK dependency.
        from dotenv import load_dotenv  # noqa: PLC0415
        load_dotenv(dotenv_path=Path(__file__).parent.parent.parent / ".env")
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY not set — run exam_demos_v2/task_4_2_few_shot_examples/eval.py for the offline comparison.")
        return

    import anthropic  # noqa: PLC0415

    client = anthropic.Anthropic()
    for doc_path in sorted(DOC_DIR.glob("*.txt")):
        print(f"\n=== {doc_path.name} (zero-shot) ===")
        # ── CONCEPT: message (user / assistant) ───────────────────────────
        # One stateless API call per document: a single `user` message in,
        # one `assistant` message out. Nothing carries over between calls —
        # the prompt must contain everything the model needs, every time.
        # See CONCEPTS.md#message-user--assistant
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
