"""Position-aware ordering — "key findings first" vs. "lost in the middle".

Task 5.1: when a prompt grows to several thousand tokens, the model's attention
to information in the *middle* of the input degrades. The same fact recalled
verbatim when placed first is hallucinated or forgotten when buried under
filler.

Mitigation: put the load-bearing facts at the TOP of the input (or the bottom —
both ends survive). Fillers like meeting notes, transcripts, and historical
context go in the middle.

This demo has two modes:
- offline (default): canned "model responses" demonstrate the effect without
  spending tokens.
- live: real raw-Anthropic-SDK calls so you can see the effect first-hand.
  Requires ANTHROPIC_API_KEY in the project .env.

    # Offline:
    uv run python exam_demos_v2/task_5_1_context_preservation/position_demo.py
    # Live:
    uv run python exam_demos_v2/task_5_1_context_preservation/position_demo.py --live
"""

from __future__ import annotations

import sys
from pathlib import Path

# ── CONCEPT: lost in the middle ──────────────────────────────────────────
# Models reliably use information at the BEGINNING and END of a long input,
# but may overlook content buried in the MIDDLE. The two prompt builders below
# hold the content constant and vary only the POSITION of this fact.
# See CONCEPTS.md#lost-in-the-middle
KEY_FACT = (
    "CRITICAL: Customer CUST-44219 has been approved for a "
    "$89.50 partial refund on order ORD-100455. Refund window closes 2026-05-31."
)

FILLER_BLOCK = (
    "Internal meeting notes: Q2 OKRs review touched on retention metrics, "
    "the rollout of the new shipping carrier integration, and an upcoming "
    "experiment to A/B test the order confirmation email layout. Action items "
    "included syncing with the data team about the late-delivery cohort and "
    "drafting an updated SLA document. Side discussion about office snacks. "
    "Reminder that the next all-hands is the second Thursday of the month. "
    "Engineering retro highlighted flakiness in two unit tests and a plan to "
    "migrate the legacy report generator off the deprecated framework. "
)


def build_key_first_prompt() -> str:
    body = KEY_FACT + "\n\n" + (FILLER_BLOCK * 20)
    return body + "\n\nQUESTION: What is the refund amount and the deadline?"


def build_key_buried_prompt() -> str:
    head = FILLER_BLOCK * 10
    tail = FILLER_BLOCK * 10
    body = head + "\n\n" + KEY_FACT + "\n\n" + tail
    return body + "\n\nQUESTION: What is the refund amount and the deadline?"


# ----------------------------------------------------------------------------
# Offline mode — canned responses that illustrate the effect.
# ----------------------------------------------------------------------------
CANNED = {
    "key_first": (
        "The refund amount is $89.50 on order ORD-100455 for customer "
        "CUST-44219, and the refund window closes on 2026-05-31."
    ),
    "key_buried": (
        "Based on the notes I can see, there is a refund being processed for a "
        "customer, but I don't have a confirmed amount or deadline in the "
        "provided context. You may want to check the case file directly."
    ),
}


def _evaluate(answer: str) -> dict[str, bool]:
    return {
        "has_amount": "89.50" in answer or "$89" in answer,
        "has_order_id": "ORD-100455" in answer,
        "has_deadline": "2026-05-31" in answer,
        "hedges": any(h in answer.lower() for h in ("don't have", "not sure", "may want", "unclear")),
    }


# ----------------------------------------------------------------------------
# Live mode — raw Anthropic SDK
# ----------------------------------------------------------------------------
# ── CONCEPT: message (a single stateless API request) ────────────────────
# One `user` message in, one `assistant` message out. The model sees ONLY what
# is in `messages` on this request — so position *within* the prompt is the
# entire experiment. See CONCEPTS.md#message-user--assistant
def _live_call(prompt: str) -> str:
    from dotenv import load_dotenv  # lazy
    from anthropic import Anthropic  # lazy

    load_dotenv(dotenv_path=Path(__file__).parent.parent.parent / ".env")
    client = Anthropic()
    resp = client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=300,
        messages=[{"role": "user", "content": prompt}],
    )
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


def main() -> None:
    live = "--live" in sys.argv
    print("=" * 74)
    print(f" Position demo — key-first vs. key-buried  ({'LIVE' if live else 'OFFLINE'})")
    print("=" * 74)

    key_first_prompt = build_key_first_prompt()
    key_buried_prompt = build_key_buried_prompt()
    print(f"  key-first prompt size:  ~{len(key_first_prompt)} chars")
    print(f"  key-buried prompt size: ~{len(key_buried_prompt)} chars")

    if live:
        a = _live_call(key_first_prompt)
        b = _live_call(key_buried_prompt)
    else:
        a = CANNED["key_first"]
        b = CANNED["key_buried"]

    for label, ans in (("KEY-FIRST", a), ("KEY-BURIED", b)):
        ev = _evaluate(ans)
        print(f"\n--- {label} ANSWER ---")
        print(f"  {ans}")
        print(f"  fact-coverage: amount={ev['has_amount']} "
              f"order_id={ev['has_order_id']} deadline={ev['has_deadline']} "
              f"hedges={ev['hedges']}")

    print("\n--- TAKEAWAY ---")
    print("  Lost-in-the-middle: the same fact recalled cleanly when placed at")
    print("  the top is hedged or hallucinated when buried under filler.")
    print("  Mitigation: put load-bearing facts at the start (or end). Use the")
    print("  persistent case-facts block (see case_facts.py) to put them there")
    print("  on EVERY turn — not just the first one.")


if __name__ == "__main__":
    main()
