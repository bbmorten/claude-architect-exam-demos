"""Live demo: resume a named session via ClaudeAgentOptions(resume=...).

Exam reference: Task 1.7. The pattern:
  1. Run a session with a stable `session_id` and capture findings into a
     local manifest file alongside.
  2. Later, resume the same session by passing `resume="<session-id>"`. The
     SDK rebuilds the conversation transcript so the model has its prior
     reasoning available without you re-pasting it.

Before continuing, the resumed session should ALWAYS run the manifest's
`stale_files_against(current_filesystem)` check from `session_manifest.py` and
decide whether to trust the prior findings or re-verify them — see the demo
output for how that gating works.

Run (needs ANTHROPIC_API_KEY in .env):
    uv run python exam_demos_v2/task_1_7_session_resume_fork/resume_demo.py
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv

from claude_agent_sdk import ClaudeAgentOptions, query

from session_manifest import Manifest

load_dotenv(dotenv_path=Path(__file__).parent.parent.parent / ".env")

SESSION_ID = "exam-demo-task-1-7-resume"
MANIFEST_PATH = Path(__file__).parent / f"{SESSION_ID}.manifest.json"


async def first_pass(goal: str) -> None:
    """First investigation. Stores transcript under SESSION_ID + writes manifest."""
    options = ClaudeAgentOptions(
        system_prompt=(
            "You are exploring an unfamiliar codebase. Record concrete file "
            "paths whenever you make a finding so the resumed session can "
            "verify them."
        ),
        allowed_tools=["Read", "Grep", "Glob"],
        # ── CONCEPT: session id ───────────────────────────────────────
        # Naming the session pins its identity: the transcript is saved
        # under this id, which is what makes it resumable later.
        # See CONCEPTS.md#session-resume-and-fork
        session_id=SESSION_ID,         # stable id → resumable
        model="claude-sonnet-4-6",
    )
    print(f"\n● First pass — session_id={SESSION_ID}")
    async for msg in query(prompt=goal, options=options):
        if hasattr(msg, "result") and msg.result:
            print("\nFINDINGS:")
            print(msg.result)

    # Save a manifest so the resumed pass can detect file staleness.
    manifest = Manifest(name=SESSION_ID, goals=[goal])
    # In a real run, the agent's findings would populate this; we record a
    # placeholder so the manifest file exists for the resume step.
    manifest.record_file_touch("README.md",
                                int(os.stat(Path(__file__).parent / "README.md").st_mtime)
                                if (Path(__file__).parent / "README.md").exists() else 0)
    MANIFEST_PATH.write_text(manifest.to_json())
    print(f"  wrote manifest → {MANIFEST_PATH}")


async def resumed_pass(follow_up: str) -> None:
    """Pick up the same session. The SDK rebuilds the prior transcript."""
    if not MANIFEST_PATH.exists():
        print(f"  ⚠ no manifest at {MANIFEST_PATH} — running first_pass first.")
        return
    m = Manifest.from_json(MANIFEST_PATH.read_text())
    current_fs = {
        p: int(os.stat(p).st_mtime) if Path(p).exists() else -1
        for p in m.files_touched
    }
    # ── CONCEPT: fresh-with-summary beats stale-resume ────────────────
    # Before trusting the rebuilt transcript, check whether its tool
    # results are still true. Small stale set → resume and re-verify those
    # files. Large / cross-cutting stale set → don't resume: start a fresh
    # session and inject a curated summary instead.
    # See CONCEPTS.md#session-resume-and-fork
    stale = m.stale_files_against(current_fs)
    print(f"\n  staleness check → stale files: {stale}")
    if stale:
        print("  → resumed session should re-verify findings on these files")

    options = ClaudeAgentOptions(
        system_prompt=(
            "You are RESUMING a prior investigation. The prior transcript is "
            "rebuilt for you. Reuse findings that are still valid; re-verify "
            "any finding tied to a file the orchestration layer has flagged "
            "as stale."
        ),
        allowed_tools=["Read", "Grep", "Glob"],
        # ── CONCEPT: resume ───────────────────────────────────────────
        # Resume reopens the SAME session id and appends: the SDK rebuilds
        # the prior transcript so the model has its own earlier reasoning
        # without us re-pasting it. Contrast fork_demo.py, which branches a
        # NEW id off the baseline. See CONCEPTS.md#session-resume-and-fork
        resume=SESSION_ID,            # ← the resume contract
        model="claude-sonnet-4-6",
    )
    print(f"\n● Resumed pass — resume='{SESSION_ID}'")
    async for msg in query(prompt=follow_up, options=options):
        if hasattr(msg, "result") and msg.result:
            print("\nFOLLOW-UP:")
            print(msg.result)


async def main() -> None:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY not set — see session_manifest.py for the "
              "offline demonstration of the manifest+staleness pattern.")
        return
    print("=" * 74)
    print(" Resume demo (Task 1.7)")
    print("=" * 74)
    await first_pass(
        "Locate where the orchestrator opens a Postgres connection in this "
        "repo. Report the file path(s) and a one-line summary."
    )
    await resumed_pass(
        "Now: what would I need to change to swap the connection pool for "
        "a single-connection mode? Reuse what you already found."
    )


if __name__ == "__main__":
    asyncio.run(main())
