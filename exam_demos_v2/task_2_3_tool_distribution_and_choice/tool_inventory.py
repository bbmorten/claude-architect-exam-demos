"""Tool-distribution model: which subagent gets which tools, and the
misuse rate that emerges when the inventory is too broad.

Exam Q9 scenario (Multi-Agent Research): a synthesizer subagent kept
calling `fetch_url` to re-grab pages already pulled by the searcher
subagent. The fix is to give the synthesizer a *scoped, single-purpose*
`verify_fact(url, claim)` tool instead of the broad `fetch_url`, and to
leave the heavy lifting in the searcher's inventory.

This module is pure (no SDK, no API). It exposes:

  - `Tool` and `Subagent` dataclasses.
  - Two example inventories — `BROAD_INVENTORY` (one tool surface shared
    by all subagents — the anti-pattern) and `SCOPED_INVENTORY` (each
    subagent owns only what it actually needs, with `verify_fact` scoped
    for the synthesizer).
  - `simulate_misuse_rate()` — a deterministic estimator that scores how
    often the model would pick the WRONG tool given an inventory. It uses
    two signals:
      1. Inventory breadth — more tools per subagent → more confusion.
      2. Per-tool specificity — generic tools (`fetch_url`, `search_any`)
         compete with everything; scoped tools (`verify_fact`) compete
         with nothing.

The numbers aren't a benchmark, they're a model. They illustrate why
giving the synthesizer a scoped `verify_fact` tool is preferable to
re-handing it the searcher's `fetch_url`.

Run:
    uv run python exam_demos_v2/task_2_3_tool_distribution_and_choice/tool_inventory.py
"""

from __future__ import annotations

from dataclasses import dataclass, field


# ── CONCEPT: tool ──────────────────────────────────────────────────────────
# A tool is an action the model can take, defined by a name, a description,
# and an input schema. The `specificity` field below is this demo's addition:
# a proxy for how narrowly the DESCRIPTION scopes the tool. A generic
# description plausibly matches every step; a scoped one matches exactly one
# situation — and the description is the model's primary selection signal.
# See CONCEPTS.md#tool and CONCEPTS.md#tool-description
@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    # specificity ∈ [0, 1]: 1.0 = single-purpose (verify_fact), 0.2 = generic (fetch_url).
    specificity: float


# ── CONCEPT: subagent tool inventory ───────────────────────────────────────
# A subagent is a specialized assistant with its own context window and its
# own `tools` list. That list is the security boundary (the subagent cannot
# touch anything not listed) AND a selection problem: every extra tool is
# one more candidate competing at every step, so breadth itself degrades
# selection accuracy. See CONCEPTS.md#subagent
@dataclass(frozen=True)
class Subagent:
    name: str
    role: str
    tools: tuple[Tool, ...]


@dataclass(frozen=True)
class Inventory:
    label: str
    subagents: tuple[Subagent, ...]
    notes: str = ""


# --- The tool catalog ------------------------------------------------------
SEARCH_WEB = Tool("search_web", "Web search across all indexed sources.", 0.55)
FETCH_URL = Tool(
    "fetch_url",
    "Download the raw contents of any URL. Use to pull articles, PDFs, etc.",
    0.20,
)
LOAD_DOCUMENT = Tool(
    "load_document",
    "Load a single document from a curated source list and return cleaned text.",
    0.70,
)
ANALYZE_CITATIONS = Tool(
    "analyze_citations", "Score the citation graph for a set of sources.", 0.85
)
SUMMARIZE_CHUNK = Tool(
    "summarize_chunk", "Summarize a single chunk of source material.", 0.80
)
VERIFY_FACT = Tool(
    "verify_fact",
    "Check whether a single claim is supported by a single named source.",
    0.95,
)


# --- The two inventories ---------------------------------------------------
BROAD_INVENTORY = Inventory(
    label="BROAD: every subagent gets the entire tool surface",
    subagents=(
        Subagent("searcher", "Find sources",
                 (SEARCH_WEB, FETCH_URL, LOAD_DOCUMENT, ANALYZE_CITATIONS,
                  SUMMARIZE_CHUNK, VERIFY_FACT)),
        Subagent("analyzer", "Extract claims",
                 (SEARCH_WEB, FETCH_URL, LOAD_DOCUMENT, ANALYZE_CITATIONS,
                  SUMMARIZE_CHUNK, VERIFY_FACT)),
        Subagent("synthesizer", "Compose the final report",
                 (SEARCH_WEB, FETCH_URL, LOAD_DOCUMENT, ANALYZE_CITATIONS,
                  SUMMARIZE_CHUNK, VERIFY_FACT)),
    ),
    notes=("Every subagent can do everything → the synthesizer re-fetches "
           "URLs already pulled by the searcher, and the searcher tries to "
           "synthesize. Tool selection degrades because too many options "
           "look applicable at every step."),
)


