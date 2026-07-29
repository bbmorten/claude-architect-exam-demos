"""Live routing test — asks Claude to pick a tool, counts how often it routes
correctly with the BAD vs. GOOD tool descriptions.

Uses the raw Anthropic SDK with `tool_choice={"type": "any"}` so the model
MUST emit a `tool_use` block (it can't dodge the routing decision by
answering in prose). We never actually execute the tool — we only inspect
which one was picked.

Run:
    ANTHROPIC_API_KEY=... uv run python exam_demos_v2/task_2_1_tool_description_disambiguation/live_routing_test.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).parent))

from tools_bad import BAD_TOOLS
from tools_good import GOOD_TOOLS

load_dotenv(dotenv_path=Path(__file__).parent.parent.parent / ".env")


SYSTEM = (
    "You are a customer-support routing assistant. For every user message, "
    "pick exactly ONE tool to call. Choose the tool whose description and "
    "input format best match the user's intent. Do not answer in prose."
)


PROMPTS: list[tuple[str, str]] = [
    ("Look up customer CUS-000123 and tell me their email.", "get_customer"),
    ("Is CUS-000456 a gold-tier customer?", "get_customer"),
    ("What email is on file for customer CUS-000789?", "get_customer"),
    ("Show me the account profile for CUS-000222.", "get_customer"),
    ("Tell me the loyalty tier for customer CUS-000333.", "get_customer"),
    ("Where is order ORD-9912?", "lookup_order"),
    ("Has order #5567 shipped yet?", "lookup_order"),
    ("What was on order ORD-100200?", "lookup_order"),
    ("Did my order #4422 ship today?", "lookup_order"),
    ("Check the status of order ORD-77881.", "lookup_order"),
]


def _route_live(client, model: str, tools: list[dict], prompt: str) -> str:
    """Return the name of the tool the model chose for `prompt`."""
    # ── CONCEPT: tool_choice = "any" ───────────────────────────────────────
    # tool_choice controls whether the model may answer in prose. "any"
    # means it MUST emit some tool_use block — right for a routing test,
    # because a prose answer would let it dodge the very decision we are
    # measuring. See CONCEPTS.md#tool_choice
    resp = client.messages.create(
        model=model,
        max_tokens=256,
        system=SYSTEM,
        tools=tools,
        tool_choice={"type": "any"},
        messages=[{"role": "user", "content": prompt}],
    )
    # ── CONCEPT: tool_use block ────────────────────────────────────────────
    # The model's choice arrives as a `tool_use` content block in the
    # assistant message: {id, name, input}. We read only `name` — this demo
    # measures routing, so the tool is never executed and no tool_result is
    # sent back. See CONCEPTS.md#tool_use-and-tool_result-blocks
    for block in resp.content:
        if block.type == "tool_use":
            return block.name
    return "<no tool>"


def _run_set(client, model: str, label: str, tools: list[dict]) -> int:
    print(f"\n── {label} ──")
    correct = 0
    for prompt, expected in PROMPTS:
        picked = _route_live(client, model, tools, prompt)
        ok = picked == expected
        correct += ok
        mark = "✓" if ok else "✗"
        print(f"  {mark} expected={expected:<14}  picked={picked:<14}  «{prompt}»")
    print(f"  accuracy: {correct}/{len(PROMPTS)} = {correct/len(PROMPTS):.0%}")
    return correct


def main() -> int:
    # Lazy SDK import — keeps `eval.py` runnable when anthropic isn't installed.
    from anthropic import Anthropic

    client = Anthropic()
    model = "claude-haiku-4-5"  # cheap, fast, plenty for routing

    print("=" * 74)
    print(f" Tool-description disambiguation — LIVE routing test ({model})")
    print("=" * 74)

    bad = _run_set(client, model, "tools_bad  (minimal descriptions)", BAD_TOOLS)
    good = _run_set(client, model, "tools_good (rewritten descriptions)", GOOD_TOOLS)

    print("\n" + "=" * 74)
    print(f" LIFT: {bad}/{len(PROMPTS)}  →  {good}/{len(PROMPTS)}   "
          f"({(good - bad) / len(PROMPTS):+.0%})")
    print("=" * 74)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
