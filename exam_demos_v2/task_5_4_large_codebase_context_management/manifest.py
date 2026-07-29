"""Agent-state manifest — crash recovery for long codebase sessions.

Task 5.4: when an agent's working session is long-lived (hours, multiple
restarts), losing the working state on a crash is expensive. The manifest is a
small typed snapshot of the agent's *intentional* state — what phase it's in,
what findings it has accepted, which files it touched, what subagents are
in-flight — that round-trips to disk as JSON.

Pure Python. Offline:

    uv run python exam_demos_v2/task_5_4_large_codebase_context_management/manifest.py
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path


# ── CONCEPT: fresh-with-summary beats stale-resume ────────────────────────
# Resuming a session replays old tool results that may be stale. The manifest
# is the alternative: a small typed snapshot of CONTROL state (phase, accepted
# findings, in-flight subagents) that a fresh session loads as an injected
# summary — "where was I", without the stale transcript.
# See CONCEPTS.md#session-resume-and-fork
@dataclass
class Manifest:
    session_id: str
    objective: str
    current_phase: str = "orient"
    completed_findings: list[str] = field(default_factory=list)
    in_flight_subagents: list[dict] = field(default_factory=list)
    files_touched: list[str] = field(default_factory=list)
    last_updated: str = ""

    def dump(self, path: Path) -> None:
        self.last_updated = datetime.now(timezone.utc).isoformat()
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "Manifest":
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(**data)


def main() -> None:
    print("=" * 70)
    print(" Agent-state Manifest — write, simulate crash, recover")
    print("=" * 70)

    here = Path(__file__).parent / "scratchpad"
    here.mkdir(parents=True, exist_ok=True)
    path = here / "manifest.json"

    m = Manifest(
        session_id="explore-payments-svc-01",
        objective="Find the boundary bug in refund validation; produce a fix plan.",
        current_phase="phase_3_bug_hunt",
        completed_findings=[
            "Entry point is cmd/server/main.go",
            "Refund flow traced through service/refund.go and validate/refund.go",
            "Boundary off-by-one at amount == 0 confirmed",
        ],
        in_flight_subagents=[
            {"id": "explore-ledger", "task": "trace ledger.Debit on zero amount"},
        ],
        files_touched=[
            "cmd/server/main.go",
            "internal/api/refund.go",
            "internal/service/refund.go",
            "internal/validate/refund.go",
        ],
    )
    m.dump(path)
    print(f"\nWrote manifest to {path}\n")
    print(path.read_text(encoding="utf-8"))

    print("\n--- simulate crash and reload from disk ---")
    m2 = Manifest.load(path)
    assert m2.current_phase == "phase_3_bug_hunt"
    assert len(m2.completed_findings) == 3
    assert len(m2.in_flight_subagents) == 1
    print(f"  recovered phase: {m2.current_phase}")
    print(f"  recovered findings: {len(m2.completed_findings)}")
    print(f"  recovered in-flight subagents: {len(m2.in_flight_subagents)}")
    print(f"  last_updated: {m2.last_updated}")

    print("\n--- WHY THIS IS NOT THE SAME AS THE SCRATCHPAD ---")
    print("  Scratchpad = the *findings library* (narrative, recall-by-query).")
    print("  Manifest   = the *control state* (current phase, in-flight work).")
    print("  Both are persisted, but they answer different questions: recall")
    print("  vs. resume. A crashed agent loads the manifest to know WHERE it")
    print("  was; it consults the scratchpad to remember WHAT it learned.")


if __name__ == "__main__":
    main()
