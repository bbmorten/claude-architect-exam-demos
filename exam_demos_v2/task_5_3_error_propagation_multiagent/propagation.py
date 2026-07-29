"""Multi-agent error propagation — local recovery vs. escalation.

Task 5.3 (exam Q8 scenario): a research subagent's web-search tool times out.
Three propagation modes are wrong, one is right:

  WRONG: silently retry forever — coordinator never learns, latency explodes.
  WRONG: bubble the raw exception up — coordinator can't tell transient from
         permanent, can't decide whether to proceed with partial results.
  WRONG: swallow the error and return empty results — coordinator can't tell
         "we searched and found nothing" from "we couldn't search at all".
  RIGHT: subagent retries transient errors locally, escalates with a
         structured payload (failure_type, attempted_query, partial_results,
         alternatives) when it can't fix things itself. Coordinator then
         picks between proceed-with-partial-results and fail-fast based on
         what's in the payload.

This module is pure (no SDK imports). The canned tool outcomes drive five
end-to-end propagation traces. Run offline:

    uv run python exam_demos_v2/task_5_3_error_propagation_multiagent/propagation.py
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Literal


# ── CONCEPT: structured tool errors ──────────────────────────────────────
# The failure category is the routing key for recovery: transient (retry may
# help) vs. validation / business / permission (retry never helps). "empty" is
# NOT an error — it marks a successful search with zero matches, kept distinct
# so it is never retried or escalated.
# See CONCEPTS.md#structured-tool-errors-and-iserror
FailureType = Literal["transient", "validation", "business", "permission", "empty"]


# ----------------------------------------------------------------------------
# Subagent-level outcomes (what a single tool call returned)
# ----------------------------------------------------------------------------
# ── CONCEPT: access failure vs. valid empty result ────────────────────────
# ok=True + failure_type="empty" means "the search RAN and found nothing" — a
# success the coordinator should report as 'no matches'. ok=False means the
# search never completed. Exam Q8 hinges on keeping these apart.
# See CONCEPTS.md#tool_use-and-tool_result-blocks
@dataclass(frozen=True)
class ToolResult:
    ok: bool
    failure_type: FailureType | None = None
    data: Any = None
    description: str = ""


# ── CONCEPT: escalation payload (the handoff contract) ───────────────────
# What crosses the subagent → coordinator boundary is a tight structured
# payload, not a raw exception and not the transcript. `attempts` stops the
# coordinator from redoing retries already done; `partial_results` stops it
# from discarding work that succeeded. See CONCEPTS.md#escalation-and-handoff
@dataclass(frozen=True)
class EscalationPayload:
    """What the subagent hands UP to the coordinator when it can't resolve
    something locally. This is the propagation contract."""

    failure_type: FailureType
    attempted_query: str
    attempts: list[dict[str, Any]] = field(default_factory=list)
    partial_results: list[Any] = field(default_factory=list)
    alternatives_suggested: list[str] = field(default_factory=list)
    description: str = ""

    def render(self) -> str:
        lines = [
            f"failure_type:     {self.failure_type}",
            f"attempted_query:  {self.attempted_query!r}",
            f"attempts:         {len(self.attempts)}",
            f"partial_results:  {len(self.partial_results)} item(s)",
            f"alternatives:     {self.alternatives_suggested or '(none)'}",
            f"description:      {self.description}",
        ]
        return "\n      ".join(lines)


# ----------------------------------------------------------------------------
# Subagent: retries transient locally; escalates with structured payload.
# ----------------------------------------------------------------------------
# ── CONCEPT: subagent local recovery ──────────────────────────────────────
# A subagent runs in its own context window, so its retry noise stays there —
# the coordinator never sees three failed attempts, only the outcome.
# Transient errors are retried locally (bounded), and ONLY what the subagent
# cannot fix crosses up to the coordinator. See CONCEPTS.md#subagent
def run_subagent(
    query: str,
    tool: Callable[[int], ToolResult],
    *,
    max_attempts: int = 3,
) -> ToolResult | EscalationPayload:
    """Run one search subagent. Transient errors get retried locally; anything
    else is escalated with the full structured payload."""
    attempts: list[dict[str, Any]] = []
    partial: list[Any] = []
    for n in range(1, max_attempts + 1):
        r = tool(n)
        attempts.append({"attempt": n, "ok": r.ok, "type": r.failure_type, "note": r.description})
        if r.ok:
            # success or empty — coordinator handles distinction by data presence
            return r
        if r.failure_type == "transient":
            if n < max_attempts:
                continue
            return EscalationPayload(
                failure_type="transient",
                attempted_query=query,
                attempts=attempts,
                partial_results=partial,
                alternatives_suggested=["broaden the query", "switch search backend"],
                description=f"transient error persisted across {max_attempts} attempts: {r.description}",
            )
        # non-transient — never retry
        return EscalationPayload(
            failure_type=r.failure_type or "validation",
            attempted_query=query,
            attempts=attempts,
            partial_results=partial,
            alternatives_suggested=[],
            description=r.description,
        )
    raise RuntimeError("unreachable")


# ----------------------------------------------------------------------------
# Coordinator: decides proceed-with-partial vs. fail-fast vs. report-empty
# ----------------------------------------------------------------------------
class CoordinatorAction(str, Enum):
    PROCEED_WITH_FULL = "proceed_with_full"
    PROCEED_WITH_PARTIAL = "proceed_with_partial"
    REPORT_EMPTY = "report_empty"
    FAIL_FAST = "fail_fast"


@dataclass(frozen=True)
class CoordinatorDecision:
    action: CoordinatorAction
    reason: str


# ── CONCEPT: routing on the typed payload ─────────────────────────────────
# The coordinator never re-parses prose. failure_type + sibling success is
# enough to pick between four actions — including proceed-with-partial, which
# is only safe because the payload says exactly what is missing.
# See CONCEPTS.md#structured-tool-errors-and-iserror
def coordinator_decide(
    subagent_outcome: ToolResult | EscalationPayload,
    *,
    other_subagents_succeeded: int,
) -> CoordinatorDecision:
    """Synthesis-time policy. Reads the structured payload and decides what
    the coordinator does next."""
    if isinstance(subagent_outcome, ToolResult):
        if subagent_outcome.failure_type == "empty":
            return CoordinatorDecision(
                CoordinatorAction.REPORT_EMPTY,
                "subagent searched successfully and found nothing — report 'no matches', do not retry",
            )
        return CoordinatorDecision(
            CoordinatorAction.PROCEED_WITH_FULL,
            "subagent returned results — synthesize as normal",
        )

    p: EscalationPayload = subagent_outcome
    if p.failure_type in ("validation", "permission"):
        return CoordinatorDecision(
            CoordinatorAction.FAIL_FAST,
            f"{p.failure_type} is non-recoverable at coordinator level — surface it",
        )
    if p.failure_type == "business":
        return CoordinatorDecision(
            CoordinatorAction.FAIL_FAST,
            "business rule blocks this subtopic — relay reason, do not improvise",
        )
    if p.failure_type == "transient":
        if other_subagents_succeeded > 0:
            return CoordinatorDecision(
                CoordinatorAction.PROCEED_WITH_PARTIAL,
                f"{other_subagents_succeeded} sibling subagent(s) returned data — "
                "synthesize with explicit gap-disclosure for this subtopic",
            )
        return CoordinatorDecision(
            CoordinatorAction.FAIL_FAST,
            "no sibling data either — cannot synthesize, fail fast with attempt log",
        )
    return CoordinatorDecision(CoordinatorAction.FAIL_FAST, "unknown failure type")


# ----------------------------------------------------------------------------
# Canned tool factories — deterministic stand-ins for a flaky search tool
# ----------------------------------------------------------------------------
def transient_recovers_on_attempt(success_at: int) -> Callable[[int], ToolResult]:
    def t(n: int) -> ToolResult:
        if n < success_at:
            return ToolResult(False, "transient", description=f"search backend 503 (attempt {n})")
        return ToolResult(True, data=[{"title": "A", "url": "https://a"}, {"title": "B", "url": "https://b"}])
    return t


def transient_never_recovers() -> Callable[[int], ToolResult]:
    return lambda n: ToolResult(False, "transient", description=f"search backend timeout (attempt {n})")


def empty_result() -> Callable[[int], ToolResult]:
    return lambda n: ToolResult(True, "empty", data=[], description="0 results")


def validation_error() -> Callable[[int], ToolResult]:
    return lambda n: ToolResult(False, "validation", description="query string too short")


def permission_error() -> Callable[[int], ToolResult]:
    return lambda n: ToolResult(False, "permission", description="search backend requires premium tier")


# ----------------------------------------------------------------------------
# Scenario harness
# ----------------------------------------------------------------------------
@dataclass(frozen=True)
class Scenario:
    label: str
    query: str
    tool_factory: Callable[[], Callable[[int], ToolResult]]
    other_subagents_succeeded: int


SCENARIOS: list[Scenario] = [
    Scenario("transient recovers on attempt 3 (subagent absorbs)",
             "creative industries policy in Brazil", lambda: transient_recovers_on_attempt(3),
             other_subagents_succeeded=2),
    Scenario("transient exhausted, siblings succeeded → proceed with partial",
             "creative industries policy in Vanuatu", lambda: transient_never_recovers(),
             other_subagents_succeeded=2),
    Scenario("transient exhausted, NO siblings → fail-fast",
             "creative industries policy in Vanuatu", lambda: transient_never_recovers(),
             other_subagents_succeeded=0),
    Scenario("valid empty result — NOT an error; report 'no matches'",
             "lego policy in Antarctica", lambda: empty_result(),
             other_subagents_succeeded=2),
    Scenario("validation error — fail-fast, do not retry",
             "a", lambda: validation_error(),
             other_subagents_succeeded=2),
    Scenario("permission error — fail-fast, do not retry",
             "premium-tier-only corpus", lambda: permission_error(),
             other_subagents_succeeded=2),
]


def main() -> None:
    print("=" * 78)
    print(" Multi-agent error propagation — subagent local-retry → coordinator decision")
    print("=" * 78)
    for s in SCENARIOS:
        print(f"\n● {s.label}")
        outcome = run_subagent(s.query, s.tool_factory())
        if isinstance(outcome, ToolResult):
            print(f"  subagent result: ok={outcome.ok} type={outcome.failure_type} "
                  f"data_items={len(outcome.data) if isinstance(outcome.data, list) else '?'}")
        else:
            print(f"  subagent escalated:\n      {outcome.render()}")
        d = coordinator_decide(outcome, other_subagents_succeeded=s.other_subagents_succeeded)
        print(f"  coordinator: {d.action.value} — {d.reason}")

    print("\n" + "-" * 78)
    print(" Key invariant: the subagent NEVER hides what happened. Either it")
    print(" returns data (full or empty=success) or it hands UP a structured")
    print(" payload so the coordinator can pick proceed-with-partial vs. fail-fast.")


if __name__ == "__main__":
    main()
