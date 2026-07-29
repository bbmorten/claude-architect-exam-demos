"""The REWRITTEN pair — descriptions disambiguate by input format,
example queries, and explicit boundaries.

Same two tools, but their descriptions now answer the three questions the
model has to answer at routing time:

  1. What does this tool DO, in one sentence?
  2. What INPUT FORMAT does it accept? (regex / example shapes)
  3. WHEN should I prefer this tool over an adjacent one? — explicit
     boundary statements ("use lookup_order when…, NOT get_customer when…").

A few example queries that should and SHOULD NOT route here cement the
boundary in the description itself, where the routing model can see it.
"""

from __future__ import annotations

from typing import Any

# ── CONCEPT: tool description (rewritten to disambiguate) ─────────────────
# A good description states WHAT the tool does, its INPUT FORMATS, example
# queries, and — critically — WHEN to use it versus a similar tool. The
# "DO NOT USE THIS TOOL for…" clause is as load-bearing as the positive
# examples: it pushes near-miss prompts toward the right neighbor. This is
# the exam's first, highest-leverage fix for misrouting — before any
# routing layer or tool consolidation. See CONCEPTS.md#tool-description

GET_CUSTOMER_GOOD = {
    "name": "get_customer",
    "description": (
        "Retrieve a CUSTOMER ACCOUNT profile by its customer id. Returns "
        "name, email, account tier, and contact info.\n\n"
        "INPUT FORMAT: `customer_id` must start with 'CUS-' followed by "
        "6 digits (e.g. 'CUS-000123'). It is NEVER a numeric-only string "
        "and NEVER starts with 'ORD-' or '#'.\n\n"
        "USE THIS TOOL WHEN the user is asking about the customer/account "
        "itself — their email, profile, loyalty tier, contact preferences, "
        "subscription status, address on file.\n\n"
        "Example queries that ROUTE HERE:\n"
        "  - 'What email is on file for customer CUS-000123?'\n"
        "  - 'Is CUS-000456 a gold-tier customer?'\n"
        "  - 'Show me account details for customer CUS-000789.'\n\n"
        "DO NOT USE THIS TOOL for questions about a specific purchase, "
        "shipment, refund, or order status — those belong to `lookup_order` "
        "even if the user also mentions their name.\n"
        "Example queries that DO NOT route here (use lookup_order):\n"
        "  - 'Where is order ORD-9912?'\n"
        "  - 'Has order #5567 shipped yet?'"
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "customer_id": {
                "type": "string",
                "description": "Customer account id, shape 'CUS-NNNNNN' (e.g. 'CUS-000123').",
            },
        },
        "required": ["customer_id"],
    },
}

LOOKUP_ORDER_GOOD = {
    "name": "lookup_order",
    "description": (
        "Retrieve a single ORDER record by its order id. Returns the "
        "order's current shipment status, line items, and total.\n\n"
        "INPUT FORMAT: `order_id` is either 'ORD-' followed by 4-6 digits "
        "(e.g. 'ORD-9912') OR a numeric receipt number written with a "
        "leading '#' (e.g. '#5567'). It NEVER starts with 'CUS-'.\n\n"
        "USE THIS TOOL WHEN the user is asking about a specific PURCHASE — "
        "shipment status, tracking, refund eligibility for a specific "
        "order, contents of a specific order, or 'where is my order'.\n\n"
        "Example queries that ROUTE HERE:\n"
        "  - 'Where is order ORD-9912?'\n"
        "  - 'Has order #5567 shipped yet?'\n"
        "  - 'What was on order ORD-100200 and when did it ship?'\n\n"
        "DO NOT USE THIS TOOL for account-wide questions (email on file, "
        "tier, contact preferences) — those belong to `get_customer`.\n"
        "Example queries that DO NOT route here (use get_customer):\n"
        "  - 'What email is on file for CUS-000123?'\n"
        "  - 'Is customer CUS-000456 gold tier?'"
    ),
    # ── CONCEPT: input_schema (per-field descriptions route too) ──────────
    # The schema is part of the tool definition the model sees. Naming the
    # field `order_id` (not `id`) and stating its shape ('ORD-NNNN[NN]' or
    # '#NNNN') lets the model rule this tool in or out straight from the
    # identifier in the user's prompt. See CONCEPTS.md#tool
    "input_schema": {
        "type": "object",
        "properties": {
            "order_id": {
                "type": "string",
                "description": "Order id, shape 'ORD-NNNN[NN]' or '#NNNN' (e.g. 'ORD-9912', '#5567').",
            },
        },
        "required": ["order_id"],
    },
}

GOOD_TOOLS = [GET_CUSTOMER_GOOD, LOOKUP_ORDER_GOOD]


# --- Canned implementations (same data as tools_bad for fair eval) ---------
def call_get_customer(args: dict[str, Any]) -> dict[str, Any]:
    return {
        "ok": True,
        "tool": "get_customer",
        "customerId": args.get("customer_id"),
        "name": "Jane Doe",
        "email": "jane@example.com",
        "tier": "gold",
    }


def call_lookup_order(args: dict[str, Any]) -> dict[str, Any]:
    return {
        "ok": True,
        "tool": "lookup_order",
        "orderId": args.get("order_id"),
        "status": "shipped",
        "totalUsd": 142.50,
    }


CALLERS_GOOD = {
    "get_customer": call_get_customer,
    "lookup_order": call_lookup_order,
}
