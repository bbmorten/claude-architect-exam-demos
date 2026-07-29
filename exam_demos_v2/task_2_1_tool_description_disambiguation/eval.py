"""Offline routing eval — runs WITHOUT an API key.

A labeled fixture of 10 user prompts maps each prompt to the correct tool
name (`get_customer` vs. `lookup_order`). For each tool description set
(bad / good) we run a deterministic keyword-overlap scorer that mimics how
a routing model picks: which tool description's words and example queries
overlap most with the user's prompt?

The keyword scorer is intentionally crude — its job is to demonstrate the
LIFT a richer description gives, not to replace the model. With
`tools_bad.py` both descriptions look almost identical, so the scorer
guesses with low accuracy. With `tools_good.py` the input-format rules and
example queries embedded in the descriptions push it to high accuracy on
the same fixture.

Run:
    uv run python exam_demos_v2/task_2_1_tool_description_disambiguation/eval.py
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from tools_bad import BAD_TOOLS
from tools_good import GOOD_TOOLS


@dataclass(frozen=True)
class Case:
    prompt: str
    expected: str  # "get_customer" or "lookup_order"


FIXTURE: list[Case] = [
    # The exam-Q2 trap: the prompt mentions "look up" AND "customer", and the
    # bad descriptions have no input format to break the tie.
    Case("Look up customer CUS-000123 and tell me their email.", "get_customer"),
    Case("Look up the gold-tier status for customer CUS-000456.", "get_customer"),
    Case("Look up the email on file for customer CUS-000789.", "get_customer"),
    Case("Show me the account profile for CUS-000222.", "get_customer"),
    Case("Tell me the loyalty tier for customer CUS-000333.", "get_customer"),
    # The reverse trap: prompt mentions "customer" but is about a specific order.
    Case("My customer ordered something — where is order ORD-9912?", "lookup_order"),
    Case("Has order #5567 shipped yet for this customer?", "lookup_order"),
    Case("What was on order ORD-100200?", "lookup_order"),
    Case("Did my order #4422 ship today?", "lookup_order"),
    Case("Check the status of order ORD-77881.", "lookup_order"),
]


_WORD_RE = re.compile(r"ORD-\d+|CUS-\d+|\#\d+|[A-Za-z_]+")
_STOP = {"the", "a", "an", "is", "are", "to", "for", "on", "of", "and",
         "or", "in", "i", "my", "me", "do", "does", "did", "be", "this",
         "that", "what", "which", "use", "tool", "when", "not", "with",
         "by", "it", "you", "they", "we", "from", "their", "tell", "show",
         "get", "look", "lookup"}


def _tokens(text: str) -> set[str]:
    return {t.lower() for t in _WORD_RE.findall(text) if t.lower() not in _STOP and len(t) > 1}


def _split_description(description: str) -> tuple[str, str]:
    """Crude split: the part of a description that lists POSITIVE example queries
    (the routes-here section) versus the part that lists NEGATIVE ones.

    A real LLM router weights "this routes here" examples positively and
    "this does NOT route here" examples negatively; a naive bag-of-words
    scorer that ignores polarity overcounts the negative examples and
    misroutes. We model that polarity here.
    """
    lower = description.lower()
    # The phrase that delimits negative examples in tools_good.
    delimiter_markers = (
        "do not use this tool",
        "example queries that do not route here",
    )
    cut = len(description)
    for m in delimiter_markers:
        i = lower.find(m)
        if i != -1 and i < cut:
            cut = i
    return description[:cut], description[cut:]


# ── CONCEPT: tool description → routing ───────────────────────────────────
# At selection time the model sees the WHOLE tool list — every name,
# description, and schema — in its context, and picks by how well each
# description matches the prompt. This keyword-overlap scorer is a crude,
# deterministic stand-in for that comparison: it lets the demo run offline
# while preserving the structural point that the description is the only
# signal a router has. See CONCEPTS.md#tool-description
def _route(prompt: str, tools: list[dict]) -> str:
    """Pick the tool whose POSITIVE description tokens overlap most with the prompt.

    NEGATIVE example tokens (the "DO NOT USE THIS TOOL when…" section) are
    subtracted — they tell the router that the words appearing there
    indicate the OTHER tool. Ties favor the first tool, mirroring a router
    that is forced to pick when descriptions are equally vague.
    """
    p_tokens = _tokens(prompt)
    best_name, best_score = tools[0]["name"], -10**9
    for tool in tools:
        pos_text, neg_text = _split_description(tool["description"])
        pos_tokens = _tokens(tool["name"]) | _tokens(pos_text)
        neg_tokens = _tokens(neg_text)
        score = len(p_tokens & pos_tokens) - len(p_tokens & neg_tokens)
        if score > best_score:
            best_name, best_score = tool["name"], score
    return best_name


def _evaluate(label: str, tools: list[dict]) -> tuple[int, int]:
    print(f"\n── {label} ──")
    correct = 0
    for case in FIXTURE:
        picked = _route(case.prompt, tools)
        ok = picked == case.expected
        correct += ok
        mark = "✓" if ok else "✗"
        print(f"  {mark} expected={case.expected:<14}  picked={picked:<14}  «{case.prompt}»")
    print(f"  accuracy: {correct}/{len(FIXTURE)} = {correct/len(FIXTURE):.0%}")
    return correct, len(FIXTURE)


def main() -> int:
    print("=" * 74)
    print(" Tool-description disambiguation — OFFLINE keyword-overlap routing eval")
    print("=" * 74)
    bad_correct, total = _evaluate("tools_bad  (minimal descriptions)", BAD_TOOLS)
    good_correct, _ = _evaluate("tools_good (rewritten descriptions)", GOOD_TOOLS)

    print("\n" + "=" * 74)
    print(f" LIFT: {bad_correct}/{total}  →  {good_correct}/{total}   "
          f"({(good_correct - bad_correct) / total:+.0%})")
    print("=" * 74)
    print(
        "\nThe keyword-overlap scorer is a crude stand-in for an LLM router. The\n"
        "point is structural: with vague descriptions, BOTH tools look equally\n"
        "applicable to half the prompts, so the router degrades to a coin flip.\n"
        "With the rewritten descriptions, the embedded INPUT FORMAT rules and\n"
        "example queries put unique tokens (CUS-, ORD-, '#', 'profile', 'shipped',\n"
        "'tier') next to the right tool — and routing becomes deterministic."
    )
    # Exit non-zero if the good descriptions did NOT improve accuracy.
    return 0 if good_correct > bad_correct else 1


if __name__ == "__main__":
    raise SystemExit(main())
