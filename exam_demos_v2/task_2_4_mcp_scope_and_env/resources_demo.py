"""An in-process MCP server that exposes BOTH a resource (an `issues`
catalog) and a tool (`issue_get`) — the pattern for "tell the agent what
exists, then let it fetch what it wants".

Two modes:

  --offline (default)  Prints what WOULD be exposed (resource URIs +
                        descriptions, tool names + schemas). NO API key
                        needed, no SDK launched. The function that builds
                        the catalog is pure, so this path also imports
                        nothing from the Claude SDK at top level.
  --live                Spins up a ClaudeAgentOptions session that mounts
                        this server in-process and asks Claude to pick an
                        issue to triage. Requires ANTHROPIC_API_KEY.

Run:
    uv run python exam_demos_v2/task_2_4_mcp_scope_and_env/resources_demo.py
    uv run python exam_demos_v2/task_2_4_mcp_scope_and_env/resources_demo.py --live
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent.parent.parent / ".env")


# ── Pure catalog data (no SDK) ─────────────────────────────────────────────
@dataclass(frozen=True)
class Issue:
    id: str
    title: str
    state: str
    labels: tuple[str, ...]
    body: str


_ISSUES: dict[str, Issue] = {
    "ISS-101": Issue(
        "ISS-101",
        "Login flow hangs on /auth callback when cookie is missing",
        "open", ("bug", "auth", "p1"),
        "Steps: 1) clear cookies 2) hit /auth/callback. Page hangs ~30s.",
    ),
    "ISS-102": Issue(
        "ISS-102",
        "Add CSV export to reports page",
        "open", ("feature", "reports"),
        "Customer asked for a downloadable CSV next to the existing PDF link.",
    ),
    "ISS-103": Issue(
        "ISS-103",
        "Flaky test: tests/integration/test_billing.py::test_dunning",
        "open", ("test", "flaky", "billing"),
        "Fails ~1 in 10 runs; suspected race in the dunning scheduler.",
    ),
    "ISS-104": Issue(
        "ISS-104",
        "404 on docs deep links after the site relaunch",
        "closed", ("docs", "regression"),
        "Fixed by adding a redirect rule; closed.",
    ),
}


# ── CONCEPT: MCP resource (content catalog) ────────────────────────────────
# An MCP server can expose RESOURCES — content catalogs the model can read —
# alongside TOOLS (actions it invokes). This function builds the catalog
# payload: it tells the agent WHAT EXISTS without the agent spending
# exploratory tool calls to discover it. Read-only, enumerable, cacheable.
# See CONCEPTS.md#mcp-tools-vs-mcp-resources
def catalog_summary() -> list[dict[str, Any]]:
    """Return the resource's list payload — id, title, state, labels only.

    Bodies are excluded on purpose: the catalog is for picking, not reading.
    """
    return [
        {"id": iss.id, "title": iss.title, "state": iss.state,
         "labels": list(iss.labels)}
        for iss in _ISSUES.values()
    ]


# ── CONCEPT: MCP tool (action) ─────────────────────────────────────────────
# The complementary half: fetching ONE full body on demand is a TOOL — a
# per-call lookup the MODEL decides to invoke, keyed by the id it picked
# from the catalog. Tools act; resources inform. The same server should
# usually expose both. See CONCEPTS.md#mcp-tools-vs-mcp-resources
def issue_get(issue_id: str) -> dict[str, Any]:
    iss = _ISSUES.get(issue_id)
    if iss is None:
        return {"ok": False, "error": "not_found", "id": issue_id}
    return {"ok": True, **asdict(iss), "labels": list(iss.labels)}


# ── Offline preview (what WOULD be exposed) ────────────────────────────────
def _print_offline() -> None:
    print("=" * 74)
    print(" issue_catalog MCP — OFFLINE preview of what would be exposed")
    print("=" * 74)
    print("\nRESOURCE  uri = mcp+issue_catalog://issues")
    print("          name = 'issues'")
    print("          description = 'Open issues currently in the queue, with id, title,")
    print("                         state, and labels. Pick one and use `issue_get` to")
    print("                         pull its full body.'")
    print("          contents (list-style payload):\n")
    print(json.dumps(catalog_summary(), indent=2))
    print("\nTOOL      name = 'issue_get'")
    print("          description = 'Fetch the full body and metadata of ONE issue by id.'")
    print("          input_schema = {'issue_id': str}")
    print("          example call: issue_get('ISS-101') →")
    print(json.dumps(issue_get("ISS-101"), indent=2))
    print(
        "\nNote the split:\n"
        "  • The CATALOG (every-id-+-title-+-state-+-labels) is a RESOURCE — it's\n"
        "    enumerable, read-only, and cacheable. The agent sees it once at the\n"
        "    start of the session, picks an issue, and goes.\n"
        "  • Pulling ONE full body on demand is a TOOL. It's a per-call lookup\n"
        "    keyed by the id the agent picked from the catalog.\n"
        "\nThis split avoids the anti-pattern where the agent calls list_issues()\n"
        "on every turn just to remember what's available."
    )


# ── Live MCP server + agent run ────────────────────────────────────────────
def build_server():
    """Build the in-process MCP server. The Claude SDK is imported HERE,
    lazily, so the offline preview path never touches it."""
    from claude_agent_sdk import tool, create_sdk_mcp_server

    # ── CONCEPT: MCP server + tool naming ──────────────────────────────────
    # MCP is the open standard for connecting an agent to external tools and
    # data. This server is registered under the name "issue_catalog", so its
    # tools surface to the model as mcp__issue_catalog__list_issues and
    # mcp__issue_catalog__issue_get — the mcp__<server>__<tool> convention
    # that keeps every tool's origin unambiguous.
    # See CONCEPTS.md#mcp-model-context-protocol

    @tool(
        "issue_get",
        "Fetch the full body and metadata of ONE issue by id (e.g. 'ISS-101').",
        {"issue_id": str},
    )
    async def _issue_get(args: dict[str, Any]) -> dict[str, Any]:
        return {"content": [{"type": "text", "text": json.dumps(issue_get(args["issue_id"]))}]}

    # The catalog is exposed as a TOOL too here ("list_issues") because the
    # SDK's create_sdk_mcp_server API surfaces tools first; a real server
    # that wants to be cache-friendly would publish it as a true resource.
    # The distinction this demo teaches is in `tool_vs_resource.md`.
    @tool(
        "list_issues",
        "Catalog of open issues (id, title, state, labels — bodies excluded).",
        {},
    )
    async def _list_issues(_args: dict[str, Any]) -> dict[str, Any]:
        return {"content": [{"type": "text", "text": json.dumps(catalog_summary())}]}

    return create_sdk_mcp_server(name="issue_catalog", version="1.0.0",
                                  tools=[_list_issues, _issue_get])


async def _live() -> None:
    from claude_agent_sdk import ClaudeAgentOptions, query

    server = build_server()
    options = ClaudeAgentOptions(
        system_prompt=(
            "You are an issue triager. Use the `list_issues` tool to see what's "
            "open, pick ONE high-priority bug, then use `issue_get` to pull its "
            "full body. Report a one-sentence triage plan."
        ),
        mcp_servers={"issue_catalog": server},
        model="claude-haiku-4-5",
    )

    async for message in query(
        prompt="Triage the highest-priority open bug.",
        options=options,
    ):
        if hasattr(message, "result") and message.result:
            print(f"\n── FINAL ──\n{message.result}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="Run the live SDK demo.")
    ap.add_argument("--serve", action="store_true",
                    help="Internal: run as a stdio MCP server (used by .mcp.json).")
    args = ap.parse_args()

    if args.serve:
        # When invoked by an .mcp.json entry, we'd run a real stdio server here.
        # For this teaching demo we just print a marker line and exit cleanly
        # rather than block the parent process indefinitely.
        print(json.dumps({"ok": True, "mode": "serve",
                          "tools": ["list_issues", "issue_get"]}))
        return 0
    if args.live:
        if not os.getenv("ANTHROPIC_API_KEY"):
            print("ANTHROPIC_API_KEY not set; refusing to run --live.", file=sys.stderr)
            return 2
        asyncio.run(_live())
        return 0
    _print_offline()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
