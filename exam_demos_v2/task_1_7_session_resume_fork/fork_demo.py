"""Live demo: fork a session via ClaudeAgentOptions(fork_session=True).

Exam reference: Task 1.7. Use case: a shared baseline investigation has
established context (the codebase, the goal, the conventions). Now we want
to pursue TWO divergent strategies in parallel — each branch starts from the
same baseline but evolves independently. `fork_session=True` makes the
resumed session a fork: the parent stays untouched.

  baseline session   ───►  (findings + transcript captured)
        │
        ├── fork A: pursue strategy A (e.g. "rewrite as polling loop")
        └── fork B: pursue strategy B (e.g. "rewrite as event-driven")

Both forks start from the same context but mutate independently. The manifest
helpers in `session_manifest.py` mirror this — `fork(manifest, ...)` copies
the parent's findings into the branch without binding the two going forward.

Run (needs ANTHROPIC_API_KEY in .env):
    uv run python exam_demos_v2/task_1_7_session_resume_fork/fork_demo.py
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv

from claude_agent_sdk import ClaudeAgentOptions, query

from session_manifest import Manifest, fork

load_dotenv(dotenv_path=Path(__file__).parent.parent.parent / ".env")


BASELINE_ID = "exam-demo-task-1-7-fork-baseline"
BASELINE_MANIFEST = Path(__file__).parent / f"{BASELINE_ID}.manifest.json"


async def establish_baseline(goal: str) -> Manifest:
    options = ClaudeAgentOptions(
        system_prompt=(
            "You are doing baseline reconnaissance. Identify the relevant "
            "files and produce a 3-line summary suitable for a teammate "
            "branching off your work."
        ),
        allowed_tools=["Read", "Grep", "Glob"],
        session_id=BASELINE_ID,
        model="claude-sonnet-4-6",
    )
    print(f"\n● Baseline session — session_id={BASELINE_ID}")
    summary = ""
    async for msg in query(prompt=goal, options=options):
        if hasattr(msg, "result") and msg.result:
            summary = msg.result
    print(summary or "  (no result text)")

    m = Manifest(name=BASELINE_ID, goals=[goal])
    BASELINE_MANIFEST.write_text(m.to_json())
    return m


async def fork_branch(branch_label: str, branch_goal: str) -> None:
    options = ClaudeAgentOptions(
        system_prompt=(
            "You are exploring a divergent strategy on top of an existing "
            "baseline. The baseline transcript is rebuilt for you (forked). "
            "Do not undo baseline findings — explore the new strategy."
        ),
        allowed_tools=["Read", "Grep", "Glob"],
        # ── CONCEPT: fork ─────────────────────────────────────────────
        # resume + fork_session=True COPIES the baseline history into a
        # NEW session id instead of appending to the parent. Both branches
        # start with identical context, then evolve independently — neither
        # can contaminate the other's transcript (which is why the two
        # strategies can run concurrently below).
        # See CONCEPTS.md#session-resume-and-fork
        resume=BASELINE_ID,             # start from the baseline
        fork_session=True,              # ← fork, don't continue the parent
        model="claude-sonnet-4-6",
    )
    print(f"\n● Fork branch '{branch_label}' — "
          f"resume={BASELINE_ID!r}, fork_session=True")
    async for msg in query(prompt=branch_goal, options=options):
        if hasattr(msg, "result") and msg.result:
            print(msg.result)


async def main() -> None:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY not set — see session_manifest.py for the "
              "offline `fork(manifest, ...)` demo (no API needed).")
        return

    print("=" * 74)
    print(" Fork demo (Task 1.7)")
    print("=" * 74)

    baseline_manifest = await establish_baseline(
        "Find where this repo connects to Postgres and how the connection pool "
        "lifecycle is managed. Summarise in 3 bullet points."
    )

    # In parallel: two forks pursuing divergent strategies on the same baseline.
    await asyncio.gather(
        fork_branch(
            "polling",
            "Strategy A: redesign the connection pool to use a fixed-size pool "
            "with synchronous checkout/return semantics. Outline the changes."
        ),
        fork_branch(
            "event-driven",
            "Strategy B: redesign the connection pool to acquire lazily per "
            "task using an asyncio queue. Outline the changes."
        ),
    )

    # Mirror the live fork in the manifest layer so the audit trail matches.
    branch_a = fork(baseline_manifest,
                    new_name="polling-strategy",
                    new_goal="Fixed-size synchronous pool")
    branch_b = fork(baseline_manifest,
                    new_name="event-driven-strategy",
                    new_goal="Lazy per-task acquisition")
    print(f"\n● Manifest forks:")
    print(f"    {branch_a.name}: goals={branch_a.goals}")
    print(f"    {branch_b.name}: goals={branch_b.goals}")


if __name__ == "__main__":
    asyncio.run(main())