# ── CONCEPT: scoped cross-role tool ────────────────────────────────────────
# The recommended distribution: each subagent's tools mirror its role, plus
# AT MOST ONE scoped tool for the high-frequency cross-role need. The
# synthesizer legitimately needs to re-check claims — so it gets the
# single-purpose `verify_fact`, not the searcher's generic `fetch_url`.
# See CONCEPTS.md#subagent
SCOPED_INVENTORY = Inventory(
    label="SCOPED: each subagent owns only its role + one scoped cross-role tool",
    subagents=(
        Subagent("searcher", "Find sources",
                 (SEARCH_WEB, LOAD_DOCUMENT, ANALYZE_CITATIONS)),
        Subagent("analyzer", "Extract claims",
                 (LOAD_DOCUMENT, SUMMARIZE_CHUNK)),
        # The exam-Q9 fix: the synthesizer gets a SCOPED verify_fact tool
        # rather than the generic fetch_url. It can re-check one claim
        # against one source without re-running the searcher's full
        # fetch+rank pipeline.
        Subagent("synthesizer", "Compose the final report",
                 (SUMMARIZE_CHUNK, VERIFY_FACT)),
    ),
    notes=("Each subagent's tool list mirrors its role. The synthesizer has "
           "a scoped `verify_fact` for the one high-frequency cross-role "
           "need (claim verification) — it no longer reaches for the "
           "searcher's `fetch_url`."),
)


# --- The misuse-rate model -------------------------------------------------
def _subagent_misuse_rate(subagent: Subagent) -> float:
    """Estimate the fraction of tool selections this subagent will get wrong.

    Two intuitive drivers, calibrated to keep outputs in [0, 1]:
      • Breadth: each tool beyond the first 2 adds 5% confusion.
      • Specificity: the average (1 - specificity) of the inventory adds
        a generic-tool tax — generic tools compete with everything.
    """
    n = len(subagent.tools)
    breadth = max(0, n - 2) * 0.05
    if n == 0:
        return 0.0
    generic_tax = sum(1 - t.specificity for t in subagent.tools) / n * 0.5
    return min(1.0, breadth + generic_tax)


def simulate_misuse_rate(inv: Inventory) -> dict[str, float]:
    """Return {subagent_name: misuse_rate} plus an "overall" entry."""
    per = {s.name: _subagent_misuse_rate(s) for s in inv.subagents}
    per["overall"] = sum(per.values()) / len(inv.subagents) if inv.subagents else 0.0
    return per


# --- Offline demo driver ---------------------------------------------------
def _print_inventory(inv: Inventory) -> None:
    print(f"\n── {inv.label} ──")
    for s in inv.subagents:
        names = ", ".join(t.name for t in s.tools)
        print(f"  {s.name:<12} ({s.role:<22})  tools: [{names}]")
    rates = simulate_misuse_rate(inv)
    print("  estimated misuse rate:")
    for k, v in rates.items():
        print(f"     {k:<12}  {v:.0%}")
    print(f"  → {inv.notes}")


def main() -> None:
    print("=" * 74)
    print(" Tool distribution: broad vs. scoped inventories (OFFLINE)")
    print("=" * 74)
    _print_inventory(BROAD_INVENTORY)
    _print_inventory(SCOPED_INVENTORY)

    broad_overall = simulate_misuse_rate(BROAD_INVENTORY)["overall"]
    scoped_overall = simulate_misuse_rate(SCOPED_INVENTORY)["overall"]
    print("\n" + "=" * 74)
    print(f" Overall misuse rate: BROAD={broad_overall:.0%}  SCOPED={scoped_overall:.0%}  "
          f"(Δ={broad_overall - scoped_overall:+.0%})")
    print("=" * 74)
    print(
        "\nThe estimator is a model, not a benchmark. The point is structural:\n"
        "the synthesizer in the BROAD inventory has six tools competing for\n"
        "every step, half of them generic. Replacing `fetch_url` with the\n"
        "scoped `verify_fact` collapses the synthesizer's confusion to near\n"
        "zero — selection is driven by the tool that uniquely matches the step."
    )


if __name__ == "__main__":
    main()
