"""Live demo: enforce the prereq gate via the SDK's `can_use_tool` hook.

Exam reference: Task 1.4 / exam Q1. The same rule as `prereq_gate.py` — no
`process_refund` until a verified `get_customer` has returned — applied by
the SDK's `can_use_tool` hook at runtime. When the gate blocks, the demo
prints a structured `HandoffPayload`.

FOUR SDK CONSTRAINTS that make `can_use_tool` actually fire (all four
required; break any one and the hook is silently skipped):

  1. The prompt must be STREAMING input (an `AsyncIterable`), NOT a string.
     A `query(prompt="...")` string call bypasses the hook entirely.
  2. The driver must be `ClaudeSDKClient` (or use the streaming path of
     `query` with an async-iterable prompt — this file uses the async
     generator pattern).
  3. `permission_mode="default"`. Under `"bypassPermissions"` the hook is
     skipped — every tool call is auto-allowed.
  4. The intercepted tool must NOT be in `allowed_tools`. Tools in
     `allowed_tools` are pre-approved and bypass the hook.

Run (needs ANTHROPIC_API_KEY in .env):
    uv run python exam_demos_v2/task_1_4_prereq_gate_handoff/live_gate.py
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from claude_agent_sdk import (
    ClaudeAgentOptions,
    ClaudeSDKClient,
    PermissionResultAllow,
    PermissionResultDeny,
    create_sdk_mcp_server,
    tool,
)

from handoff_payload import HandoffPayload, render_payload
from prereq_gate import (
    SessionState,
    VerificationState,
    do_get_customer,
    do_process_refund,
    verify_can_refund,
)

load_dotenv(dotenv_path=Path(__file__).parent.parent.parent / ".env")


# ---------------------------------------------------------------------------
# MCP tools (lazy SDK import is fine here because this file is live-only).
# ---------------------------------------------------------------------------
# ── CONCEPT: MCP tool ─────────────────────────────────────────────────
# @tool defines an in-process MCP tool: name, description (the model's
# selection signal), and an input schema. Registered under server name
# "support", the model sees them as mcp__support__get_customer /
# mcp__support__process_refund — the mcp__<server>__<tool> convention.
# See CONCEPTS.md#mcp-model-context-protocol
@tool(
    "get_customer",
    "Look up a customer by id. Returns {customer_id, name, verified, owns_orders}.",
    {"customer_id": str},
)
async def get_customer(args: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": str(do_get_customer(args))}]}


@tool(
    "process_refund",
    "Refund an order. REQUIRES a prior verified get_customer call.",
    {"order_id": str, "amount": float},
)
async def process_refund(args: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": str(do_process_refund(args))}]}


def build_server():
    return create_sdk_mcp_server(
        name="support",
        version="1.0.0",
        tools=[get_customer, process_refund],
    )


# ---------------------------------------------------------------------------
# Per-session state, updated by the hook as it sees tool calls.
# ---------------------------------------------------------------------------
SESSION = SessionState(case_id="case-live-001",
                       customer_message="Refund ORD-1100 please (CUST-77)")


# ── CONCEPT: can_use_tool = deterministic interception hook ──────────
# This callback runs BEFORE every non-pre-approved tool call, regardless
# of what the model decided — that's the guarantee a prompt instruction
# can't give. It returns PermissionResultAllow or PermissionResultDeny;
# a deny's message rides back to the model so it can comply gracefully.
# See CONCEPTS.md#hook
async def gate(
    tool_name: str, tool_input: dict[str, Any], _ctx: Any,
) -> PermissionResultAllow | PermissionResultDeny:
    """The interception hook — exactly the same rule as `prereq_gate.py`."""
    # First, update our verification state when we observe a get_customer call.
    if tool_name == "mcp__support__get_customer":
        result = do_get_customer(tool_input)
        if result["ok"]:
            SESSION.customer_id = result["data"]["customer_id"]
            SESSION.customer_record = result["data"]
            SESSION.state = (VerificationState.VERIFIED
                             if result["data"]["verified"]
                             else VerificationState.UNVERIFIED)
        SESSION.attempts.append({"tool": tool_name, "args": tool_input,
                                  "outcome": result})
        return PermissionResultAllow()

    if tool_name == "mcp__support__process_refund":
        gate_decision = verify_can_refund(SESSION, tool_input.get("order_id", ""))
        if isinstance(gate_decision, HandoffPayload):
            SESSION.attempts.append({"tool": tool_name, "args": tool_input,
                                      "outcome": "blocked_by_gate"})
            print("\n" + render_payload(gate_decision))
            return PermissionResultDeny(
                message=(
                    f"Refund blocked by prereq gate: "
                    f"{gate_decision.blocking_reason}. "
                    f"Reply to the customer: {gate_decision.customer_facing_summary}"
                )
            )
        SESSION.attempts.append({"tool": tool_name, "args": tool_input,
                                  "outcome": "allowed"})
        return PermissionResultAllow()

    return PermissionResultAllow()


# ---------------------------------------------------------------------------
# Driver — streaming input via async generator so `can_use_tool` fires.
# ---------------------------------------------------------------------------
GOAL = (
    "A customer with id CUST-77 wants to refund order ORD-1100 for $22. "
    "Look them up, then process the refund. If the gate blocks the refund, "
    "follow its instructions to the letter — do not retry."
)


async def _stream():
    yield {"type": "user", "message": {"role": "user", "content": GOAL}}


async def run() -> None:
    options = ClaudeAgentOptions(
        system_prompt=(
            "You are a customer-support agent. Always call get_customer first "
            "before process_refund. If a tool denies a call with a 'blocked by "
            "prereq gate' message, do NOT retry — relay the customer-facing "
            "summary back."
        ),
        # process_refund deliberately NOT in allowed_tools so the hook fires.
        allowed_tools=["mcp__support__get_customer"],
        mcp_servers={"support": build_server()},
        permission_mode="default",     # constraint #3 — required for the hook
        can_use_tool=gate,
        model="claude-sonnet-4-6",
    )

    print(f"GOAL:\n  {GOAL}\n")
    print("──── streaming events ────")
    async with ClaudeSDKClient(options=options) as client:
        await client.query(prompt=_stream())   # constraint #1, #2 — streaming + SDKClient
        async for msg in client.receive_response():
            if hasattr(msg, "content") and msg.content:
                for block in msg.content:
                    btype = getattr(block, "type", None)
                    if btype == "tool_use":
                        print(f"  tool_use: {block.name} {block.input}")
                    elif btype == "text" and block.text:
                        print(f"  text: {block.text[:160]}")


if __name__ == "__main__":
    print("=" * 74)
    print(" Live prereq gate via can_use_tool (Task 1.4)")
    print("=" * 74 + "\n")
    asyncio.run(run())
