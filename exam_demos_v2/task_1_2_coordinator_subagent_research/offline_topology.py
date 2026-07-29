"""Offline topology — decomposition + coverage-gap detection (no API key).

Exam reference: Task 1.2 / exam Q7. A coordinator must decompose
"creative industries" into ALL relevant sectors (visual arts + music + writing
+ film + performing arts + design). The Q7 failure mode is decomposing into
visual arts only (because the model fixates on the most-cited sub-sector),
then silently presenting that as the full picture.

This module is pure Python: it models the decomposition contract, exposes a
`coverage_gap_detector` that flags the Q7-style narrow decomposition before
any subagent is dispatched, and a `simulate_research` function that runs a
fake fan-out over the sub-sectors so the reader can see the hub-and-spoke
shape end-to-end without any LLM call.

Run:
    uv run python exam_demos_v2/task_1_2_coordinator_subagent_research/offline_topology.py
"""

from __future__ import annotations

from dataclasses import dataclass, field

# The reference taxonomy of "creative industries" — what a competent
# decomposition must cover. This is the answer key the gap detector uses.
CREATIVE_INDUSTRY_SECTORS: dict[str, set[str]] = {
    "visual_arts":      {"painting", "sculpture", "photography", "gallery", "visual"},
    "music":            {"music", "recording", "concert", "song", "album", "musician"},
    "writing":          {"writing", "publishing", "literature", "novel", "author", "book"},
    "film":             {"film", "cinema", "movie", "streaming", "tv", "television"},
    "performing_arts":  {"theatre", "theater", "dance", "performing", "performance"},
    "design":           {"design", "fashion", "graphic", "industrial design", "ux"},
}

ALL_SECTOR_IDS = set(CREATIVE_INDUSTRY_SECTORS.keys())


@dataclass
class Subtask:
    sector_id: str
    question: str


@dataclass
class Decomposition:
    topic: str
    subtasks: list[Subtask] = field(default_factory=list)

    @property
    def sector_ids(self) -> set[str]:
        return {st.sector_id for st in self.subtasks}


# ---------------------------------------------------------------------------
# The Q7 trap — what the BROKEN coordinator would do.
# ---------------------------------------------------------------------------
# ── CONCEPT: task decomposition (and how it fails) ────────────────────
# Decomposition is the coordinator's first, highest-leverage decision: how
# to slice the goal into subagent-sized subtasks. The Q7 trap is slicing
# too NARROW — one fluent, authoritative answer about the most-cited
# sub-sector, with nothing signalling the missing 75%. See CONCEPTS.md#subagent
def narrow_decompose(topic: str) -> Decomposition:
    """The exam Q7 failure: only the most-cited sub-sector is investigated.

    The fan-out runs successfully, the synthesis is well-written — but the
    answer is wrong because three quarters of 'creative industries' was never
    looked at. No surface signal tells the user that.
    """
    return Decomposition(
        topic=topic,
        subtasks=[
            Subtask("visual_arts",
                    f"How is AI affecting visual arts and visual artists "
                    f"(in the context of: {topic})?"),
        ],
    )


# ---------------------------------------------------------------------------
# The recommended decomposition — explicit, exhaustive over the taxonomy.
# ---------------------------------------------------------------------------
def decompose(topic: str) -> Decomposition:
    """Decompose `topic` into one focused question per sector in the taxonomy.

    This is deliberately deterministic so the test/demo can assert on its
    shape without an LLM. In the live `coordinator.py` the model produces the
    same shape, but the system prompt explicitly enumerates the sectors so
    the model can't take the Q7 shortcut.
    """
    sectors = [
        ("visual_arts",     "visual arts (painting, sculpture, photography, illustration)"),
        ("music",           "music (recording, performance, songwriting)"),
        ("writing",         "writing (publishing, journalism, screenwriting)"),
        ("film",            "film, television, and streaming media"),
        ("performing_arts", "performing arts (theatre, dance, live performance)"),
        ("design",          "design (graphic, fashion, industrial, UX)"),
    ]
    return Decomposition(
        topic=topic,
        subtasks=[
            Subtask(sid, f"How is {topic} affecting {label}?")
            for sid, label in sectors
        ],
    )


