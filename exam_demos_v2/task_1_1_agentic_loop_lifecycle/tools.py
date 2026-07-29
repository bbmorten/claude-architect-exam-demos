"""Mock customer-support tools — deterministic, SDK-free, runnable directly.

Two tools:
  - lookup_order(order_id)   — returns order facts (status, total, eligibility)
  - process_refund(order_id, amount) — refunds an order (with policy checks)

Both return a *structured* dict the agent loop can inspect (`ok` + `error_type`
+ `message` + `attempted`), the same shape every loop in this repo uses. The
key teaching point: a fixed pipeline would hard-code the order
'lookup → refund'. The model in `loop.py` decides which to call based on what
each step returned. Run this file directly to see every code path fire:

    uv run python exam_demos_v2/task_1_1_agentic_loop_lifecycle/tools.py
"""

from __future__ import annotations

from typing import Any

# --------------------------------------------------------------------------
# Mock data — deterministic, no randomness so demos and tests are reproducible.
# --------------------------------------------------------------------------
_ORDERS: dict[str, dict[str, Any]] = {
    "ORD-1001": {
        "customer_id": "CUST-42",
        "total": 89.50,
        "status": "delivered",
        "delivered_days_ago": 4,
        "refund_eligible": True,
    },
    "ORD-1002": {
        "customer_id": "CUST-42",
        "total": 250.00,
        "status": "delivered",
        "delivered_days_ago": 45,   # past 30-day return window
        "refund_eligible": False,
        "ineligibility_reason": "past 30-day return window",
    },
    "ORD-1003": {
        "customer_id": "CUST-99",
        "total": 12.00,
        "status": "shipped",
        "delivered_days_ago": None,
        "refund_eligible": False,
        "ineligibility_reason": "not yet delivered",
    },
}

# Track which orders have already been refunded so a duplicate call returns
# a structured error rather than silently re-issuing.
_REFUNDED: set[str] = set()


# ── CONCEPT: tool ─────────────────────────────────────────────────────
# A tool is an action the model can take. Each is defined by a `name`, a
# `description` (the model's PRIMARY signal for deciding when to call it —
# note how each one states its failure modes), and an `input_schema` (JSON
# Schema for the arguments). loop.py sends these schemas with every API
# request. See CONCEPTS.md#tool and CONCEPTS.md#tool-description
TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "lookup_order",
        "description": (
            "Look up an order by ID. Returns the order's status, total, refund "
            "eligibility, and (if delivered) how long ago. Returns a structured "
            "error if the order ID is unknown."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {
                    "type": "string",
                    "description": "Order identifier, e.g. 'ORD-1001'.",
                },
            },
            "required": ["order_id"],
        },
    },
    {
        "name": "process_refund",
        "description": (
            "Issue a refund against an order. Will fail (with a structured error) "
            "if the order is unknown, ineligible (past return window, not "
            "delivered), the amount exceeds the order total, or the order has "
            "already been refunded."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {
                    "type": "string",
                    "description": "Order to refund.",
                },
                "amount": {
                    "type": "number",
                    "description": "Refund amount in USD; must be ≤ order total.",
                },
            },
            "required": ["order_id", "amount"],
        },
    },
]


def reset_state() -> None:
    """Reset the per-process refunded-set so demos are reproducible."""
    _REFUNDED.clear()


def lookup_order(order_id: str) -> dict[str, Any]:
    order_id = (order_id or "").strip()
    # ── CONCEPT: structured tool errors ───────────────────────────────────
    # A failure returns `ok=False` plus a machine-readable error_type, a
    # human message, and what was attempted — never a bare exception. The
    # loop maps ok=False onto is_error=True on the tool_result, so the model
    # can pick a recovery instead of guessing what went wrong.
    # See CONCEPTS.md#structured-tool-errors-and-iserror
    if order_id not in _ORDERS:
        return {
            "ok": False,
            "error_type": "order_not_found",
            "message": f"No order with id {order_id!r}.",
            "attempted": {"order_id": order_id},
            "known_ids": sorted(_ORDERS.keys()),
        }
    return {"ok": True, "data": {"order_id": order_id, **_ORDERS[order_id]}}


