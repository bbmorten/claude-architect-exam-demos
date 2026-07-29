"""Live demo: a coordinator + a fulfillment subagent that recover from
structured MCP errors LOCALLY, escalating to the coordinator only what they
can't fix (Claude Agent SDK).

Topology
--------
  Coordinator (opus)  ── delegates via the Agent tool ──▶  fulfillment (sonnet)
                                                              │ mcp_servers=["fulfillment"]
                                                              ▼
                                              in-process `fulfillment` MCP server
                                              (check_inventory, place_order)

The subagent's whole job is to apply the recovery contract from `recovery.py`,
but as a *prompt* instead of Python: it reads the JSON metadata each tool
returns (errorCategory, isRetryable, retryAfterMs, description, remediation)
and reacts accordingly —

  transient   → retry locally with backoff; only escalate if it never clears,
                and then with the full list of what it attempted.
  validation  → fix the input if it can; never blind-retry the same input.
  business    → never retry; relay the customer-friendly description.
  permission  → never retry; report that authorization is needed.
  empty       → a successful "no matches", NOT a failure. Report and move on.

Because each subagent runs in its own context window, the coordinator never
even sees the transient retries that resolved locally — it only receives the
final, de-noised report. That isolation is the point.

Requires (same prerequisites as every demo in this repo):
    uv sync                                    # installs claude-agent-sdk
    npm install -g @anthropic-ai/claude-code   # the SDK shells out to this
    ANTHROPIC_API_KEY in the project .env

Run:
    uv run python structured_errors_demo/coordinator.py

For a version that needs no API key (the policy alone, offline) see recovery.py.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from dotenv import load_dotenv

from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions, query

from mock_mcp import build_fulfillment_server, FULFILLMENT_TOOLS

load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env")

COORDINATOR_MODEL = "claude-opus-4-7"


FULFILLMENT_AGENT = AgentDefinition(
    description=(
        "Order-fulfillment specialist. Checks inventory and places orders via "
        "the fulfillment MCP tools. Recovers from transient tool failures on its "
        "own and reports only what it could not resolve."
    ),
    prompt=(
        "You are a fulfillment specialist. You carry out inventory checks and "
        "order placement using the `mcp__fulfillment__*` tools.\n\n"
        "Every tool failure comes back as isError:true with a JSON body. ALWAYS "
        "read that body — `errorCategory`, `isRetryable`, `retryAfterMs`, "
        "`description`, `remediation` — and let it drive your reaction. Do NOT "
        "guess from the wording. Apply this contract exactly:\n\n"
        "  • errorCategory=transient (isRetryable true): a service hiccup. WAIT "
        "the suggested retryAfterMs, then call the SAME tool again with the SAME "
        "arguments. Retry up to 3 attempts total. If it succeeds, behave as if "
        "the failure never happened. If it STILL fails after 3 attempts, stop "
        "retrying and report it as unresolved — include exactly what you "
        "attempted (tool, arguments, number of attempts) and any partial "
        "results you did get.\n"
        "  • errorCategory=validation (isRetryable false): the INPUT is wrong. "
        "Do not resend the same arguments. If the fix is obvious from your task, "
        "correct it and call once more; otherwise report which field is invalid "
        "and the remediation.\n"
        "  • errorCategory=business (isRetryable false): a policy rejected it "
        "(limit, embargo, etc.). NEVER retry. Relay the `description` verbatim — "
        "it is written for the customer — plus the remediation.\n"
        "  • errorCategory=permission (isRetryable false): not authorized. NEVER "
        "retry with the same identity. Report that authorization is required and "
        "the remediation.\n\n"
        "EMPTY RESULTS ARE NOT FAILURES. A successful response with "
        "`matchCount: 0` means the query worked and simply found nothing — report "
        "it as 'no matches' and move on. Never retry or escalate an empty result; "
        "treat it as a completed step. Only isError:true responses are failures.\n\n"
        "Resolve everything you can locally. Escalate to your caller ONLY what "
        "you could not resolve, and when you do, say what you attempted and "
        "include any partial results. End with a per-step summary: for each step, "
        "its status (done / no-matches / cannot-complete / unresolved-after-"
        "retries) and a one-line reason."
    ),
    tools=[*FULFILLMENT_TOOLS],
    model="sonnet",
    mcpServers=["fulfillment"],
)


COORDINATOR_PROMPT = (
    "You are a fulfillment coordinator. You own the customer's request and "
    "delegate the actual inventory/order work to the `fulfillment` subagent — "
    "you do NOT call the fulfillment tools yourself. The subagent recovers from "
    "transient tool failures on its own, so trust it to retry those; you only "
    "need to handle what it escalates.\n\n"
    "Produce a final report with four clearly labelled buckets:\n"
    "  COMPLETED            — steps that succeeded (include the key result).\n"
    "  NO MATCHES           — successful queries that found nothing (NOT errors).\n"
    "  CANNOT COMPLETE      — permanent failures (business/permission/validation); "
    "give the customer-friendly reason and what they can do.\n"
    "  UNRESOLVED (RETRIED) — transient failures the subagent retried but could "
    "not clear; note what was attempted.\n\n"
    "Phrase the CANNOT COMPLETE items so they can be read straight to a customer."
)


GOAL = (
    "Handle this customer request, step by step:\n"
    "  1. Check inventory for SKU FLAKY-07 in region EU.\n"
    "  2. Check inventory for SKU WIDGET-100 in region XX.\n"
    "  3. Place an order for 5 units of WIDGET-100 in region US for customer biz-42.\n"
    "  4. Place an order for 2000 units of WIDGET-100 in region US for customer biz-42.\n"
    "  5. Place an order for 5 units of WIDGET-100 in region US for customer guest-9.\n"
    "  6. Check inventory for SKU DOWN-01 in region US.\n"
    "Delegate the work to the fulfillment subagent and then report back."
)


async def run() -> str:
    options = ClaudeAgentOptions(
        system_prompt=COORDINATOR_PROMPT,
        allowed_tools=["Agent"],  # delegation only — the subagent owns the tools
        agents={"fulfillment": FULFILLMENT_AGENT},
        mcp_servers={"fulfillment": build_fulfillment_server()},
        model=COORDINATOR_MODEL,
    )

    print(f"GOAL:\n{GOAL}\n")
    print("──── streaming events ────")

    final = ""
    async for message in query(prompt=GOAL, options=options):
        if hasattr(message, "content") and message.content:
            for block in message.content:
                btype = getattr(block, "type", None)
                if btype == "tool_use" and block.name in ("Agent", "Task"):
                    print(f"  → delegating to: {block.input.get('subagent_type')}")
                elif btype == "tool_use" and block.name in FULFILLMENT_TOOLS:
                    print(f"  · tool_use: {block.name} {block.input}")
        if hasattr(message, "result"):
            final = message.result
    return final


if __name__ == "__main__":
    print("=" * 74)
    print(" Coordinator + fulfillment subagent — structured-error recovery")
    print("=" * 74 + "\n")
    answer = asyncio.run(run())
    print("\n══ COORDINATOR FINAL REPORT ══\n")
    print(answer)
