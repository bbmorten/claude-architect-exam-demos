"""Synthesizer — merge N subagent outputs while preserving attribution.

Task 5.6: when two subagents return different values for the same topic, the
synthesizer must NOT silently pick one. The right move depends on whether the
divergence is a genuine conflict (same era, different number) or temporal
evolution (different dates, same metric, value naturally changes).

  - Genuine conflict: emit BOTH values with source attribution and flag the
    conflict explicitly. The reader decides who to trust.
  - Temporal evolution: emit BOTH as a time series — "12,000 (2024) →
    15,500 (2026)" — labeled as evolution, not as contradiction.
  - Single-source: just emit with attribution.

Pure Python. Offline:

    uv run python exam_demos_v2/task_5_6_provenance_and_conflict/synthesizer.py
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from claim_source import Claim, SourceMap

Resolution = Literal["single_source", "conflict", "temporal_evolution"]

# ── CONCEPT: temporal dates prevent false contradiction ───────────────────
# Two different values are only a CONFLICT if they describe the same era. A
# time-series metric (revenue, headcount, …) whose claims span ≥180 days is
# evolution — reality changed; the sources don't disagree.
# See CONCEPTS.md#provenance

# Two claims about a "metric" or "stat" topic that span ≥ N days are treated
# as temporal evolution, not conflict.
TEMPORAL_TOPIC_KEYWORDS = ("employees", "revenue", "headcount", "price", "users")
TEMPORAL_GAP = timedelta(days=180)


@dataclass(frozen=True)
class SynthesizedTopic:
    topic: str
    resolution: Resolution
    rendered: list[str]   # one or more lines, each with attribution
    note: str


def _looks_temporal(topic: str) -> bool:
    return any(k in topic.lower() for k in TEMPORAL_TOPIC_KEYWORDS)


def _date_span(claims: list[Claim]) -> timedelta:
    dates = [c.publication_date for c in claims]
    return max(dates) - min(dates)


def synthesize_topic(topic: str, claims: list[Claim]) -> SynthesizedTopic:
    if not claims:
        return SynthesizedTopic(topic, "single_source", [], "no claims")
    # distinct values present?
    distinct = []
    for c in claims:
        if c.value not in distinct:
            distinct.append(c.value)
    if len(distinct) == 1:
        c = claims[0]
        return SynthesizedTopic(
            topic, "single_source",
            [f"{c.value} — {c.source_url_or_doc} ({c.publication_date})"],
            "single attributed value",
        )
    # multiple distinct values: temporal or conflict?
    if _looks_temporal(topic) and _date_span(claims) >= TEMPORAL_GAP:
        chrono = sorted(claims, key=lambda c: c.publication_date)
        rendered = [
            f"{c.value} as of {c.publication_date} — {c.source_url_or_doc}"
            for c in chrono
        ]
        return SynthesizedTopic(
            topic, "temporal_evolution", rendered,
            "values differ across dates with ≥180d gap on a time-series topic — evolution, not conflict",
        )
    # ── CONCEPT: conflict annotation — both values, both sources ──────────
    # Never pick one, never average. The reader gets every value WITH its
    # attribution and an explicit flag; they decide whom to trust.
    # See CONCEPTS.md#provenance
    # genuine conflict
    rendered = [
        f"{c.value} per {c.source_url_or_doc} ({c.publication_date})"
        for c in claims
    ]
    return SynthesizedTopic(
        topic, "conflict", rendered,
        "two or more credible sources disagree on the same value in the same era — flag, do not pick",
    )


def synthesize(sm: SourceMap) -> list[SynthesizedTopic]:
    return [synthesize_topic(t, sm.for_topic(t)) for t in sm.topics()]


# ----------------------------------------------------------------------------
# Fixture — 3 subagent outputs feeding into one SourceMap
# ----------------------------------------------------------------------------
# ── CONCEPT: subagents return claims independently ────────────────────────
# Each subagent worked in its own isolated context; none saw the others'
# findings. The synthesizer is the first place the claims meet — which is why
# every claim must carry its own provenance. See CONCEPTS.md#subagent
def _fixture() -> SourceMap:
    sm = SourceMap()
    # Subagent A — news roundup
    sm.add(Claim("acme_q3_2025_revenue", "$4.2B",
                 "ACME reported Q3 2025 revenue of $4.2 billion ...",
                 "https://news.example.com/acme-q3-2025", date(2025, 10, 24)))
    sm.add(Claim("acme_employees", "12,000",
                 "ACME's 2023 annual report lists 12,000 employees.",
                 "https://example.com/acme-2023-ar", date(2024, 3, 15)))
    # Subagent B — SEC filings
    sm.add(Claim("acme_q3_2025_revenue", "$4.5B",
                 "Per ACME's 10-Q, Q3 2025 net revenue stood at $4.5B ...",
                 "https://sec.example.com/acme/10q-2025q3", date(2025, 10, 30)))
    sm.add(Claim("acme_employees", "15,500",
                 "ACME's 2025 annual report lists 15,500 employees.",
                 "https://example.com/acme-2025-ar", date(2026, 3, 10)))
    # Subagent C — company contact page
    sm.add(Claim("acme_hq_city", "Seattle, WA",
                 "ACME headquarters: 100 Pine St, Seattle, WA 98101.",
                 "https://example.com/acme-contact", date(2026, 1, 12)))
    return sm


def main() -> None:
    sm = _fixture()
    syn = synthesize(sm)
    print("=" * 76)
    print(" Synthesizer — merge with attribution; conflict vs. evolution vs. single")
    print("=" * 76)
    for s in syn:
        print(f"\n● {s.topic}  [{s.resolution}]")
        print(f"  note: {s.note}")
        for line in s.rendered:
            print(f"    - {line}")

    print("\n--- WHY NOT JUST PICK ONE? ---")
    print("  - The two Q3 revenue numbers come from a news source and an SEC")
    print("    filing on the SAME quarter. A synthesizer that 'picks one'")
    print("    silently chooses the wrong number ~half the time and erases")
    print("    the evidence the reader would need to investigate.")
    print("  - The two employee counts differ by a year and a half — picking")
    print("    one as 'the current number' is wrong in a different way: it")
    print("    treats evolution as conflict and may stale the report.")
    print("  - For both, the right output preserves attribution and labels")
    print("    the divergence so the reader can choose the right interpretation.")


if __name__ == "__main__":
    main()
