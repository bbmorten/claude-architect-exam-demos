"""A mock order-fulfillment MCP server whose tools return STRUCTURED errors.

Two in-process tools (no real database, no network) that deterministically
exercise every error category from `errors.py`, plus the
valid-empty-result case. Behavior is keyed off the inputs (and a per-process
attempt counter) so the demos and any tests are reproducible.

  check_inventory(sku, region)
      validation  → SKU malformed / region missing
      transient   → SKU starts with "DOWN"  (warehouse 503, never recovers)
                    SKU starts with "FLAKY" (times out twice, then succeeds)
      empty       → region in _NO_STOCK_REGIONS  (valid query, 0 units — SUCCESS)
      success     → otherwise

  place_order(sku, quantity, region, customer_id)
      validation  → malformed SKU / non-positive quantity / missing customer
      permission  → customer_id starts with "guest-" (not authorized)
      business    → embargoed region / quantity over the per-order limit
      success     → otherwise

The "magic" inputs are documented so a reader can drive each branch by hand.

The plain `do_*` functions hold all the logic and return `Outcome`
(`Success | ToolError`) — they import nothing from the SDK, so `recovery.py`
can drive them OFFLINE (no API key, no SDK). The Claude Agent SDK is imported
lazily inside `build_fulfillment_server()`, the same way this repo defers
`asyncpg`: the offline path never pays for it. The `@tool` wrappers are thin:
call the logic, then `.to_mcp()`.
"""

from __future__ import annotations

import re
from typing import Any

from errors import (
    Outcome,
    business,
    empty_result,
    permission,
    success_result,
    transient,
    validation,
)

# ----------------------------------------------------------------------------
# Deterministic fault injection
# ----------------------------------------------------------------------------
_NO_STOCK_REGIONS = {"XX", "ZZ"}          # valid regions that simply carry no stock
_EMBARGOED_REGIONS = {"KP", "IR", "SY"}   # cannot ship — business rule
_MAX_ORDER_UNITS = 1000                    # single-order ceiling — business rule
_FLAKY_RECOVER_AFTER = 2                   # FLAKY-* fails twice, succeeds on attempt 3

# Per-process attempt counts so FLAKY-* can "recover" on a later retry. The
# agent's local retry loop advances this; reset_state() makes runs reproducible.
_ATTEMPTS: dict[str, int] = {}

_SKU_RE = re.compile(r"[A-Z0-9]{2,}-[A-Z0-9]{2,}")


def reset_state() -> None:
    """Clear the flaky-attempt counters (call before a deterministic run)."""
    _ATTEMPTS.clear()


def _valid_sku(sku: str) -> bool:
    return bool(_SKU_RE.fullmatch(sku))


# ----------------------------------------------------------------------------
# Tool logic (SDK-free, returns Outcome)
# ----------------------------------------------------------------------------
def do_check_inventory(args: dict[str, Any]) -> Outcome:
    sku = (args.get("sku") or "").strip()
    region = (args.get("region") or "").strip().upper()

    if not _valid_sku(sku):
        return validation(
            "invalid_sku",
            f"SKU {sku!r} is malformed; expected a value like 'WIDGET-100'.",
            attempted=args,
            remediation="Provide a SKU shaped <ALNUM>-<ALNUM> (e.g. 'WIDGET-100').",
        )
    if not region:
        return validation(
            "missing_region", "region is required.", attempted=args,
            remediation="Pass a two-letter region code such as 'US' or 'EU'.",
        )

    key = f"inv:{sku}"
    attempt = _ATTEMPTS.get(key, 0) + 1
    _ATTEMPTS[key] = attempt

    # Transient: a downstream warehouse service that is down / flaky.
    if sku.startswith("DOWN"):
        return transient(
            "warehouse_unavailable",
            "Warehouse inventory service is unavailable (HTTP 503).",
            retry_after_ms=400,
            attempted=args,
        )
    if sku.startswith("FLAKY") and attempt <= _FLAKY_RECOVER_AFTER:
        return transient(
            "warehouse_timeout",
            f"Warehouse inventory service timed out (attempt {attempt}).",
            retry_after_ms=300,
            attempted=args,
        )

    # Valid query, no stock here. This is a SUCCESS, not a failure.
    if region in _NO_STOCK_REGIONS:
        return empty_result(
            query={"sku": sku, "region": region},
            note=("Valid query: this region currently carries no stock for this "
                  "SKU. This is a successful empty result, NOT an access error."),
        )

    units = 25 + (sum(ord(c) for c in sku) % 75)
    return success_result({"sku": sku, "region": region, "availableUnits": units})