def process_refund(order_id: str, amount: float) -> dict[str, Any]:
    order_id = (order_id or "").strip()
    if order_id not in _ORDERS:
        return {
            "ok": False,
            "error_type": "order_not_found",
            "message": f"Cannot refund unknown order {order_id!r}.",
            "attempted": {"order_id": order_id, "amount": amount},
        }
    order = _ORDERS[order_id]
    if not isinstance(amount, (int, float)) or amount <= 0:
        return {
            "ok": False,
            "error_type": "invalid_amount",
            "message": f"Refund amount must be positive; got {amount!r}.",
            "attempted": {"order_id": order_id, "amount": amount},
        }
    if order_id in _REFUNDED:
        return {
            "ok": False,
            "error_type": "already_refunded",
            "message": f"Order {order_id} has already been refunded this session.",
            "attempted": {"order_id": order_id, "amount": amount},
        }
    if not order["refund_eligible"]:
        return {
            "ok": False,
            "error_type": "ineligible",
            "message": (
                f"Order {order_id} is not refundable: "
                f"{order.get('ineligibility_reason', 'policy violation')}."
            ),
            "attempted": {"order_id": order_id, "amount": amount},
        }
    if amount > order["total"]:
        return {
            "ok": False,
            "error_type": "amount_exceeds_total",
            "message": (
                f"Refund of ${amount:.2f} exceeds order total of "
                f"${order['total']:.2f}."
            ),
            "attempted": {"order_id": order_id, "amount": amount},
        }
    _REFUNDED.add(order_id)
    return {
        "ok": True,
        "data": {
            "order_id": order_id,
            "refunded": round(float(amount), 2),
            "customer_id": order["customer_id"],
            "status": "refund_issued",
        },
    }


def execute_tool(name: str, tool_input: dict[str, Any]) -> dict[str, Any]:
    """Dispatcher used by `loop.py` and `anti_patterns.py`."""
    if name == "lookup_order":
        return lookup_order(tool_input.get("order_id", ""))
    if name == "process_refund":
        return process_refund(
            tool_input.get("order_id", ""), tool_input.get("amount", 0)
        )
    return {
        "ok": False,
        "error_type": "unknown_tool",
        "message": f"Tool {name!r} is not implemented.",
        "attempted": tool_input,
    }


# --------------------------------------------------------------------------
# Standalone offline driver: shows every branch deterministically.
# --------------------------------------------------------------------------
def _show(label: str, result: dict[str, Any]) -> None:
    flag = "OK " if result.get("ok") else "ERR"
    print(f"  [{flag}] {label}: {result}")


def main() -> None:
    print("=" * 74)
    print(" Customer-support tool fixtures — OFFLINE (no API key needed)")
    print("=" * 74)
    reset_state()

    print("\n● lookup_order — happy path:")
    _show("ORD-1001", lookup_order("ORD-1001"))
    print("\n● lookup_order — unknown id:")
    _show("ORD-9999", lookup_order("ORD-9999"))
    print("\n● process_refund — happy path:")
    _show("refund ORD-1001 $89.50", process_refund("ORD-1001", 89.50))
    print("\n● process_refund — duplicate (state):")
    _show("refund ORD-1001 again", process_refund("ORD-1001", 89.50))
    print("\n● process_refund — past return window:")
    _show("refund ORD-1002", process_refund("ORD-1002", 250.00))
    print("\n● process_refund — not delivered yet:")
    _show("refund ORD-1003", process_refund("ORD-1003", 12.00))
    print("\n● process_refund — amount > total:")
    _show("refund ORD-1001 over", process_refund("ORD-1001", 9999.0))
    print("\n● process_refund — invalid amount:")
    _show("refund -5", process_refund("ORD-1002", -5))


if __name__ == "__main__":
    main()
