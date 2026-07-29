"""Synthesis-time coverage annotation — disclose what's missing, not paper over it.

Task 5.3 companion: when one subagent fails and siblings succeed, the
coordinator should NOT silently drop the missing subtopic. The synthesized
report must annotate, per subtopic, whether the coverage is well-supported or
contains a gap due to unavailable source — and if a gap, name what was tried.

Pure Python. Offline:

    uv run python exam_demos_v2/task_5_3_error_propagation_multiagent/synthesis_coverage.py
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Status = Literal["well_supported", "partial", "gap_unavailable_source"]


# ── CONCEPT: coverage annotation (provenance for gaps) ────────────────────
# Provenance maps claims back to sources; coverage annotation is its mirror
# image for what's MISSING: each requested subtopic gets labeled
# well-supported, partial, or gap — turning unknown unknowns into known
# unknowns. See CONCEPTS.md#provenance
@dataclass(frozen=True)
class SubagentFinding:
    subtopic: str
    sources_used: list[str]   # empty list = gap
    failure_note: str | None = None  # describes WHY the gap exists, if so


@dataclass(frozen=True)
class CoverageRow:
    subtopic: str
    status: Status
    detail: str


def annotate_coverage(
    subtopics_requested: list[str], findings: list[SubagentFinding]
) -> list[CoverageRow]:
    by_topic = {f.subtopic: f for f in findings}
    rows: list[CoverageRow] = []
    for t in subtopics_requested:
        f = by_topic.get(t)
        if f is None:
            rows.append(CoverageRow(t, "gap_unavailable_source",
                                    "no subagent assigned to this subtopic"))
            continue
        if not f.sources_used:
            note = f.failure_note or "no sources returned"
            rows.append(CoverageRow(t, "gap_unavailable_source", note))
            continue
        if len(f.sources_used) == 1:
            rows.append(CoverageRow(t, "partial",
                                    f"single source: {f.sources_used[0]}"))
        else:
            rows.append(CoverageRow(t, "well_supported",
                                    f"{len(f.sources_used)} sources"))
    return rows


def render_report(rows: list[CoverageRow]) -> str:
    icons = {"well_supported": "[OK]", "partial": "[~ ]", "gap_unavailable_source": "[!!]"}
    out = ["Coverage report", "-" * 70]
    for r in rows:
        out.append(f"  {icons[r.status]}  {r.subtopic:<40}  {r.detail}")
    well = sum(1 for r in rows if r.status == "well_supported")
    part = sum(1 for r in rows if r.status == "partial")
    gap = sum(1 for r in rows if r.status == "gap_unavailable_source")
    out.append("-" * 70)
    out.append(f"  well_supported={well}  partial={part}  gaps={gap}")
    return "\n".join(out)


def main() -> None:
    requested = [
        "creative industries policy in Brazil",
        "creative industries policy in Japan",
        "creative industries policy in Vanuatu",
        "creative industries policy in Antarctica",
        "creative industries policy in Kenya",
    ]
    # ── CONCEPT: access failure vs. valid empty result ─────────────────────
    # Vanuatu and Antarctica both render as gaps, but the failure_note keeps
    # them distinct: a backend timeout (worth retrying) vs. a search that
    # succeeded and found nothing (not worth retrying).
    # See CONCEPTS.md#structured-tool-errors-and-iserror
    findings = [
        SubagentFinding("creative industries policy in Brazil",
                        sources_used=["minc.gov.br", "unesco.org", "wipo.int"]),
        SubagentFinding("creative industries policy in Japan",
                        sources_used=["bunka.go.jp", "meti.go.jp"]),
        SubagentFinding("creative industries policy in Vanuatu",
                        sources_used=[],
                        failure_note="search backend timed out 3x; sibling subagents proceeded"),
        SubagentFinding("creative industries policy in Antarctica",
                        sources_used=[],
                        failure_note="valid empty result — no documented policy exists"),
        SubagentFinding("creative industries policy in Kenya",
                        sources_used=["kecobo.go.ke"]),
    ]
    rows = annotate_coverage(requested, findings)
    print("=" * 70)
    print(" Synthesis-time coverage annotation")
    print("=" * 70)
    print(render_report(rows))

    print("\n--- WHY THIS MATTERS ---")
    print("  Without annotation, a synthesized report reads as a flat narrative —")
    print("  the reader CANNOT tell which sections are well-sourced vs. which")
    print("  silently dropped because a backend failed. Explicit per-subtopic")
    print("  status turns 'unknown unknowns' into 'known unknowns' — and lets")
    print("  the user decide whether to ask for a follow-up pass on the gaps.")
    print()
    print("  Also: a TRUE empty result (Antarctica) is rendered differently")
    print("  from a search-backend failure (Vanuatu) — both are 'gaps' to the")
    print("  user but only one is worth retrying.")


if __name__ == "__main__":
    main()
