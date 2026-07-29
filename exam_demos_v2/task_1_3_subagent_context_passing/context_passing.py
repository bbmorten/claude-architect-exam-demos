"""Naive vs. enriched subagent prompts — pure Python, no API key.

Exam reference: Task 1.3. Subagents do NOT inherit the coordinator's context.
Whatever the subagent needs — prior findings, URLs, dates, IDs, units,
constraints — must be embedded *in the prompt the coordinator hands them*.
The naive prompt loses citations; the enriched prompt carries them.

This module renders both prompts side-by-side from the SAME source `Finding`
objects so you can see exactly what gets dropped. Run directly:

    uv run python exam_demos_v2/task_1_3_subagent_context_passing/context_passing.py
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Finding:
    """One concrete fact produced by an upstream searcher.

    The metadata fields are exactly the ones the synthesizer needs to preserve
    attribution. Drop any of them and the downstream report can't be cited.
    """
    sector: str
    claim: str
    source: str
    date: str
    evidence_type: str          # "primary", "secondary", "statistic", ...
    confidence: float           # 0.0 - 1.0


@dataclass
class CoordinatorState:
    """What the coordinator knows after the first research pass."""
    topic: str
    findings: list[Finding] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Naive prompt — the WRONG way. Prose summary loses every piece of metadata.
# ---------------------------------------------------------------------------
# ── CONCEPT: subagents don't inherit context ──────────────────────────
# A subagent is a SEPARATE message list with a fresh context window. It
# sees none of the coordinator's history — the prompt string built here is
# literally everything the subagent will ever know. Whatever this function
# drops is gone for good. See CONCEPTS.md#subagent and
# CONCEPTS.md#message-user--assistant
def naive_prompt(state: CoordinatorState, next_step: str) -> str:
    """A short prose summary — convenient to write, lossy to consume.

    Failure modes:
      - source URLs and dates are gone, so the synthesizer can't cite anything;
      - confidence/evidence type are gone, so weak claims are indistinguishable
        from strong ones;
      - sector is mashed together, inviting the synthesizer to attribute a
        music-sector finding to film, etc.
    """
    blurb = "; ".join(f.claim for f in state.findings)
    return (
        f"Topic: {state.topic}.\n"
        f"What we've learned so far: {blurb}.\n"
        f"Now: {next_step}"
    )


# ---------------------------------------------------------------------------
# Enriched prompt — structured metadata block + explicit task framing.
# ---------------------------------------------------------------------------
# ── CONCEPT: prompt-carried context + structured metadata ─────────────
# The fix for "no inherited context" is to CARRY the context in the prompt,
# structured: every finding keeps its {sector, source, date, evidence_type,
# confidence}, and coordinator-specific rules are embedded as explicit
# constraints (the subagent's own system prompt can't know them).
# See CONCEPTS.md#subagent
def enriched_prompt(state: CoordinatorState, next_step: str) -> str:
    """Structured findings block with every field preserved.

    The synthesizer can:
      - cite each claim back to {source, date};
      - down-weight low-confidence claims;
      - keep claims partitioned by sector (no cross-attribution);
      - tell primary from secondary evidence.
    """
    lines = [f"# Topic\n{state.topic}\n", "# Findings so far"]
    for i, f in enumerate(state.findings, 1):
        lines.append(
            f"\n## [{i}] {f.sector} (conf={f.confidence:.2f}, "
            f"evidence={f.evidence_type})\n"
            f"- claim: {f.claim}\n"
            f"- source: {f.source}\n"
            f"- date: {f.date}"
        )
    lines.append(f"\n# Task\n{next_step}")
    lines.append(
        "\n# Constraints\n"
        "- Stay within the sectors listed above. Do NOT introduce sectors that "
        "are not present in the findings list.\n"
        "- Preserve attribution: every claim in your output must reference one "
        "of the source URLs above.\n"
        "- If a finding has confidence < 0.6, mark any downstream claim that "
        "relies on it as 'low-confidence' rather than presenting it as fact."
    )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
def build_fixture_state() -> CoordinatorState:
    return CoordinatorState(
        topic="generative AI in the creative industries",
        findings=[
            Finding(
                sector="music",
                claim="AI-assisted mastering reduced post-production time by ~40% in "
                      "indie studios surveyed",
                source="https://example.org/audioeng/q2-2024-survey",
                date="2024-07",
                evidence_type="primary survey",
                confidence=0.78,
            ),
            Finding(
                sector="visual_arts",
                claim="Stock illustration commissions fell 35% YoY at three "
                      "mid-size agencies after generative tools became free-tier",
                source="https://example.org/illu-trade/annual-2024",
                date="2024-12",
                evidence_type="statistic",
                confidence=0.83,
            ),
            Finding(
                sector="writing",
                claim="Two major trade publishers piloted AI-assisted copyediting "
                      "with human review",
                source="https://example.org/pub-weekly/copyedit-pilot",
                date="2024-09",
                evidence_type="secondary",
                confidence=0.55,   # softer evidence
            ),
        ],
    )


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------
def main() -> None:
    state = build_fixture_state()
    next_step = (
        "Synthesize a final report — one paragraph per sector — and include "
        "a citations section."
    )

    print("=" * 74)
    print(" Naive prompt — prose summary loses metadata")
    print("=" * 74)
    print(naive_prompt(state, next_step))
    print("\n  ⚠ what's missing: source URLs, dates, confidence, evidence type,")
    print("  ⚠ sector tags. The synthesizer literally cannot cite anything.")

    print("\n" + "=" * 74)
    print(" Enriched prompt — structured metadata block preserved")
    print("=" * 74)
    print(enriched_prompt(state, next_step))

    # A trivial assertion so the demo doubles as a smoke test.
    n = naive_prompt(state, next_step)
    e = enriched_prompt(state, next_step)
    for f in state.findings:
        assert f.source not in n, "naive prompt leaked a source — should not"
        assert f.source in e, f"enriched prompt dropped source {f.source}"
        assert f.date in e, f"enriched prompt dropped date {f.date}"
    print("\n  ✓ structural checks passed: enriched preserves every metadata field")


if __name__ == "__main__":
    main()
