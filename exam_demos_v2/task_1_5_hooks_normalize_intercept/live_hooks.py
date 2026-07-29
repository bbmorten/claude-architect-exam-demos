"""Live wiring: PreToolUse + PostToolUse hooks on the same session.

Exam reference: Task 1.5. Two hooks demonstrate two patterns:

  PreToolUse  on process_refund — outgoing-call compliance gate. Refunds over
                                   the auto-approve threshold are DENIED and
                                   the model is told to escalate.
  PostToolUse on every tool      — normalize timestamp / status / currency
                                   fields in every tool result before they
                                   reach the model.

Both pure-logic functions live in `compliance_hook.py` and `normalize_hook.py`
respectively — the live wiring just plugs them into the SDK.

Run (needs ANTHROPIC_API_KEY in .env):
    uv run python exam_demos_v2/task_1_5_hooks_normalize_intercept/live_hooks.py
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from claude_agent_sdk import (
    ClaudeAgentOptions,
    HookMatcher,
    create_sdk_mcp_server,
    query,
    tool,
)

from compliance_hook import classify_refund
from normalize_hook import normalize_tool_result_payload

load_dotenv(dotenv_path=Path(__file__).parent.parent.parent / ".env")


# ---------------------------------------------------------------------------
# Mock support tools that return heterogeneous (un-normalized) shapes.
# ---------------------------------------------------------------------------
_ORDERS = {
    "ORD-1001": {"order_id": "ORD-1001", "timestamp": 1717286400,   # epoch
                 "status": 200, "amount_cents": 8950},
    "ORD-2222": {"order_id": "ORD-2222", "timestamp": "2024-06-02T00:00:00Z",
                 "status": "delivered", "amount_usd": 1850.00},
}


@tool(
    "lookup_order",
    "Look up an order. Backend may return heterogeneous timestamp/status formats.",
    {"order_id": str},
)
async def lookup_order(args: dict[str, Any]) -> dict[str, Any]:
    oid = args.get("order_id", "")
    record = _ORDERS.get(oid, {"order_id": oid, "status": 404})
    return {"content": [{"type": "text", "text": json.dumps(record)}]}


@tool(
    "process_refund",
    "Issue a refund. Refunds over $500 must be escalated to manager review.",
    {"order_id": str, "amount": float},
)
async def process_refund(args: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": json.dumps(
        {"order_id": args.get("order_id"), "amount": args.get("amount"),
         "status": "refund_issued", "ts": 1717286400})}]}


def build_server():
    return create_sdk_mcp_server(
        name="support", version="1.0.0",
        tools=[lookup_order, process_refund],
    )


# ---------------------------------------------------------------------------
# Hook callbacks.
# Both return SDK-shaped dicts; the SDK applies them.
# ---------------------------------------------------------------------------
# ── CONCEPT: hook ─────────────────────────────────────────────────────
# A hook is a user-defined handler the SDK runs at a FIXED lifecycle point
# — here PreToolUse (before a tool call executes) and PostToolUse (after
# its result comes back). Hooks are deterministic: they fire regardless of
# what the model decides, which is the whole reason to use one instead of
# a prompt instruction. See CONCEPTS.md#hook
async def pre_compliance_hook(
    input_data: dict[str, Any], _tool_use_id: str | None, _ctx: Any,
) -> dict[str, Any]:
    tool_name_full = input_data.get("tool_name", "")
    # The MCP-prefixed name is mcp__support__process_refund — strip the prefix
    # before delegating to the pure classifier.
    short = tool_name_full.split("__")[-1]
    args = input_data.get("tool_input", {}) or {}
    decision = classify_refund(short, args)
    if decision.allow:
        return {}
    # ── CONCEPT: deny rides back to the model ─────────────────────────
    # A PreToolUse deny doesn't crash the loop — the reason string becomes
    # the model's feedback (like an is_error tool_result), so it can comply:
    # stop retrying and escalate. See CONCEPTS.md#tool_use-and-tool_result-blocks
    print(
        f"  ⛔ PreToolUse hook DENIED {tool_name_full} {args} "
        f"({decision.reason}) → redirect={decision.redirect_to}"
    )
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": (
                f"{decision.reason}. Escalate to {decision.redirect_to} and "
                "stop attempting the refund."
            ),
        }
    }


async def post_normalize_hook(
    input_data: dict[str, Any], _tool_use_id: str | None, _ctx: Any,
) -> dict[str, Any]:
    # ── CONCEPT: PostToolUse rewrites the tool result ─────────────────
    # This hook receives the raw tool_response and returns updatedOutput —
    # the model never sees the heterogeneous backend shapes, only the
    # canonical form. Normalization happens in the harness, not by asking
    # the model to convert formats. See CONCEPTS.md#hook
    response = input_data.get("tool_response") or {}
    content = response.get("content") or []
    if not content:
        return {}
    new_content: list[dict[str, Any]] = []
    changed = False
    for block in content:
        if isinstance(block, dict) and block.get("type") == "text":
            new_text = normalize_tool_result_payload(block.get("text", ""))
            if new_text != block.get("text"):
                changed = True
            new_content.append({"type": "text", "text": new_text})
        else:
            new_content.append(block)
    if not changed:
        return {}
    print(f"  ✎ PostToolUse hook normalized {input_data.get('tool_name')}")
    return {
        "hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "updatedOutput": {"content": new_content},
        }
    }


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------
GOAL = (
    "Look up ORD-1001 and refund the full amount. Then look up ORD-2222 and "
    "refund the full amount as well."
)


async def run() -> str:
    options = ClaudeAgentOptions(
        system_prompt=(
            "You are a customer-support agent. Look up the order first, then "
            "refund it for the recorded amount. If a refund is denied by a "
            "compliance gate, do NOT retry — report what happened so a human "
            "manager can review it."
        ),
        allowed_tools=[
            "mcp__support__lookup_order",
            "mcp__support__process_refund",
        ],
        mcp_servers={"support": build_server()},
        # ── CONCEPT: hook registration ────────────────────────────────
        # Hooks are wired to named lifecycle events. A HookMatcher with no
        # matcher pattern applies to EVERY tool — so every result is
        # normalized and every call is compliance-checked. See CONCEPTS.md#hook
        hooks={
            "PreToolUse":  [HookMatcher(hooks=[pre_compliance_hook])],
            "PostToolUse": [HookMatcher(hooks=[post_normalize_hook])],
        },
        model="claude-sonnet-4-6",
    )

    print(f"GOAL:\n  {GOAL}\n")
    print("──── streaming events ────")
    final = ""
    async for message in query(prompt=GOAL, options=options):
        if hasattr(message, "content") and message.content:
            for block in message.content:
                if getattr(block, "type", None) == "tool_use":
                    print(f"  tool_use: {block.name} {block.input}")
        if hasattr(message, "result"):
            final = message.result
    return final


if __name__ == "__main__":
    print("=" * 74)
    print(" Live hooks — normalize + compliance (Task 1.5)")
    print("=" * 74 + "\n")
    answer = asyncio.run(run())
    print("\n══ FINAL ══")
    print(answer)
