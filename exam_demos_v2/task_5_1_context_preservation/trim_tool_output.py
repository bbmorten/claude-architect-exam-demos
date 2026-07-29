"""Trim verbose tool output before it enters the context window.

Task 5.1: a single tool call can return a JSON blob with 40+ fields, of which
the agent needs maybe 5 for the current decision. Stuffing all 40 into context
on every call wastes tokens, dilutes attention, and accelerates the rate at
which the conversation pushes against the summarization threshold.

The pattern: keep the raw payload on the *server* side (or in a side store)
and return a projected view containing exactly the fields needed for the
current branch of work. Same data, ~1/8 the tokens.

Pure Python. Offline:

    uv run python exam_demos_v2/task_5_1_context_preservation/trim_tool_output.py
"""

from __future__ import annotations

import json
from typing import Any


# ── CONCEPT: tool outputs consume context disproportionately ─────────────
# Every tool call's output rides back into the conversation as a tool_result
# block and stays in the window for the rest of the session. A 40-field record
# when 5 fields matter is pure dilution — the primary trimming target.
# See CONCEPTS.md#context-window and CONCEPTS.md#tool_use-and-tool_result-blocks

# Mock 40-field order record (what a real fulfillment API might return).
RAW_ORDER: dict[str, Any] = {
    "order_id": "ORD-100455",
    "customer_id": "CUST-44219",
    "status": "delivered_late",
    "purchase_date": "2026-04-12",
    "promised_delivery": "2026-04-18",
    "actual_delivery": "2026-05-02",
    "total_usd": 149.99,
    "subtotal_usd": 132.99,
    "tax_usd": 11.00,
    "shipping_usd": 6.00,
    "discount_usd": 0.00,
    "currency": "USD",
    "payment_method": "card_visa_4242",
    "payment_processor_id": "txn_AaB12cD34",
    "billing_address_line1": "100 Market St",
    "billing_address_line2": "",
    "billing_city": "San Francisco",
    "billing_state": "CA",
    "billing_zip": "94103",
    "billing_country": "US",
    "shipping_address_line1": "100 Market St",
    "shipping_address_line2": "Apt 5",
    "shipping_city": "San Francisco",
    "shipping_state": "CA",
    "shipping_zip": "94103",
    "shipping_country": "US",
    "carrier": "ACME",
    "tracking_number": "1Z999AA10123456784",
    "warehouse_id": "WH-EU-04",
    "warehouse_pick_seconds": 412,
    "warehouse_pack_seconds": 187,
    "items": [
        {"sku": "WIDGET-100", "name": "Widget Pro", "qty": 1, "unit_usd": 132.99, "weight_g": 480}
    ],
    "loyalty_points_earned": 132,
    "loyalty_points_redeemed": 0,
    "promo_codes": [],
    "gift_message": "",
    "gift_wrap": False,
    "marketing_opt_in": True,
    "device_ip_hash": "f0e1d2c3b4a5",
    "device_user_agent": "Mozilla/5.0 (...) Safari/605.1.15",
    "customer_notes": "",
    "internal_notes": "Carrier reported regional weather delay 2026-04-19 to 2026-04-25.",
}


# The fields actually needed for the "did we deliver on time / refund eligibility"
# branch. Five fields, not forty.
RETURNS_FIELDS = (
    "order_id",
    "status",
    "promised_delivery",
    "actual_delivery",
    "total_usd",
)


# ── CONCEPT: trimming as projection ──────────────────────────────────────
# The trim happens BEFORE the payload enters the context window — the raw
# record stays on the server. It is lossless for the task: fields are chosen
# per decision branch, not truncated blindly. See CONCEPTS.md#context-window
def trim_for_returns(order: dict[str, Any]) -> dict[str, Any]:
    """Project the raw order down to the 5 fields a refund-eligibility check
    actually reads. Same data, ~1/8 the tokens."""
    return {k: order[k] for k in RETURNS_FIELDS if k in order}


def _tokens_approx(obj: Any) -> int:
    """Cheap proxy for token count: 4 chars ≈ 1 token (good enough for showing
    the order-of-magnitude difference between full and trimmed)."""
    return max(1, len(json.dumps(obj)) // 4)


def main() -> None:
    print("=" * 74)
    print(" Trimming verbose tool output before it hits the context window")
    print("=" * 74)

    print("\n--- FULL RAW ORDER (40 fields, what a naive tool returns) ---")
    print(json.dumps(RAW_ORDER, indent=2)[:600] + " ...")
    print(f"...truncated. fields={len(RAW_ORDER)}  approx_tokens={_tokens_approx(RAW_ORDER)}")

    trimmed = trim_for_returns(RAW_ORDER)
    print("\n--- TRIMMED for the 'refund eligibility' branch ---")
    print(json.dumps(trimmed, indent=2))
    print(f"fields={len(trimmed)}  approx_tokens={_tokens_approx(trimmed)}")

    saving = _tokens_approx(RAW_ORDER) - _tokens_approx(trimmed)
    pct = 100 * saving / _tokens_approx(RAW_ORDER)
    print(f"\n--- BUDGET IMPACT ---")
    print(f"  Saved approximately {saving} tokens per call ({pct:.0f}% reduction).")
    print(f"  Across 10 tool calls in a session that is ~{saving * 10} tokens kept clear")
    print(f"  for the actual reasoning trace.")

    print("\n--- WHEN TO TRIM ---")
    print("  - Tool output has many fields and only a few drive the next decision")
    print("  - The full payload is logged on the server side anyway")
    print("  - The branch is deterministic (e.g. 'returns flow needs 5 fields')")
    print("\n  ANTI-PATTERN: returning the whole 40-field record 'just in case' —")
    print("  it stuffs context with fields the model has no use for and accelerates")
    print("  the trigger of summarization (which is where the case-facts block")
    print("  earns its keep — see case_facts.py).")


if __name__ == "__main__":
    main()
