"""When to spawn an Explore subagent vs. handle inline — decision rules.

Task 5.4: a large-codebase session has 3 modes of doing discovery work:

  A. Inline tool call (Read / Grep / Glob in the parent's own context)
  B. Spawn an Explore subagent (forked context, returns a summary)
  C. Spawn a Plan subagent (read-only, ordered plan, never executes)

The choice matters: option A pollutes the parent's context with verbose
search output that has no later value (file paths returned by Grep, line
matches, etc.). Option B isolates that noise. But B has overhead — a new
session, prompt setup, summary roundtrip — that doesn't pay off for a
3-line grep.

This module is offline: it exposes a `recommend(task) -> Recommendation`
that runs against fixture tasks.

    uv run python exam_demos_v2/task_5_4_large_codebase_context_management/delegation_pattern.py
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

# ── CONCEPT: subagent context isolation ───────────────────────────────────
# A subagent starts with a FRESH context window and returns only a summary to
# the parent. Delegating a verbose multi-file trace means 400 lines of Grep
# noise land in the subagent's window and a 5-line conclusion lands in the
# parent's. See CONCEPTS.md#subagent
Mode = Literal["inline", "explore_subagent", "plan_subagent"]


@dataclass(frozen=True)
class Task:
    description: str
    expected_output_lines: int           # rough estimate
    multi_step: bool                     # does this need intermediate state?
    decision_required_after: bool        # do we need to act on the output?
    plain_grep: bool                     # is this literally one grep?


@dataclass(frozen=True)
class Recommendation:
    mode: Mode
    rationale: str


def recommend(t: Task) -> Recommendation:
    # Rule 1: plain-grep tasks stay inline — the overhead of a subagent
    # spawn far exceeds the cost of a few lines of grep output.
    if t.plain_grep and t.expected_output_lines <= 50:
        return Recommendation("inline", "single grep, output fits trivially in context")

    # Rule 2: multi-step traces with verbose intermediate output → Explore.
    # The parent only needs the conclusion, not the trace.
    if t.multi_step and t.expected_output_lines > 200:
        return Recommendation(
            "explore_subagent",
            "multi-step trace with high output volume — isolate in subagent context, return summary",
        )

    # ── CONCEPT: tool restriction is the safety boundary ──────────────────
    # The Plan subagent's value is what it CANNOT do: a read-only tool list
    # means the planning pass can never mutate the repo while it weighs
    # options. See CONCEPTS.md#subagent
    # Rule 3: open-ended discovery that produces a recommendation/strategy
    # without executing changes → Plan subagent (read-only).
    if t.decision_required_after and not t.plain_grep:
        return Recommendation(
            "plan_subagent",
            "needs an ordered plan + tradeoffs — use a planner that won't execute",
        )

    # Rule 4: anything moderate-volume goes inline by default; an Explore
    # subagent is overhead unless its output is truly verbose.
    if t.expected_output_lines <= 100:
        return Recommendation("inline", "moderate volume, no isolation benefit")

    return Recommendation("explore_subagent", "verbose output — keep parent context clean")


FIXTURES: list[tuple[Task, Mode]] = [
    (Task("Grep for 'TODO' in src/", expected_output_lines=20,
          multi_step=False, decision_required_after=False, plain_grep=True),
     "inline"),
    (Task("Trace the refund flow from HTTP handler to DB write across 8 files",
          expected_output_lines=400, multi_step=True, decision_required_after=True,
          plain_grep=False),
     "explore_subagent"),
    (Task("Glob for **/*.test.tsx to count test files",
          expected_output_lines=80, multi_step=False, decision_required_after=False,
          plain_grep=True),
     "inline"),
    (Task("Propose a migration plan from REST to GraphQL across the API layer",
          expected_output_lines=300, multi_step=True, decision_required_after=True,
          plain_grep=False),
     "explore_subagent"),
    (Task("What's the right architecture for adding caching to the search service?",
          expected_output_lines=120, multi_step=True, decision_required_after=True,
          plain_grep=False),
     "plan_subagent"),
    (Task("Show me the imports in cmd/server/main.go",
          expected_output_lines=15, multi_step=False, decision_required_after=False,
          plain_grep=False),
     "inline"),
]


def main() -> None:
    print("=" * 78)
    print(" Delegation pattern — inline vs. Explore subagent vs. Plan subagent")
    print("=" * 78)
    for t, expected in FIXTURES:
        r = recommend(t)
        ok = "OK" if r.mode == expected else "X "
        print(f"\n  [{ok}] {r.mode:<17}  expected={expected}")
        print(f"       task: {t.description}")
        print(f"       why:  {r.rationale}")

    print("\n" + "-" * 78)
    print(" Rule of thumb:")
    print("   - plain grep / glob / single-file Read → INLINE")
    print("   - verbose multi-step trace (8+ files, branches) → EXPLORE subagent")
    print("   - open-ended decision needing tradeoffs → PLAN subagent")
    print(" Each subagent spawn has a setup tax; only worth it when the verbose")
    print(" intermediate output would otherwise displace useful parent context.")


if __name__ == "__main__":
    main()
