"""Live extraction using the Anthropic SDK's tool_use machinery.

Task 4.3: Same prompt, three `tool_choice` modes, side by side. The point is
to make the difference observable:

  tool_choice="auto"   — the model decides whether to call extract_invoice.
                         For a clean extraction prompt it will choose to,
                         but it MAY also reply in text first.
  tool_choice="any"    — the model MUST call SOME tool (here, there's only
                         one, so this forces extract_invoice).
  tool_choice forced   — {"type": "tool", "name": "extract_invoice"} — the
                         model MUST call THIS specific tool. Strongest
                         guarantee. Use this for batch extraction pipelines.

Schema-level guarantees you get for free:
  - The model cannot emit malformed JSON. The SDK rejects it.
  - Required fields are enforced.
  - Nullable optional fields are permitted to be null (no hallucination).
  - Enum fields are constrained.

What the schema does NOT guarantee — and Task 4.4 picks up:
  - Line items sum to total.
  - Dates parse.
  - Currency is consistent.

Live mode (needs ANTHROPIC_API_KEY in .env):
    uv run python exam_demos_v2/task_4_3_tool_use_structured_output/extract.py

Offline mode runs Pydantic round-trips against fixture invoices — see
offline_schema_demo.py.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from schemas import INVOICE_TOOL_SCHEMA

SAMPLE_INVOICE_TEXT = """\
Acme Widgets Inc.                      Invoice #INV-2024-0815
123 Industry Way                       Date:  2024-08-15
Smallville, KS  USA                    Due:   2024-09-14
                                       PO:    PO-77231

Bill to: Beta Corp.

  Description                  Qty   Unit Price    Line Total
  --------------------------   ---   ----------    ----------
  Widget Type A (gold)           5      120.00         600.00
  Widget Type B (silver)        10       45.00         450.00
  Custom engraving fee           1       80.00          80.00

                                      Subtotal:     1,130.00
                                      Tax (8%):        90.40
                                      Total:        1,220.40 USD

Payment via SWIFT wire (Bank: First National, ref INV-2024-0815).
"""


# ── CONCEPT: tool_choice ───────────────────────────────────────────────────
# tool_choice controls WHETHER and WHICH tool the model may call on this
# request: "auto" = model decides (may answer in prose instead); "any" =
# must call SOME tool; {"type": "tool", "name": ...} = must call THIS tool.
# For pipeline extraction, forcing the tool is the strongest guarantee that
# every request yields structured output. See CONCEPTS.md#tool_choice
def _run_mode(client, mode: dict | str, doc_text: str) -> dict | None:
    """Make one Messages API call with the given tool_choice. Returns the
    tool_use input dict, or None if the model didn't call the tool."""
    response = client.messages.create(
        model="claude-sonnet-4-5",
        max_tokens=1024,
        tools=[INVOICE_TOOL_SCHEMA],
        tool_choice=mode if isinstance(mode, dict) else {"type": mode},
        messages=[{
            "role": "user",
            "content": f"Extract invoice fields from this document:\n\n{doc_text}",
        }],
    )
    # ── CONCEPT: the tool_use content block ────────────────────────────────
    # The assistant message is a list of content blocks. A tool call arrives
    # as a `tool_use` block whose `input` is the schema-conforming dict —
    # that dict IS the structured output; no parsing JSON out of prose. In an
    # agentic loop we would execute the tool and send back a `tool_result`;
    # for one-shot extraction we just harvest `input` and stop.
    # See CONCEPTS.md#tool_use-and-tool_result-blocks
    for block in response.content:
        if block.type == "tool_use" and block.name == "extract_invoice":
            return dict(block.input)
    return None


def main() -> None:
    if not os.getenv("ANTHROPIC_API_KEY"):
        from dotenv import load_dotenv  # noqa: PLC0415
        load_dotenv(dotenv_path=Path(__file__).parent.parent.parent / ".env")
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY not set — run offline_schema_demo.py for the no-API path.")
        return

    import anthropic  # noqa: PLC0415

    client = anthropic.Anthropic()
    print("=" * 74)
    print(" extract_invoice — three tool_choice modes against one invoice")
    print("=" * 74)

    for label, choice in [
        ("auto",   "auto"),
        ("any",    "any"),
        ("forced", {"type": "tool", "name": "extract_invoice"}),
    ]:
        print(f"\n--- tool_choice = {label} ---")
        result = _run_mode(client, choice, SAMPLE_INVOICE_TEXT)
        if result is None:
            print("  (model did not call extract_invoice)")
        else:
            print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