# ---------------------------------------------------------------------------
# Coverage-gap detector — the safety net for narrow decompositions.
# ---------------------------------------------------------------------------
# ── CONCEPT: deterministic check vs. model self-audit ─────────────────
# Asking the model "did you cover everything?" is probabilistic — the same
# fixation that narrowed the decomposition can pass the self-audit. A set
# difference against an explicit taxonomy CANNOT miss. Same instinct as a
# hook: mechanical guarantee over prompt instruction. See CONCEPTS.md#hook
def coverage_gap_detector(decomp: Decomposition) -> list[str]:
    """Return the sector_ids that the decomposition fails to cover.

    Run BEFORE the fan-out so the coordinator can ask follow-up questions or
    augment the plan rather than silently producing a single-sector answer.
    """
    return sorted(ALL_SECTOR_IDS - decomp.sector_ids)


# ---------------------------------------------------------------------------
# Fake fan-out — illustrates hub-and-spoke shape without any LLM call.
# ---------------------------------------------------------------------------
_CANNED_FINDINGS = {
    "visual_arts": "Generative tools displace stock-illustration work; demand for "
                   "curators and provenance specialists rises.",
    "music":       "AI-assisted production lowers entry barriers; royalty disputes "
                   "around training data dominate licensing debate.",
    "writing":     "Drafting/editing assistants reduce time-to-publication; "
                   "credibility / attribution norms in flux.",
    "film":        "Concept art, dubbing, VFX iteration faster; SAG/WGA-style "
                   "labor agreements reshape contract terms.",
    "performing_arts": "Live performance broadly insulated (presence premium); "
                       "AI mostly in production planning and accessibility tooling.",
    "design":      "Rapid iteration on graphic + UX wireframes; brand strategy "
                   "and physical materials work still human-led.",
}


def simulate_research(decomp: Decomposition) -> dict[str, str]:
    """Pretend each subagent returns its canned finding.

    In `coordinator.py` this is the role of the `searcher` + `analyzer`
    subagents; here it's deterministic so the offline driver can run.
    """
    # ── CONCEPT: hub-and-spoke ────────────────────────────────────────
    # The coordinator (hub) fans one subtask out per spoke and each spoke
    # returns only a compact SUMMARY — the hub never sees the spokes' raw
    # exploration, and the spokes never talk to each other. That is context
    # isolation doing its job. See CONCEPTS.md#subagent
    return {st.sector_id: _CANNED_FINDINGS.get(st.sector_id, "(no data)")
            for st in decomp.subtasks}


def synthesize(topic: str, findings: dict[str, str]) -> str:
    lines = [f"How is {topic} affecting the creative industries?\n"]
    for sector_id, finding in findings.items():
        lines.append(f"  • {sector_id.replace('_', ' ')}: {finding}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Driver — shows narrow vs. correct decomposition + the gap detector firing.
# ---------------------------------------------------------------------------
def _print_decomp(label: str, decomp: Decomposition) -> None:
    print(f"\n● {label}: {len(decomp.subtasks)} subtask(s)")
    for st in decomp.subtasks:
        print(f"    → [{st.sector_id}] {st.question}")
    gaps = coverage_gap_detector(decomp)
    if gaps:
        print(f"  ⚠ COVERAGE GAP — never investigated: {gaps}")
    else:
        print("  ✓ full taxonomy covered")


def main() -> None:
    topic = "AI"
    print("=" * 74)
    print(f" Decomposition + coverage-gap detection — topic: '{topic} in the "
          "creative industries'")
    print("=" * 74)

    narrow = narrow_decompose(topic)
    _print_decomp("Q7 trap — narrow decomposition (visual arts only)", narrow)
    print("  (synthesis would still 'read fine', but it's silently wrong:")
    print("   three quarters of creative industries was never touched.)")

    good = decompose(topic)
    _print_decomp("Recommended decomposition", good)

    print("\n──── simulated fan-out over the good decomposition ────")
    findings = simulate_research(good)
    print(synthesize(topic, findings))


if __name__ == "__main__":
    main()
