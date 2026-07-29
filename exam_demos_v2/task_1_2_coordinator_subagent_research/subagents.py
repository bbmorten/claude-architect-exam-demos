"""Subagent definitions for the hub-and-spoke research topology.

These `AgentDefinition` objects are imported by `coordinator.py`. They are NOT
imported by `offline_topology.py` — the offline driver never touches the SDK.

Three specialised roles, each with a narrow tool surface:

  searcher    — read-only investigation. Finds primary sources for one sector.
                (In a real deployment this would have a web-search MCP; here
                the tool surface is just Read/Grep/Glob to keep the demo
                self-contained.)
  analyzer    — distils the sources into structured claims with attribution.
  synthesizer — merges findings from all sectors into a final report; the
                ONLY agent allowed to compose the cross-sector picture.
"""

from __future__ import annotations

from claude_agent_sdk import AgentDefinition

# ── CONCEPT: subagent ─────────────────────────────────────────────────
# An AgentDefinition is a subagent: a specialised assistant with its OWN
# fresh context window, its own system prompt (`prompt`), and a restricted
# `tools` list. It does not see the coordinator's conversation — it knows
# only what its Task prompt says — and the `tools` list is the security
# boundary: Read/Grep/Glob means it literally cannot write or run commands.
# See CONCEPTS.md#subagent
SEARCHER = AgentDefinition(
    description=(
        "Sector-scoped researcher. Given a single creative-industries sector "
        "(visual arts / music / writing / film / performing arts / design), "
        "finds and summarises primary sources about how the topic is affecting "
        "that sector."
    ),
    prompt=(
        "You are a sector-scoped researcher. The coordinator will hand you a "
        "single sector and a topic. Stay scoped to THAT sector — do NOT drift "
        "into adjacent sectors. Return a compact summary with 3-5 distinct "
        "findings, each phrased so the analyzer can attach a citation to it. "
        "If you find nothing, say so explicitly — do not fill the gap with "
        "speculation."
    ),
    tools=["Read", "Grep", "Glob"],
    model="sonnet",
)

ANALYZER = AgentDefinition(
    description=(
        "Structures a sector researcher's findings into claims with attribution "
        "metadata (source, date, evidence type). Never composes the cross-sector "
        "picture — that's the synthesizer's job."
    ),
    prompt=(
        "You receive raw findings from a sector researcher. Convert each finding "
        "into a structured claim with: {claim, source, date, evidence_type}. "
        "Stay within the sector you were given. Do NOT speculate about other "
        "sectors. If a finding can't be attributed, mark it as unattributed."
    ),
    tools=["Read", "Grep", "Glob"],
    model="sonnet",
)

SYNTHESIZER = AgentDefinition(
    description=(
        "Cross-sector synthesizer. ONLY agent allowed to compose the final "
        "report covering multiple creative-industries sectors at once. "
        "Preserves per-sector attribution rather than mashing claims together."
    ),
    prompt=(
        "You receive structured per-sector claim bundles from the analyzers. "
        "Produce a final report whose structure is ONE BULLET PER SECTOR — even "
        "if a sector had nothing to report, say 'no findings'. Preserve "
        "attribution. Do NOT silently drop a sector. If two sectors disagree, "
        "flag the disagreement instead of picking a winner."
    ),
    tools=["Read", "Grep", "Glob"],
    model="sonnet",
)
