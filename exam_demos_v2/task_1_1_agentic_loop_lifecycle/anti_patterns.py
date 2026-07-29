"""Two anti-patterns for the agentic-loop exit condition, side-by-side.

This file does NOT call the API. It exhibits the BROKEN exit logic inline as
plain Python with canned assistant responses, so the reader can see exactly
how each anti-pattern misbehaves — without burning tokens.

  ANTI-PATTERN A: string-sniffing the assistant's text for "DONE" / "I'm done".
    Failure mode: the model says "I'm done double-checking the policy and now
    I'll process the refund" — the substring "I'm done" appears in the middle
    of a tool-using turn, and the loop exits BEFORE the refund tool is ever
    invoked. The user is told the agent finished, but no refund happened.

  ANTI-PATTERN B: hard iteration cap as the PRIMARY exit (e.g. "always loop 3
    times").
    Failure mode: the agent's first call is a lookup that returns an error
    (unknown order id). Round 2 the agent tries a corrected id. Round 3 is
    consumed by the lookup result — the loop exits before the refund tool can
    be called. The user gets "[stopped after 3 iterations]" with no refund.

The corrected versions are in `loop.py` — `stop_reason in {tool_use,
end_turn, ...}` decides everything.

Run:
    uv run python exam_demos_v2/task_1_1_agentic_loop_lifecycle/anti_patterns.py
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Callable


# --------------------------------------------------------------------------
# Canned assistant turns. Each entry is what a real `messages.create` would
# return; we just hand them to the loops directly so we can demonstrate the
# anti-patterns offline without an API key.
# --------------------------------------------------------------------------
@dataclass
class FakeBlock:
    type: str
    text: str | None = None
    name: str | None = None
    input: dict[str, Any] | None = None
    id: str | None = None


@dataclass
class FakeResponse:
    # ── CONCEPT: stop_reason (simulated) ──────────────────────────────────
    # Each FakeResponse mimics one real API response: content blocks plus the
    # `stop_reason` field that says WHY the model stopped. The two broken
    # loops below IGNORE this field — that is precisely their bug.
    # See CONCEPTS.md#stop_reason
    stop_reason: str
    content: list[FakeBlock]


# ── Scenario A: model uses the phrase "I'm done ..." in a non-terminal turn ──
SCENARIO_A: list[FakeResponse] = [
    FakeResponse(
        stop_reason="tool_use",
        content=[
            FakeBlock(
                type="text",
                text=(
                    "Let me look up that order. I'm done verifying the policy, "
                    "so now I'll fetch the order details."
                ),
            ),
            FakeBlock(
                type="tool_use",
                name="lookup_order",
                input={"order_id": "ORD-1001"},
                id="tu_a1",
            ),
        ],
    ),
    FakeResponse(
        stop_reason="tool_use",
        content=[
            FakeBlock(
                type="text",
                text="Eligible. Issuing the refund now.",
            ),
            FakeBlock(
                type="tool_use",
                name="process_refund",
                input={"order_id": "ORD-1001", "amount": 89.50},
                id="tu_a2",
            ),
        ],
    ),
    FakeResponse(
        stop_reason="end_turn",
        content=[
            FakeBlock(
                type="text",
                text="Refund of $89.50 issued on ORD-1001. Anything else?",
            ),
        ],
    ),
]

# ── Scenario B: a real flow that takes 4 turns to finish. ─────────────
SCENARIO_B: list[FakeResponse] = [
    FakeResponse(
        stop_reason="tool_use",
        content=[
            FakeBlock(type="text", text="Looking that up."),
            FakeBlock(
                type="tool_use", name="lookup_order",
                input={"order_id": "ORD-101"}, id="tu_b1",
            ),
        ],
    ),
    FakeResponse(
        stop_reason="tool_use",
        content=[
            FakeBlock(
                type="text",
                text="That id is wrong. Trying the canonical form.",
            ),
            FakeBlock(
                type="tool_use", name="lookup_order",
                input={"order_id": "ORD-1001"}, id="tu_b2",
            ),
        ],
    ),
    FakeResponse(
        stop_reason="tool_use",
        content=[
            FakeBlock(type="text", text="Eligible. Issuing refund."),
            FakeBlock(
                type="tool_use", name="process_refund",
                input={"order_id": "ORD-1001", "amount": 89.50}, id="tu_b3",
            ),
        ],
    ),
    FakeResponse(
        stop_reason="end_turn",
        content=[FakeBlock(type="text", text="Refund issued. Anything else?")],
    ),
]


# --------------------------------------------------------------------------
# Broken loops
# --------------------------------------------------------------------------
DONE_PATTERN = re.compile(r"\b(i'm done|i am done|done)\b", re.IGNORECASE)


# ── CONCEPT: anti-pattern — text-sniffing the exit ────────────────────
# The assistant's prose is conversation, not control flow. The API already
# reports completion via stop_reason="end_turn"; regex-matching "done" in
# the text exits mid-task whenever the phrase happens to appear inside a
# tool-using turn. See CONCEPTS.md#agentic-loop
def string_sniffing_loop(scenario: list[FakeResponse]) -> str:
    """ANTI-PATTERN A: exit when the assistant text matches 'done'/'I'm done'."""
    for i, resp in enumerate(scenario, 1):
        text = " ".join(b.text or "" for b in resp.content if b.type == "text")
        print(f"  turn {i}: text={text!r}  stop_reason={resp.stop_reason}")
        if DONE_PATTERN.search(text):
            return (
                f"[BROKEN: exited at turn {i} because text contained 'done'.]\n"
                f"  Tool calls that were SKIPPED: "
                f"{_count_remaining_tools(scenario, i)}"
            )
    return "[reached end of script]"


