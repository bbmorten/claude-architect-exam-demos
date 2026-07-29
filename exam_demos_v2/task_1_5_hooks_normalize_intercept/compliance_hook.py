"""Outgoing-call compliance hook — pure threshold gate, no API key.

Exam reference: Task 1.5. A PreToolUse / outgoing-call hook intercepts a
`process_refund` call before it goes out and:

  - allows it unchanged if amount ≤ $500,
  - DENIES it (with a structured reason) if amount > $500, redirecting the
    flow to a manager-review escalation,
  - DENIES it if the input itself is malformed (missing amount, negative, etc.)
    — this is the validation half of the gate.

The point: this is a DETERMINISTIC threshold. Asking the model "don't refund
more than $500 without approval" is a prompt instruction — it works most of
the time. The hook makes it impossible to fail.

Run:
    uv run python exam_demos_v2/task_1_5_hooks_normalize_intercept/compliance_hook.py
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

REFUND_AUTO_APPROVE_LIMIT_USD = 500.0


@dataclass(frozen=True)
class GateDecision:
    allow: bool
    reason: str
    redirect_to: str | None = None  # e.g. "manager_review" when denied


# ── CONCEPT: outgoing-call interception (PreToolUse) ──────────────────
# A PreToolUse hook sees the tool CALL — name + arguments — before it
# executes, and can block or redirect it. The policy is a pure function of
# the call itself, so it fires identically no matter how persuasively the
# conversation argues for an exception. See CONCEPTS.md#hook
def classify_refund(tool_name: str, args: dict[str, Any]) -> GateDecision:
    """Pure decision: should this outgoing process_refund call go through?"""
    if tool_name != "process_refund":
        return GateDecision(True, "tool is not gated")
    amount = args.get("amount")
    if not isinstance(amount, (int, float)) or isinstance(amount, bool):
        return GateDecision(
            False,
            "amount is missing or not numeric; refund cannot be processed",
            redirect_to="validation_error",
        )
    if amount <= 0:
        return GateDecision(
            False, f"amount must be positive; got {amount}",
            redirect_to="validation_error",
        )
    if amount > REFUND_AUTO_APPROVE_LIMIT_USD:
        return GateDecision(
            False,
            f"refund of ${amount:.2f} exceeds the "
            f"${REFUND_AUTO_APPROVE_LIMIT_USD:.0f} auto-approve threshold",
            redirect_to="manager_review",
        )
    return GateDecision(True, f"refund of ${amount:.2f} within auto-approve threshold")


# ---------------------------------------------------------------------------
# Fixtures + driver
# ---------------------------------------------------------------------------
_FIXTURES: list[tuple[str, str, dict[str, Any]]] = [
    ("normal refund — within threshold",
     "process_refund", {"order_id": "ORD-1001", "amount": 89.50}),
    ("exactly at threshold — allowed",
     "process_refund", {"order_id": "ORD-1004", "amount": 500.00}),
    ("just over threshold — DENIED → manager_review",
     "process_refund", {"order_id": "ORD-1005", "amount": 500.01}),
    ("large refund — DENIED → manager_review",
     "process_refund", {"order_id": "ORD-2222", "amount": 1850.00}),
    ("malformed input — DENIED → validation_error",
     "process_refund", {"order_id": "ORD-1006"}),
    ("negative amount — DENIED → validation_error",
     "process_refund", {"order_id": "ORD-1007", "amount": -22.0}),
    ("non-gated tool — passes through",
     "lookup_order", {"order_id": "ORD-1001"}),
]


def main() -> None:
    print("=" * 74)
    print(" Outgoing-call compliance hook — OFFLINE (no API key needed)")
    print(f" auto-approve threshold = ${REFUND_AUTO_APPROVE_LIMIT_USD:.0f}")
    print("=" * 74)
    for label, tool_name, args in _FIXTURES:
        d = classify_refund(tool_name, args)
        flag = "ALLOW " if d.allow else "DENY  "
        suffix = (f" → {d.redirect_to}" if d.redirect_to else "")
        print(f"\n● {label}")
        print(f"  call    : {tool_name}({args})")
        print(f"  [{flag}] {d.reason}{suffix}")


if __name__ == "__main__":
    main()
