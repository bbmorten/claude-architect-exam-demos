"""Live demo: a coordinator that emits 3 parallel Task tool_use blocks in ONE
assistant turn, each with an enriched, metadata-rich prompt.

Exam reference: Task 1.3. The recommended way to fan out independent subtasks
in the SDK is to let the model emit multiple `Agent`/`Task` tool_use blocks in
a single assistant turn — the SDK dispatches them concurrently. This file
shows that with three sector-scoped subagents, each receiving a fully-enriched
context block from the coordinator.

Run (needs ANTHROPIC_API_KEY in .env):
    uv run python exam_demos_v2/task_1_3_subagent_context_passing/live_parallel.py
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from dotenv import load_dotenv

from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions, query

load_dotenv(dotenv_path=Path(__file__).parent.parent.parent / ".env")


# ── CONCEPT: subagent ─────────────────────────────────────────────────
# One AgentDefinition, instantiated three times by the coordinator — each
# instance gets its OWN fresh context window and knows only what its Task
# prompt carries. The `prompt` field is the subagent's system prompt; the
# `tools` list is its security boundary. See CONCEPTS.md#subagent
SECTOR_RESEARCHER = AgentDefinition(
    description=(
        "Sector-scoped researcher. Receives a single sector + a structured "
        "context block (prior findings with attribution) and returns 3-5 new "
        "findings tagged with source URL, date, evidence type, and confidence."
    ),
    prompt=(
        "You are a sector-scoped researcher. Your input from the coordinator "
        "is an enriched context block — read it carefully:\n"
        "  - the sector you are scoped to\n"
        "  - the prior findings from other sectors (for context only — do NOT "
        "    investigate them; they belong to other researchers)\n"
        "  - the topic\n\n"
        "Return your output in the SAME enriched format the coordinator gave "
        "you, with every new finding tagged {source, date, evidence_type, "
        "confidence}. If you cannot attribute a finding, mark "
        "evidence_type='unattributed' and lower the confidence accordingly. "
        "Stay strictly within your sector — do not write claims about other "
        "sectors."
    ),
    tools=["Read", "Grep", "Glob"],
    model="sonnet",
)


# ── CONCEPT: parallel Task calls in ONE assistant turn ────────────────
# A turn is one complete assistant response; several Agent tool_use blocks
# emitted side-by-side within it are dispatched CONCURRENTLY by the SDK.
# One block per turn = serial. The prompt below asks for exactly this
# shape, and run() counts blocks-per-turn to prove it happened.
# See CONCEPTS.md#turn and #the-task-tool-and-context-isolation
COORDINATOR_PROMPT = (
    "You are a research coordinator. You have THREE sector researchers — one "
    "for music, one for film, one for design. Spawn all three IN A SINGLE "
    "ASSISTANT TURN by emitting three `Agent` tool_use blocks side-by-side. "
    "The SDK will dispatch them concurrently.\n\n"
    "Each subagent prompt MUST be an ENRICHED CONTEXT BLOCK — not a one-line "
    "summary. Include:\n"
    "  • the sector the subagent is scoped to (one and only one)\n"
    "  • the topic (verbatim)\n"
    "  • any prior findings you have — with their source URLs, dates, and "
    "    confidence — so the subagent doesn't re-derive what is already known\n"
    "  • the task: produce 3-5 new findings for THIS sector with full "
    "    {source, date, evidence_type, confidence} on each\n"
    "  • constraints: stay in-sector, mark unattributed claims, never "
    "    fabricate a URL\n\n"
    "Anti-pattern (DO NOT DO THIS): a one-sentence prompt like 'investigate "
    "music'. Subagents do not inherit your context, so a naked prompt forces "
    "them to start from zero and they will lose every citation you already "
    "have.\n\n"
    "After all three return, write a final report with ONE paragraph per "
    "sector that preserves attribution back to the original sources."
)


GOAL = (
    "Investigate how generative AI is affecting three creative-industry "
    "sectors: music, film, and design. We already know from prior research "
    "that AI mastering tools cut indie post-production time by ~40% (source: "
    "https://example.org/audioeng/q2-2024-survey, 2024-07). Get me a final "
    "report with one paragraph per sector and citations."
)


async def run() -> str:
    options = ClaudeAgentOptions(
        system_prompt=COORDINATOR_PROMPT,
        allowed_tools=["Agent"],
        agents={"researcher": SECTOR_RESEARCHER},
        model="claude-opus-4-7",
    )

    parallel_in_one_turn = 0
    final = ""
    print(f"GOAL:\n  {GOAL}\n")
    print("──── streaming events ────")
    async for message in query(prompt=GOAL, options=options):
        if hasattr(message, "content") and message.content:
            # ── CONCEPT: turn (observed) ──────────────────────────────
            # Counting Agent blocks per assistant message is how you VERIFY
            # the fan-out is parallel: 3 blocks in one message = 3 subagents
            # dispatched concurrently. See CONCEPTS.md#turn
            agent_blocks_this_turn = [
                b for b in message.content
                if getattr(b, "type", None) == "tool_use"
                and b.name in ("Agent", "Task")
            ]
            if len(agent_blocks_this_turn) > 1:
                parallel_in_one_turn = max(
                    parallel_in_one_turn, len(agent_blocks_this_turn)
                )
                print(
                    f"  ⚡ {len(agent_blocks_this_turn)} Agent calls dispatched "
                    "IN ONE TURN (the SDK fans them out concurrently)"
                )
            for b in agent_blocks_this_turn:
                sa = b.input.get("subagent_type", "?")
                desc = b.input.get("description", "")[:90]
                print(f"     → {sa}: {desc}")
        if hasattr(message, "result"):
            final = message.result

    print(
        f"\n  max parallel Agent calls observed in one turn: "
        f"{parallel_in_one_turn} (should be 3)"
    )
    return final


if __name__ == "__main__":
    print("=" * 74)
    print(" Subagent context passing — parallel Task fan-out (Task 1.3)")
    print("=" * 74 + "\n")
    answer = asyncio.run(run())
    print("\n══ FINAL REPORT ══\n")
    print(answer)
