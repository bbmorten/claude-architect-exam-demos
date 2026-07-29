"""Live hub-and-spoke coordinator — Claude Agent SDK.

Exam reference: Task 1.2 / exam Q7. The coordinator owns the objective,
explicitly enumerates the creative-industries taxonomy in its system prompt
(so the model can't take the Q7 visual-arts-only shortcut), and delegates one
sub-question per sector to the `searcher` + `analyzer` subagents. Only the
`synthesizer` composes the final cross-sector report.

Run (needs ANTHROPIC_API_KEY in .env):
    uv run python exam_demos_v2/task_1_2_coordinator_subagent_research/coordinator.py
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from dotenv import load_dotenv

from claude_agent_sdk import ClaudeAgentOptions, query

from subagents import ANALYZER, SEARCHER, SYNTHESIZER

load_dotenv(dotenv_path=Path(__file__).parent.parent.parent / ".env")

COORDINATOR_MODEL = "claude-opus-4-7"

# ── CONCEPT: hub-and-spoke coordinator ────────────────────────────────
# The coordinator's contract is DECOMPOSE, DELEGATE, SYNTHESIZE — never do
# the work itself. The system prompt hard-codes the taxonomy so the model
# cannot take the Q7 shortcut, and instructs it to emit multiple Agent
# tool_use blocks in ONE assistant turn — which is what makes the searchers
# run concurrently. See CONCEPTS.md#subagent and #the-task-tool-and-context-isolation
COORDINATOR_PROMPT = (
    "You are a research coordinator. You DECOMPOSE, DELEGATE, and SYNTHESIZE — "
    "you do NOT do the research yourself.\n\n"
    "The user is asking about the creative industries. The creative industries "
    "is NOT a single sector. The taxonomy you MUST cover end-to-end is:\n"
    "  1. visual arts (painting, sculpture, photography, illustration)\n"
    "  2. music (recording, performance, songwriting)\n"
    "  3. writing (publishing, journalism, screenwriting)\n"
    "  4. film, television, and streaming media\n"
    "  5. performing arts (theatre, dance, live performance)\n"
    "  6. design (graphic, fashion, industrial, UX)\n\n"
    "Process:\n"
    "  STEP 1 — Spawn ONE `searcher` subagent per sector above (you may emit "
    "multiple Agent tool_use blocks in a single assistant turn so the SDK can "
    "dispatch them in parallel). Each subagent gets its sector and the topic, "
    "and ONLY its sector — never lump sectors together.\n"
    "  STEP 2 — Send each searcher's output to an `analyzer` for that sector.\n"
    "  STEP 3 — Hand the full set of analyzed bundles to ONE `synthesizer` "
    "subagent. The synthesizer is the only agent allowed to write the final "
    "cross-sector report.\n\n"
    "Before you produce the final answer, verify your output has ONE BULLET PER "
    "SECTOR — six bullets. If any sector is missing, you have made the Q7 "
    "error and must dispatch the missing searcher(s). Never silently drop a "
    "sector; if a searcher returned nothing, the bullet must say 'no findings'."
)


GOAL = (
    "How is generative AI affecting the creative industries? "
    "Cover the full breadth — not just visual arts."
)


async def run() -> str:
    options = ClaudeAgentOptions(
        system_prompt=COORDINATOR_PROMPT,
        # ── CONCEPT: the Task/Agent tool ──────────────────────────────
        # Subagents are spawned via the built-in delegation tool — the
        # coordinator's allowed_tools MUST include it or it cannot delegate
        # at all. Making it the ONLY allowed tool mechanically enforces
        # "delegate, don't do". See CONCEPTS.md#the-task-tool-and-context-isolation
        allowed_tools=["Agent"],  # delegation only
        agents={
            "searcher": SEARCHER,
            "analyzer": ANALYZER,
            "synthesizer": SYNTHESIZER,
        },
        model=COORDINATOR_MODEL,
    )

    print(f"GOAL:\n  {GOAL}\n")
    print("──── streaming events ────")
    final = ""
    async for message in query(prompt=GOAL, options=options):
        if hasattr(message, "content") and message.content:
            # ── CONCEPT: parallel Task calls in one turn ──────────────
            # Each assistant message may carry SEVERAL Agent tool_use
            # blocks. Blocks emitted together in one turn are dispatched
            # concurrently by the SDK; spread across turns they run one at
            # a time. See CONCEPTS.md#turn
            for block in message.content:
                if getattr(block, "type", None) == "tool_use" and block.name in (
                    "Agent", "Task",
                ):
                    sa = block.input.get("subagent_type", "?")
                    desc = block.input.get("description", "")[:80]
                    print(f"  → delegate to {sa}: {desc}")
        if hasattr(message, "result"):
            final = message.result
    return final


if __name__ == "__main__":
    print("=" * 74)
    print(" Hub-and-spoke research coordinator (Task 1.2)")
    print("=" * 74 + "\n")
    answer = asyncio.run(run())
    print("\n══ FINAL REPORT ══\n")
    print(answer)
