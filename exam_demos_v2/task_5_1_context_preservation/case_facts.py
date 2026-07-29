"""Persistent case-facts block — the load-bearing context that survives summarization.

Task 5.1: a long customer-support session naturally accumulates messages, tool
outputs, and side discussion. Progressive summarization is the standard way to
keep the context window bounded — but a naive summarizer compresses *narrative*
and loses the *numerics*. Order IDs, dates, and dollar amounts are exactly the
fields the agent needs to act on later.

The fix is a **persistent case-facts block**: a small structured prefix that is
re-injected verbatim into every prompt and is therefore immune to compression.
The narrative may compress; the facts cannot.

This module is pure — no SDK imports. Run it offline to see the contrast:

    uv run python exam_demos_v2/task_5_1_context_preservation/case_facts.py
"""

from __future__ import annotations

from dataclasses import dataclass, field


# ── CONCEPT: context window ──────────────────────────────────────────────
# The context window is the model's working memory: conversation history, tool
# outputs, CLAUDE.md, system instructions. It is FINITE — a long session must
# eventually summarize or drop something. The facts below are the part of that
# budget we refuse to gamble with. See CONCEPTS.md#context-window
@dataclass
class CaseFacts:
    """Structured, never-summarized facts about an open customer case."""

    customer_id: str
    case_id: str
    order_ids: list[str] = field(default_factory=list)
    amounts_usd: dict[str, float] = field(default_factory=dict)  # e.g. {"refund_due": 89.50}
    dates: dict[str, str] = field(default_factory=dict)  # ISO YYYY-MM-DD; e.g. {"purchase": "2026-04-12"}
    customer_stated_expectations: list[str] = field(default_factory=list)

    # ── CONCEPT: message (statelessness) ──────────────────────────────────
    # The API is stateless — the full message history is resent on every
    # request, and the model knows only what that request contains. Re-
    # injecting this block verbatim each turn puts the facts in the CURRENT
    # prompt, never in a summarized past. See CONCEPTS.md#message-user--assistant
    def render_block(self) -> str:
        """The persistent prefix injected verbatim into every model call.

        The model NEVER has to recall these from earlier turns or a summary —
        they are right here, in the current prompt, on every turn.
        """
        lines = [
            "=== CASE FACTS (persistent — do not paraphrase, do not omit) ===",
            f"customer_id: {self.customer_id}",
            f"case_id:     {self.case_id}",
            f"orders:      {', '.join(self.order_ids) if self.order_ids else '(none recorded)'}",
        ]
        if self.amounts_usd:
            lines.append("amounts_usd:")
            for k, v in self.amounts_usd.items():
                lines.append(f"  - {k}: ${v:.2f}")
        if self.dates:
            lines.append("dates:")
            for k, v in self.dates.items():
                lines.append(f"  - {k}: {v}")
        if self.customer_stated_expectations:
            lines.append("customer_stated_expectations:")
            for e in self.customer_stated_expectations:
                lines.append(f"  - {e}")
        lines.append("=== END CASE FACTS ===")
        return "\n".join(lines)


# ----------------------------------------------------------------------------
# The naive progressive-summarizer (the anti-pattern, for contrast)
# ----------------------------------------------------------------------------
# ── CONCEPT: compaction (the risk being simulated) ───────────────────────
# Compaction is automatic summarization when the context window nears its
# limit. Its known failure mode: precise numerics, dates, and IDs get
# paraphrased away while the narrative survives. This function makes that
# failure deterministic so you can see it. See CONCEPTS.md#compaction
def progressive_summarize_naive(history: list[str], *, max_chars: int = 240) -> str:
    """A deliberately naive progressive summarizer.

    It compresses by keeping prose and DROPPING long token sequences, digits,
    and dates — exactly the substrings most likely to be tokenized away when a
    real LLM rewrites for brevity. Run it and watch the dollar figures and
    order IDs vanish.
    """
    import re

    text = " ".join(history)
    # Drop dollar amounts, order ids, and ISO dates — the way a careless
    # narrative-style summary tends to lose them.
    text = re.sub(r"\$\d+(?:\.\d{2})?", "[amount]", text)
    text = re.sub(r"\b(?:ORD|RMA|TXN)-\d{4,}\b", "[order]", text)
    text = re.sub(r"\b20\d{2}-\d{2}-\d{2}\b", "[date]", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_chars:
        text = text[: max_chars - 1] + "…"
    return f"[SUMMARY] {text}"


# ----------------------------------------------------------------------------
# Offline demo
# ----------------------------------------------------------------------------
def _fixture_case() -> tuple[CaseFacts, list[str]]:
    facts = CaseFacts(
        customer_id="CUST-44219",
        case_id="CASE-9012",
        order_ids=["ORD-100455", "ORD-100612"],
        amounts_usd={"original_charge": 149.99, "refund_due": 89.50, "shipping_credit": 12.00},
        dates={"purchase": "2026-04-12", "delivery_promised": "2026-04-18", "complaint": "2026-05-02"},
        customer_stated_expectations=[
            "wants partial refund, not full reversal",
            "willing to keep item if shipping refunded",
        ],
    )
    history = [
        "Customer Jamie (CUST-44219) opened CASE-9012 about late delivery of ORD-100455.",
        "Original charge was $149.99 on 2026-04-12; promised delivery 2026-04-18; arrived 2026-05-02.",
        "Agent confirmed shipping carrier delay and offered $12.00 shipping credit.",
        "Customer then mentioned a second order ORD-100612 had wrong color; agreed to keep it.",
        "Discussion of refund preferences: $89.50 partial refund preferred over full reversal.",
        "Customer reiterated: willing to keep item if shipping refunded.",
        "Some unrelated chitchat about an upcoming holiday and weather.",
        "Agent paused case to consult policy on combining shipping credit + partial refund.",
    ]
    return facts, history


def main() -> None:
    facts, history = _fixture_case()

    print("=" * 74)
    print(" Context preservation — persistent case-facts vs. naive summarizer")
    print("=" * 74)

    print("\n--- PERSISTENT CASE-FACTS BLOCK (injected on every turn) ---")
    print(facts.render_block())

    print("\n--- NAIVE PROGRESSIVE SUMMARY OF THE SAME HISTORY ---")
    print(progressive_summarize_naive(history))

    print("\n--- WHAT THE SUMMARY LOST ---")
    summary = progressive_summarize_naive(history)
    losses = []
    for token in ("149.99", "89.50", "12.00", "ORD-100455", "ORD-100612",
                  "2026-04-12", "2026-04-18", "2026-05-02"):
        if token not in summary:
            losses.append(token)
    for t in losses:
        print(f"  - missing from summary: {t}")
    print(f"  ({len(losses)} of 8 load-bearing facts lost to narrative compression)")

    print("\n--- WHY THE FACTS BLOCK SURVIVES ---")
    print("  The persistent block is re-injected verbatim on every model call.")
    print("  It is NEVER passed through the summarizer, so digits/dates/IDs")
    print("  cannot be paraphrased away. The narrative may compress; the facts")
    print("  the agent needs in order to ACT cannot.")


if __name__ == "__main__":
    main()
