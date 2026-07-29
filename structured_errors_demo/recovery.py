"""Local error recovery driven by the structured metadata — offline, no API.

This is the consumer side of the contract in `errors.py`. Given a tool
`Outcome`, `decide()` returns exactly one of:

    REPORT_SUCCESS  — Success (including a valid empty result). Nothing failed.
    RETRY           — transient + isRetryable + attempts left. Back off, recall.
    ESCALATE        — transient but retries exhausted. Propagate UP with the
                      full attempt log + any partial results.
    FAIL_FAST       — non-retryable (validation/business/permission). Surface
                      the reason immediately; a retry is wasted.

`run_with_recovery()` is the loop a subagent runs *locally*: it resolves
transient blips itself and only hands the coordinator what it could not fix —
together with what it attempted. That is the whole point of returning
isRetryable in the metadata: the policy below never burns a retry on a
validation or business error, and never abandons a transient one prematurely.

Run this file directly to watch the policy classify every scenario WITHOUT
touching the Anthropic API:

    uv run python structured_errors_demo/recovery.py
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from enum import Enum
from typing import Callable

from errors import Outcome, Success, ToolError, opaque_failure
from mock_mcp import do_check_inventory, do_place_order, reset_state


class Action(str, Enum):
    REPORT_SUCCESS = "report_success"
    RETRY = "retry"
    ESCALATE = "escalate"
    FAIL_FAST = "fail_fast"


@dataclass(frozen=True)
class Decision:
    action: Action
    reason: str
    wait_ms: int = 0


def decide(outcome: Outcome, attempt: int, max_attempts: int) -> Decision:
    """Pure policy: read the structured metadata, pick a recovery action."""
    if isinstance(outcome, Success):
        kind = "empty result (0 matches)" if outcome.is_empty else "data"
        return Decision(Action.REPORT_SUCCESS, f"success — {kind}; nothing to retry")

    err: ToolError = outcome

    # The single most important branch: isRetryable comes from the tool, so we
    # never guess. validation/business/permission are all isRetryable=False.
    if not err.is_retryable:
        return Decision(
            Action.FAIL_FAST,
            f"{err.category} error '{err.code}' is non-retryable — surface it, do not retry",
        )

    if attempt < max_attempts:
        wait = err.retry_after_ms or min(2000, 250 * (2 ** (attempt - 1)))
        return Decision(
            Action.RETRY,
            f"transient '{err.code}' — retry {attempt + 1}/{max_attempts} after backoff",
            wait_ms=wait,
        )

    return Decision(
        Action.ESCALATE,
        f"transient '{err.code}' still failing after {max_attempts} attempts — escalate",
    )


def run_with_recovery(
    label: str,
    call: Callable[[], Outcome],
    *,
    max_attempts: int = 3,
    sleep: Callable[[float], None] = time.sleep,
    log: Callable[[str], None] = print,
) -> Outcome:
    """Drive one tool call through the policy, retrying transient failures
    locally. Returns the outcome the *coordinator* should see:

      - Success (or empty result): returned as-is.
      - non-retryable error: returned immediately (FAIL_FAST).
      - transient, recovered on a retry: the eventual Success.
      - transient, never recovered: the ToolError annotated with the full
        attempt log (`with_attempt_log`) so the caller knows what was tried.
    """
    attempts: list[dict] = []
    for attempt in range(1, max_attempts + 1):
        outcome = call()
        d = decide(outcome, attempt, max_attempts)
        attempts.append({
            "attempt": attempt,
            "result": "success" if isinstance(outcome, Success) else outcome.code,
            "action": d.action.value,
        })
        log(f"  [{label}] attempt {attempt}: {d.reason}")

        if d.action in (Action.REPORT_SUCCESS, Action.FAIL_FAST):
            return outcome
        if d.action == Action.RETRY:
            sleep(d.wait_ms / 1000)
            continue
        if d.action == Action.ESCALATE:
            assert isinstance(outcome, ToolError)
            return outcome.with_attempt_log(attempts)

    raise RuntimeError("unreachable")  # the loop always returns


# ----------------------------------------------------------------------------
# Offline demonstration
# ----------------------------------------------------------------------------
def _summarize(outcome: Outcome) -> str:
    if isinstance(outcome, Success):
        if outcome.is_empty:
            return "OK (empty result — report 'no matches', do not retry)"
        return f"OK {outcome.data}"
    p = outcome.payload()
    extra = f", attempts={len(p['partialResults']['attempts'])}" if (
        isinstance(p.get("partialResults"), dict)
        and "attempts" in p["partialResults"]
    ) else ""
    return (f"FAILED category={p['errorCategory']} retryable={p['isRetryable']} "
            f"code={p['code']}{extra}\n        → {p['description']}")


def _scenario(title: str, label: str, call: Callable[[], Outcome]) -> None:
    print(f"\n● {title}")
    outcome = run_with_recovery(label, call, sleep=lambda _s: None)
    print(f"  RESULT: {_summarize(outcome)}")


def main() -> None:
    print("=" * 74)
    print(" Structured-error recovery policy — OFFLINE (no API key needed)")
    print("=" * 74)
    reset_state()

    _scenario(
        "transient that recovers — local retries absorb it, coordinator never sees a failure",
        "inv FLAKY-07", lambda: do_check_inventory({"sku": "FLAKY-07", "region": "EU"}),
    )
    _scenario(
        "transient that never recovers — escalate UP with the full attempt log",
        "inv DOWN-01", lambda: do_check_inventory({"sku": "DOWN-01", "region": "US"}),
    )
    _scenario(
        "valid empty result — a SUCCESS with 0 matches, NOT an access failure",
        "inv WIDGET-100/XX", lambda: do_check_inventory({"sku": "WIDGET-100", "region": "XX"}),
    )
    _scenario(
        "validation error — fix the input; a blind retry is wasted",
        "inv bad-sku", lambda: do_check_inventory({"sku": "widget", "region": "US"}),
    )
    _scenario(
        "permission error — wrong identity; retrying as guest never works",
        "order guest", lambda: do_place_order(
            {"sku": "WIDGET-100", "quantity": 5, "region": "US", "customer_id": "guest-9"}),
    )
    _scenario(
        "business error — policy says no; relay the customer-friendly reason",
        "order 2000", lambda: do_place_order(
            {"sku": "WIDGET-100", "quantity": 2000, "region": "US", "customer_id": "biz-42"}),
    )
    _scenario(
        "happy path — a normal confirmed order",
        "order 5", lambda: do_place_order(
            {"sku": "WIDGET-100", "quantity": 5, "region": "US", "customer_id": "biz-42"}),
    )

    print("\n" + "-" * 74)
    print(" Contrast: the opaque anti-pattern")
    print("-" * 74)
    bad = opaque_failure()
    print(f"  tool returned: {bad}")
    print("  The agent sees isError:true and a bare string. It cannot tell")
    print("  transient from business from validation — so it must either retry")
    print("  blindly (wasting calls on a policy violation) or give up on what")
    print("  was a recoverable timeout. No structured metadata = no good decision.")


if __name__ == "__main__":
    main()
