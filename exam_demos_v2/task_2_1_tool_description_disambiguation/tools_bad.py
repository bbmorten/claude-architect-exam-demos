"""The MINIMAL-DESCRIPTION pair (the anti-pattern).

Two Customer-Support tools whose descriptions overlap enough that the model
cannot reliably tell which one to call. They share the same surface area
("look something up about a customer/order") and neither description
explains its INPUT FORMAT, boundary, or example queries. The result is
misrouting: "look up customer 12345" goes to whichever tool the model
guesses first.

These functions return canned data so the eval can compare what each tool
WOULD return without any external state.
"""

from __future__ import annotations

from typing import Any

# --- Tool schemas exactly as they'd appear in the Anthropic API call -------
# The pathology: both descriptions are short, both mention "customer" or
# "order", and neither says what format the identifier should take. The
# model has to guess from the prompt's wording.

# ── CONCEPT: tool ─────────────────────────────────────────────────────────
# A tool is an ACTION the model can take. Each one is defined by exactly
# three fields: a `name`, a `description`, and an `input_schema` (JSON
# Schema). These dicts are the literal `tools=[...]` payload of a Messages
# API call — nothing else about the tool is visible to the model.
# See CONCEPTS.md#tool

# ── CONCEPT: tool description (the model's selection signal) ──────────────
# The description is NOT documentation for humans — it is the PRIMARY
# mechanism the model uses to choose between tools. "Get customer
# information." gives the model nothing to tell this tool apart from
# `lookup_order`, so routing degrades to shallow lexical cues ("look up" →
# lookup_order) — a coin flip on overlapping prompts.
# See CONCEPTS.md#tool-description

GET_CUSTOMER_BAD = {
    "name": "get_customer",
    "description": "Get customer information.",
    "input_schema": {
        "type": "object",
        "properties": {"id": {"type": "string", "description": "The id."}},
        "required": ["id"],
    },
}

LOOKUP_ORDER_BAD = {
    "name": "lookup_order",
    "description": "Look up an order.",
    "input_schema": {
        "type": "object",
        "properties": {"id": {"type": "string", "description": "The id."}},
        "required": ["id"],
    },
}

BAD_TOOLS = [GET_CUSTOMER_BAD, LOOKUP_ORDER_BAD]


# --- Canned implementations (pure, offline) --------------------------------
def call_get_customer(args: dict[str, Any]) -> dict[str, Any]:
    return {
        "ok": True,
        "tool": "get_customer",
        "customerId": args.get("id"),
        "name": "Jane Doe",
        "email": "jane@example.com",
        "tier": "gold",
    }


def call_lookup_order(args: dict[str, Any]) -> dict[str, Any]:
    return {
        "ok": True,
        "tool": "lookup_order",
        "orderId": args.get("id"),
        "status": "shipped",
        "totalUsd": 142.50,
    }


CALLERS_BAD = {
    "get_customer": call_get_customer,
    "lookup_order": call_lookup_order,
}