# ── CONCEPT: anti-pattern — iteration cap as PRIMARY exit ─────────────
# Real flows have unpredictable length: error recovery adds turns. A cap is
# a safety valve against a catastrophic runaway loop, never the exit
# condition — the exit is stop_reason="end_turn". See CONCEPTS.md#agentic-loop
def hard_cap_loop(scenario: list[FakeResponse], cap: int) -> str:
    """ANTI-PATTERN B: exit after `cap` iterations regardless of state."""
    for i, resp in enumerate(scenario, 1):
        used_tool = any(b.type == "tool_use" for b in resp.content)
        print(
            f"  turn {i}: stop_reason={resp.stop_reason} tool_use={used_tool}"
        )
        if i >= cap:
            return (
                f"[BROKEN: stopped after {cap} iterations.]\n"
                f"  Tool calls that were SKIPPED: "
                f"{_count_remaining_tools(scenario, i)}"
            )
    return "[reached end of script]"


def _count_remaining_tools(
    scenario: list[FakeResponse], stop_after: int
) -> list[str]:
    skipped = []
    for resp in scenario[stop_after:]:
        for b in resp.content:
            if b.type == "tool_use":
                skipped.append(f"{b.name}({json.dumps(b.input)})")
    return skipped


# --------------------------------------------------------------------------
# What the CORRECT loop would do, side by side.
# --------------------------------------------------------------------------
# ── CONCEPT: stop_reason-driven exit (the fix) ────────────────────────
# Same canned scripts, but the exit is the API's own completion signal:
# stop_reason == "end_turn". No text parsing, no counter arithmetic — the
# model says when it is done. See CONCEPTS.md#stop_reason
def correct_loop(scenario: list[FakeResponse]) -> str:
    """Drive the scenario the way `loop.py` does — by stop_reason only."""
    for i, resp in enumerate(scenario, 1):
        used_tool = any(b.type == "tool_use" for b in resp.content)
        print(
            f"  turn {i}: stop_reason={resp.stop_reason} tool_use={used_tool}"
        )
        if resp.stop_reason == "end_turn":
            return f"[OK: completed at turn {i} on stop_reason=end_turn]"
        # else: keep looping (would send tool_results in a real run)
    return "[scenario exhausted — would normally never happen]"


def main() -> None:
    print("=" * 74)
    print(" Agentic-loop anti-patterns — OFFLINE")
    print("=" * 74)

    print("\n● ANTI-PATTERN A: string-sniffing the assistant text for 'done'")
    print("  Model says \"I'm done verifying the policy ...\" mid-turn → loop exits early.")
    print("  Trace:")
    print(string_sniffing_loop(SCENARIO_A))

    print("\n  Compare — same script, CORRECT stop_reason loop:")
    print(correct_loop(SCENARIO_A))

    print("\n● ANTI-PATTERN B: hard iteration cap as the PRIMARY exit (cap=3)")
    print("  Real flows need ≥4 turns when recovery is involved.")
    print("  Trace:")
    print(hard_cap_loop(SCENARIO_B, cap=3))

    print("\n  Compare — same script, CORRECT stop_reason loop:")
    print(correct_loop(SCENARIO_B))


if __name__ == "__main__":
    main()
