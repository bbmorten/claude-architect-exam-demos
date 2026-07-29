"""Triage a Message Batches API result file — offline-capable.

Task 4.5: parse a batch result JSON, identify failures by custom_id, classify
each by failure mode (transient / oversized / validation / expired / canceled),
and produce a resubmission plan. Oversized docs are chunked.

The parsing side is PURE Python — no SDK needed — so this script runs
without `ANTHROPIC_API_KEY`.

Run:
    uv run python exam_demos_v2/task_4_5_batch_api_strategy/handle_failures.py \
        exam_demos_v2/task_4_5_batch_api_strategy/fixture_batch_result.json
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path


# ── CONCEPT: failure classification before resubmission ────────────────────
# Same instinct as structured tool errors: a bare "errored" is not
# actionable. Sorting each failure into a category (transient / oversized /
# validation / expired / canceled) is what lets the plan resubmit ONLY what
# can succeed — a validation failure will fail identically until the prompt
# or schema is fixed. See CONCEPTS.md#structured-tool-errors-and-iserror
class FailureMode(str, Enum):
    TRANSIENT = "transient"          # rate limit, timeout → resubmit unchanged
    OVERSIZED = "oversized"          # input too long → chunk
    VALIDATION = "validation"        # schema/request invalid → fix, do not blind-resubmit
    EXPIRED = "expired"              # 24h elapsed → resubmit
    CANCELED = "canceled"            # operator action → do not resubmit
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class BatchOutcome:
    custom_id: str
    status: str                      # "succeeded" / "errored" / "expired" / "canceled"
    failure_mode: FailureMode | None
    error_message: str | None
    response_text: str | None


@dataclass
class TriageReport:
    successes: list[BatchOutcome] = field(default_factory=list)
    failures: dict[FailureMode, list[BatchOutcome]] = field(default_factory=dict)
    resubmit_plan: list[dict] = field(default_factory=list)

    def add_failure(self, mode: FailureMode, outcome: BatchOutcome) -> None:
        self.failures.setdefault(mode, []).append(outcome)


# ----------------------------------------------------------------------------
# Classification
# ----------------------------------------------------------------------------
def classify_failure(error_type: str, message: str) -> FailureMode:
    msg = message.lower()
    if "rate limit" in msg or "timeout" in msg or "overloaded" in msg:
        return FailureMode.TRANSIENT
    if "max context" in msg or "exceeds" in msg or "too long" in msg:
        return FailureMode.OVERSIZED
    if "schema" in msg or "validation" in msg or "invalid" in msg or "required field" in msg:
        return FailureMode.VALIDATION
    return FailureMode.UNKNOWN


# ── CONCEPT: custom_id correlation ─────────────────────────────────────────
# Batch results come back in ANY order — never join results to inputs by
# position. The stable custom_id assigned at submission is the only reliable
# key back to the source document, and it is what the resubmission plan uses
# to name exactly the failed slice. See CONCEPTS.md#message-batches-api
def parse_result(entry: dict) -> BatchOutcome:
    cid = entry["custom_id"]
    result = entry["result"]
    rtype = result["type"]

    if rtype == "succeeded":
        text = ""
        for block in result["message"]["content"]:
            if block.get("type") == "text":
                text = block.get("text", "")
                break
        return BatchOutcome(cid, "succeeded", None, None, text)

    if rtype == "expired":
        return BatchOutcome(cid, "expired", FailureMode.EXPIRED,
                            result["error"]["message"], None)
    if rtype == "canceled":
        return BatchOutcome(cid, "canceled", FailureMode.CANCELED,
                            result["error"]["message"], None)
    if rtype == "errored":
        err = result["error"]
        mode = classify_failure(err.get("type", ""), err.get("message", ""))
        return BatchOutcome(cid, "errored", mode, err.get("message"), None)
    return BatchOutcome(cid, rtype, FailureMode.UNKNOWN, str(result), None)


def chunk_oversized(custom_id: str, chunks_needed: int = 3) -> list[dict]:
    """Stub: in real life this would re-fetch the source doc and split it
    on logical boundaries. Here we just emit derived custom_ids."""
    return [
        {"custom_id": f"{custom_id}-chunk-{i+1}", "action": "split + resubmit"}
        for i in range(chunks_needed)
    ]


# ── CONCEPT: resubmit only the failed slice ────────────────────────────────
# The successes are done and paid for — resubmitting everything doubles cost
# and erases the 50% batch saving. The plan is keyed by custom_id so only
# failures go back in, and only the RECOVERABLE ones: transient/expired
# unchanged, oversized chunked, validation held for a fix, canceled skipped.
# See CONCEPTS.md#message-batches-api
def build_resubmit_plan(report: TriageReport) -> list[dict]:
    plan: list[dict] = []
    for mode, outcomes in report.failures.items():
        for o in outcomes:
            if mode == FailureMode.TRANSIENT:
                plan.append({"custom_id": o.custom_id, "action": "resubmit_unchanged"})
            elif mode == FailureMode.EXPIRED:
                plan.append({"custom_id": o.custom_id, "action": "resubmit_unchanged"})
            elif mode == FailureMode.OVERSIZED:
                plan.extend(chunk_oversized(o.custom_id))
            elif mode == FailureMode.VALIDATION:
                plan.append({
                    "custom_id": o.custom_id,
                    "action": "FIX_PROMPT_OR_SCHEMA — do NOT blind-resubmit",
                    "error": o.error_message,
                })
            elif mode == FailureMode.CANCELED:
                plan.append({
                    "custom_id": o.custom_id,
                    "action": "skip — operator canceled",
                })
    return plan


def triage(result_path: Path) -> TriageReport:
    data = json.loads(result_path.read_text())
    report = TriageReport()
    for entry in data["results"]:
        outcome = parse_result(entry)
        if outcome.status == "succeeded":
            report.successes.append(outcome)
        else:
            assert outcome.failure_mode is not None
            report.add_failure(outcome.failure_mode, outcome)
    report.resubmit_plan = build_resubmit_plan(report)
    return report


def main(argv: list[str]) -> int:
    default = Path(__file__).parent / "fixture_batch_result.json"
    path = Path(argv[1]) if len(argv) > 1 else default
    if not path.exists():
        print(f"file not found: {path}", file=sys.stderr)
        return 1

    print("=" * 74)
    print(f" Batch result triage — {path.name}")
    print("=" * 74)

    report = triage(path)
    total = len(report.successes) + sum(len(v) for v in report.failures.values())

    print(f"\n  total requests : {total}")
    print(f"  succeeded      : {len(report.successes)}")
    for mode, outcomes in report.failures.items():
        print(f"  {mode.value:14s} : {len(outcomes)}  (ids: {[o.custom_id for o in outcomes]})")

    print(f"\n  success rate   : {len(report.successes) / total:.0%}")

    print("\n--- Resubmission plan ---")
    for step in report.resubmit_plan:
        print(f"  {step}")

    print("\n--- Anti-pattern reminder ---")
    print("  Do NOT blind-resubmit VALIDATION failures. Their cause is upstream")
    print("  (wrong prompt or wrong schema); they will fail identically.")
    print("  Do NOT resubmit CANCELED outcomes — operator intent.")
    print("  Chunk OVERSIZED failures rather than retrying whole.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