def do_place_order(args: dict[str, Any]) -> Outcome:
    sku = (args.get("sku") or "").strip()
    region = (args.get("region") or "").strip().upper()
    customer_id = (args.get("customer_id") or "").strip()
    quantity = args.get("quantity")

    if not _valid_sku(sku):
        return validation(
            "invalid_sku",
            f"SKU {sku!r} is malformed; expected a value like 'WIDGET-100'.",
            attempted=args,
            remediation="Provide a SKU shaped <ALNUM>-<ALNUM>.",
        )
    if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
        return validation(
            "invalid_quantity",
            f"quantity must be a positive integer; got {quantity!r}.",
            attempted=args,
            remediation="Send a positive integer quantity.",
        )
    if not customer_id:
        return validation(
            "missing_customer", "customer_id is required.", attempted=args,
            remediation="Provide the ordering customer's account id.",
        )

    # Permission: caller isn't authorized to order. Retrying as the same
    # identity will never succeed.
    if customer_id.startswith("guest-"):
        return permission(
            "not_authorized",
            "This account is not authorized to place B2B orders.",
            attempted={"customer_id": customer_id},
            remediation=("Ask the customer to complete B2B onboarding, or retry "
                         "with an authorized account id."),
        )

    # Business: policy says no. Non-retryable; phrased for a customer.
    if region in _EMBARGOED_REGIONS:
        return business(
            "region_not_serviceable",
            f"We're currently unable to ship orders to region {region}, so this "
            "order can't be placed.",
            attempted=args,
            remediation="Choose a serviceable shipping region, or contact support.",
        )
    if quantity > _MAX_ORDER_UNITS:
        return business(
            "order_limit_exceeded",
            f"This order of {quantity} units exceeds the {_MAX_ORDER_UNITS}-unit "
            "limit for a single order on this account.",
            attempted=args,
            remediation=("Split it into orders of at most "
                         f"{_MAX_ORDER_UNITS} units, or ask your account manager "
                         "to raise the limit."),
        )

    token = sum(ord(c) for c in f"{sku}{region}{customer_id}{quantity}") % 1_000_000
    return success_result({
        "orderId": f"ORD-{token:06d}",
        "sku": sku,
        "quantity": quantity,
        "region": region,
        "customerId": customer_id,
        "status": "confirmed",
    })


# ----------------------------------------------------------------------------
# MCP tool wrappers + server
# ----------------------------------------------------------------------------
_CHECK_INVENTORY_DESC = (
    "Check available inventory for a SKU in a region. On success returns "
    "{availableUnits}. A successful query with no stock returns "
    "{matchCount: 0} — that is NOT an error. On failure returns isError:true "
    "with a JSON body carrying errorCategory (transient|validation), "
    "isRetryable, description, and (for transient) retryAfterMs."
)

_PLACE_ORDER_DESC = (
    "Place an order for a SKU. On failure returns isError:true with a JSON body "
    "carrying errorCategory (validation|business|permission), isRetryable "
    "(always false for these), a customer-friendly description, and remediation. "
    "Business/permission errors must NOT be retried — relay the description "
    "instead."
)


# Fully-qualified MCP tool names (mcp__<server>__<tool>) — plain strings, so
# the coordinator can list them in allowed_tools without importing the SDK.
FULFILLMENT_TOOLS = [
    "mcp__fulfillment__check_inventory",
    "mcp__fulfillment__place_order",
]


def build_fulfillment_server():
    """Build the in-process MCP server. The Claude Agent SDK is imported HERE,
    lazily, so importing this module for its pure logic (as recovery.py does)
    never touches the SDK."""
    from claude_agent_sdk import tool, create_sdk_mcp_server

    @tool("check_inventory", _CHECK_INVENTORY_DESC, {"sku": str, "region": str})
    async def check_inventory(args: dict[str, Any]) -> dict[str, Any]:
        return do_check_inventory(args).to_mcp()

    @tool(
        "place_order",
        _PLACE_ORDER_DESC,
        {"sku": str, "quantity": int, "region": str, "customer_id": str},
    )
    async def place_order(args: dict[str, Any]) -> dict[str, Any]:
        return do_place_order(args).to_mcp()

    return create_sdk_mcp_server(
        name="fulfillment", version="1.0.0", tools=[check_inventory, place_order],
    )
