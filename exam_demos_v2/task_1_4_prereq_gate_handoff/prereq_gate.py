"""Programmatic prerequisite gate — pure Python state machine, no API key.

Exam reference: Task 1.4 / exam Q1. The agent must NOT call `process_refund`
until `get_customer` has returned a verified customer ID for the requested
order. The gate is a mechanical state machine, not a prompt instruction —
which means the model cannot skip it by being confidently wrong about who
the customer is.

States:
    UNKNOWN         → no customer lookup yet. Refund blocked.
    UNVERIFIED      → lookup returned a record but verification field is False.
                      Refund blocked.
    VERIFIED        → lookup returned a record AND verification field is True.
                      Refund allowed for that customer's orders only.

A `verify_can_refund(state, order_id)` call returns either ALLOW or a
HandoffPayload encoding why the action was blocked. The live `live_gate.py`
hook applies exactly the same rule via the SDK's `can_use_tool` mechanism.

Run:
    uv run python exam_demos_v2/task_1_4_prereq_gate_handoff/prereq_gate.py
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from handoff_payload import HandoffPayload


class VerificationState(str, Enum):
    UNKNOWN = "unknown"
    UNVERIFIED = "unverified"
    VERIFIED = "verified"


@dataclass
class SessionState:
    case_id: str
    customer_message: str
    state: VerificationState = VerificationState.UNKNOWN
    customer_id: str | None = None
    customer_record: dict[str, Any] | None = None
    attempts: list[dict[str, Any]] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Mock backing data — three customer records exercising the three states.
# ---------------------------------------------------------------------------
_CUSTOMERS: dict[str, dict[str, Any]] = {
    "CUST-42": {
        "name": "Alice", "verified": True, "owns_orders": {"ORD-1001", "ORD-1002"},
    },
    "CUST-77": {
        "name": "Bob",   "verified": False, "owns_orders": {"ORD-1100"},
    },
}


def do_get_customer(args: dict[str, Any]) -> dict[str, Any]:
    cid = (args.get("customer_id") or "").strip()
    if cid not in _CUSTOMERS:
        return {"ok": False, "error_type": "customer_not_found",
                "message": f"No customer with id {cid!r}", "attempted": args}
    rec = _CUSTOMERS[cid]
    return {"ok": True, "data": {"customer_id": cid, "name": rec["name"],
                                  "verified": rec["verified"],
                                  "owns_orders": sorted(rec["owns_orders"])}}


def do_process_refund(args: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "data": {
        "order_id": args.get("order_id"),
        "amount": args.get("amount"),
        "status": "refund_issued",
    }}


# ---------------------------------------------------------------------------
# The gate — pure decision function. ALLOW or HandoffPayload.
# ---------------------------------------------------------------------------
ALLOW = "ALLOW"


# ── CONCEPT: prerequisite gate = deterministic enforcement ────────────
# "Verify the customer before refunding" as a PROMPT instruction is
# probabilistic — it works most of the time. This pure function is the
# deterministic version: every refund passes through it, its decisions are
# testable, and the model cannot talk its way past it. live_gate.py wires
# this same rule into the SDK's can_use_tool hook. See CONCEPTS.md#hook
def verify_can_refund(
    sess: SessionState, order_id: str,
) -> str | HandoffPayload:
    """The single rule the prereq gate enforces."""
    if sess.state == VerificationState.UNKNOWN:
        return _handoff(
            sess, "no_customer_lookup",
            "Agent attempted process_refund before calling get_customer.",
            "We need to confirm your account before we can issue a refund — "
            "could you share the email or customer ID on the order?",
        )
    if sess.state == VerificationState.UNVERIFIED:
        return _handoff(
            sess, "prereq_unverified_customer",
            f"Customer {sess.customer_id} found but not verified.",
            "Your account is on our system but isn't fully verified yet — "
            "I'm passing this to a human agent who can confirm your identity "
            "and process the refund.",
        )
    # VERIFIED — but make sure this customer actually owns that order.
    rec = sess.customer_record or {}
    if order_id not in rec.get("owns_orders", []):
        return _handoff(
            sess, "order_not_on_account",
            f"Order {order_id} is not on customer {sess.customer_id}.",
            "That order isn't showing up on your account — could you "
            "double-check the order ID? Passing to a human agent in case the "
            "order was placed under a different account.",
        )
    return ALLOW


# ── CONCEPT: structured handoff, not a chat message ───────────────────
# When the gate blocks, the agent does not just say "escalating" in prose.
# It emits a HandoffPayload the review queue can route programmatically —
# including a customer_facing_summary a rep can paste without editing.
# See CONCEPTS.md#escalation-and-handoff
def _handoff(
    sess: SessionState, blocking_reason: str, internal_reason: str,
    customer_summary: str,
) -> HandoffPayload:
    severity = "high" if blocking_reason in (
        "prereq_unverified_customer", "order_not_on_account") else "normal"
    return HandoffPayload(
        case_id=sess.case_id,
        reason=internal_reason,
        blocking_reason=blocking_reason,
        severity=severity,
        customer_message=sess.customer_message,
        customer_facing_summary=customer_summary,
        attempts=list(sess.attempts),
        partial_results={"verification_state": sess.state.value,
                         "customer_id": sess.customer_id},
    )


# ---------------------------------------------------------------------------
# A tiny driver that applies a canned sequence of tool calls
# ---------------------------------------------------------------------------
def apply_tool_call(sess: SessionState, name: str, args: dict[str, Any]) -> Any:
    """Drive the state machine by applying a tool call. Returns either the
    tool result (allowed) or a HandoffPayload (blocked)."""
    # ── CONCEPT: tool-call interception ───────────────────────────────
    # The gate sits BETWEEN the model's tool_use request and the tool's
    # execution: it observes get_customer results to advance the state
    # machine, and checks process_refund against that state before letting
    # it run. This is exactly where can_use_tool sits in the live demo.
    # See CONCEPTS.md#hook and #tool_use-and-tool_result-blocks
    if name == "process_refund":
        gate = verify_can_refund(sess, args.get("order_id", ""))
        if isinstance(gate, HandoffPayload):
            sess.attempts.append({"tool": name, "args": args, "outcome": "blocked_by_gate"})
            return gate
        result = do_process_refund(args)
        sess.attempts.append({"tool": name, "args": args, "outcome": "ok"})
        return result

    if name == "get_customer":
        result = do_get_customer(args)
        if result["ok"]:
            sess.customer_id = result["data"]["customer_id"]
            sess.customer_record = result["data"]
            sess.state = (VerificationState.VERIFIED
                          if result["data"]["verified"]
                          else VerificationState.UNVERIFIED)
        else:
            sess.state = VerificationState.UNKNOWN
        sess.attempts.append({"tool": name, "args": args, "outcome": result})
        return result

    return {"ok": False, "error_type": "unknown_tool", "attempted": args}


# ---------------------------------------------------------------------------
# Three scenarios — exercises the three blocking-reason paths + happy path.
# ---------------------------------------------------------------------------
def _run(label: str, calls: list[tuple[str, dict[str, Any]]], msg: str) -> None:
    print(f"\n● {label}")
    sess = SessionState(case_id=f"case-{abs(hash(label)) % 100000:05d}",
                        customer_message=msg)
    for name, args in calls:
        result = apply_tool_call(sess, name, args)
        if isinstance(result, HandoffPayload):
            print(f"  → BLOCKED by gate on {name}({args})")
            print(result.render())
            return
        flag = "OK " if result.get("ok") else "ERR"
        print(f"  [{flag}] {name}({args}) → {result}")
    print("  ✓ flow completed without escalation")


def main() -> None:
    print("=" * 74)
    print(" Prerequisite gate — pure state-machine driver (Task 1.4)")
    print("=" * 74)

    # 1. Refund attempted BEFORE any get_customer call.
    _run(
        "1) refund first — UNKNOWN state blocks before any tool call goes through",
        [("process_refund", {"order_id": "ORD-1001", "amount": 89.50})],
        msg="Refund my order ORD-1001 please",
    )

    # 2. get_customer returns an unverified record.
    _run(
        "2) unverified customer — record exists but verified=False",
        [
            ("get_customer", {"customer_id": "CUST-77"}),
            ("process_refund", {"order_id": "ORD-1100", "amount": 22.00}),
        ],
        msg="Hi I'd like a refund on ORD-1100 (CUST-77)",
    )

    # 3. Verified customer but wrong order id.
    _run(
        "3) verified but order not on this account",
        [
            ("get_customer", {"customer_id": "CUST-42"}),
            ("process_refund", {"order_id": "ORD-9999", "amount": 50.00}),
        ],
        msg="Refund my order ORD-9999, account CUST-42",
    )

    # 4. Happy path.
    _run(
        "4) verified customer, order on account → ALLOW",
        [
            ("get_customer", {"customer_id": "CUST-42"}),
            ("process_refund", {"order_id": "ORD-1001", "amount": 89.50}),
        ],
        msg="Refund ORD-1001 please, account CUST-42",
    )


if __name__ == "__main__":
    main()
