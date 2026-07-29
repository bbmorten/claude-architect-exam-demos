"""tool_choice modes: "auto" vs. "any" vs. forced — same prompt, same tools.

Demonstrates the three values of the Messages API `tool_choice` parameter:

  • {"type": "auto"}                 — model MAY use a tool or just answer.
  • {"type": "any"}                  — model MUST use SOME tool (good for
                                        routing tasks where prose is wrong).
  • {"type": "tool", "name": "X"}    — model is FORCED to call exactly X
                                        (good for pinned extraction / JSON-
                                        through-a-tool).

The script runs in two modes:

  --offline   (default if ANTHROPIC_API_KEY is not set or `anthropic` is
              not importable). A fake LLM returns canned responses that
              illustrate the three behaviours deterministically.
  --live      Calls the real Anthropic API.

Run:
    # Offline — no API key needed.
    uv run python exam_demos_v2/task_2_3_tool_distribution_and_choice/tool_choice_modes.py

    # Live — uses the Anthropic API.
    uv run python exam_demos_v2/task_2_3_tool_distribution_and_choice/tool_choice_modes.py --live
"""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent.parent.parent / ".env")


# A tiny synthesizer tool surface — same idea as `tool_inventory.SCOPED_INVENTORY`
# for the synthesizer subagent, ported to the raw Anthropic SDK schema.
# ── CONCEPT: tool ──────────────────────────────────────────────────────────
# These dicts are the literal `tools=[...]` payload of a Messages API call:
# name + description + input_schema (JSON Schema) is ALL the model sees
# about a tool. Note how tightly `verify_fact`'s description is scoped
# ("ONE claim … ONE named source") — that specificity is what makes it easy
# to select correctly. See CONCEPTS.md#tool
TOOLS: list[dict[str, Any]] = [
    {
        "name": "verify_fact",
        "description": (
            "Check whether ONE claim is supported by ONE named source. "
            "Returns {supported: bool, evidence_excerpt: str}."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "claim": {"type": "string"},
                "source_id": {"type": "string"},
            },
            "required": ["claim", "source_id"],
        },
    },
    {
        "name": "summarize_chunk",
        "description": "Summarize a single chunk of source material.",
        "input_schema": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    },
]

PROMPT = (
    "We have source `src-42` (a 2023 industry report). One of our draft "
    "report's claims is: 'Solar capacity grew 40% in 2023'. Decide whether "
    "this claim is supported."
)


# ── Offline fake LLM ───────────────────────────────────────────────────────
@dataclass
class _FakeBlock:
    type: str
    name: str | None = None
    input: dict[str, Any] | None = None
    text: str | None = None


@dataclass
class _FakeResponse:
    content: list[_FakeBlock]
    stop_reason: str


def _fake_call(tool_choice: dict[str, Any]) -> _FakeResponse:
    """Deterministic stub that mirrors what an LLM would do per tool_choice."""
    # ── CONCEPT: tool_choice ───────────────────────────────────────────────
    # tool_choice controls WHETHER and WHICH tool the model may call:
    #   "auto" → model decides (may answer in prose)     — the default
    #   "any"  → model MUST call some tool (its choice)
    #   "tool" → model MUST call the named tool
    # This stub branches on it exactly the way the real model's behavior
    # changes. See CONCEPTS.md#tool_choice
    ttype = tool_choice.get("type")
    if ttype == "auto":
        # With 'auto' the model often answers in prose if it thinks it knows
        # the answer — and a synthesizer subagent SHOULD use verify_fact for
        # any claim before publishing. This is the failure mode 'any' fixes.
        # ── CONCEPT: stop_reason ───────────────────────────────────────────
        # The fake mirrors the real API shape: a prose answer ends the turn
        # (stop_reason="end_turn"); a tool call below stops with "tool_use",
        # telling the caller "run my tools and continue the loop".
        # See CONCEPTS.md#stop_reason
        return _FakeResponse(
            content=[_FakeBlock(
                type="text",
                text=("That sounds right — I'll mark the claim as supported."),
            )],
            stop_reason="end_turn",
        )
    if ttype == "any":
        # 'any' forces the model to pick SOME tool. The right one to pick
        # for a claim-verification step is verify_fact.
        return _FakeResponse(
            content=[_FakeBlock(
                type="tool_use",
                name="verify_fact",
                input={"claim": "Solar capacity grew 40% in 2023",
                       "source_id": "src-42"},
            )],
            stop_reason="tool_use",
        )
    if ttype == "tool":
        # Forced to a specific tool. The model honors the pin even when
        # another tool might be defensible.
        forced = tool_choice["name"]
        if forced == "verify_fact":
            return _FakeResponse(
                content=[_FakeBlock(
                    type="tool_use",
                    name="verify_fact",
                    input={"claim": "Solar capacity grew 40% in 2023",
                           "source_id": "src-42"},
                )],
                stop_reason="tool_use",
            )
        return _FakeResponse(
            content=[_FakeBlock(
                type="tool_use",
                name=forced,
                input={"text": "Solar capacity grew 40% in 2023."},
            )],
            stop_reason="tool_use",
        )
    raise ValueError(f"unknown tool_choice: {tool_choice}")


# ── Live caller ────────────────────────────────────────────────────────────
def _live_call(tool_choice: dict[str, Any]):
    from anthropic import Anthropic
    client = Anthropic()
    return client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=512,
        tools=TOOLS,
        tool_choice=tool_choice,
        messages=[{"role": "user", "content": PROMPT}],
    )


# ── Reporter ───────────────────────────────────────────────────────────────
def _describe(resp) -> str:
    """Render either a real or fake response in the same shape."""
    parts = []
    for block in resp.content:
        btype = getattr(block, "type", None)
        if btype == "tool_use":
            parts.append(f"tool_use name={block.name!r} input={block.input}")
        elif btype == "text":
            parts.append(f"text «{(block.text or '').strip()}»")
        else:
            parts.append(f"<{btype}>")
    return f"stop_reason={getattr(resp, 'stop_reason', '?')} | " + " | ".join(parts)


def _run(label: str, tool_choice: dict[str, Any], live: bool) -> None:
    print(f"\n── tool_choice={tool_choice}  ({label}) ──")
    resp = _live_call(tool_choice) if live else _fake_call(tool_choice)
    print("  " + _describe(resp))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true",
                    help="Hit the Anthropic API (requires ANTHROPIC_API_KEY).")
    args = ap.parse_args()

    live = args.live
    if live and not os.getenv("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY not set; refusing to run --live.", file=sys.stderr)
        return 2

    print("=" * 74)
    print(f" tool_choice modes — {'LIVE' if live else 'OFFLINE (fake LLM)'}")
    print("=" * 74)
    print(f"\nPROMPT: {PROMPT}\nTOOLS: {[t['name'] for t in TOOLS]}")

    _run("model may or may not call a tool — prose escapes are allowed",
         {"type": "auto"}, live)
    _run("model MUST call SOME tool — best for routing/verification steps",
         {"type": "any"}, live)
    _run("model MUST call THIS tool — pinned for deterministic shape",
         {"type": "tool", "name": "verify_fact"}, live)

    print("\n" + "=" * 74)
    print(
        " Takeaway: 'auto' is the only mode that lets a synthesizer skip a\n"
        " verification step it should not skip. For high-stakes routing,\n"
        " prefer 'any' or pin a specific tool."
    )
    print("=" * 74)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
