"""Claim + source — the unit of attributed evidence in multi-agent research.

Task 5.6: when N subagents return findings independently, the synthesizer
needs to merge them WITHOUT losing attribution. The right unit is not
"finding text" but a `Claim` with the source URL, the publication date, the
verbatim excerpt that supports the claim, and the value itself.

The `SourceMap` indexes claims by topic so a synthesizer can ask "everything
known about X" and get back the attributed list — including any conflicts.

Pure Python. Offline:

    uv run python exam_demos_v2/task_5_6_provenance_and_conflict/claim_source.py
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date


# ── CONCEPT: provenance — claim → {evidence, source, date} ────────────────
# Each field has a job: `value` is what synthesis compares, `evidence_excerpt`
# lets the report quote the source, `source_url_or_doc` is the audit trail,
# and `publication_date` separates temporal evolution from real conflict.
# Strip any one and the synthesizer is guessing. See CONCEPTS.md#provenance
@dataclass(frozen=True)
class Claim:
    topic: str
    value: str                       # the assertion (e.g. "Q3 revenue: $4.2B")
    evidence_excerpt: str            # verbatim snippet from the source
    source_url_or_doc: str
    publication_date: date


@dataclass
class SourceMap:
    """Aggregates claims by topic. Preserves every (value, source) pairing."""

    _by_topic: dict[str, list[Claim]] = field(default_factory=lambda: defaultdict(list))

    def add(self, claim: Claim) -> None:
        self._by_topic[claim.topic].append(claim)

    def topics(self) -> list[str]:
        return sorted(self._by_topic.keys())

    def for_topic(self, topic: str) -> list[Claim]:
        # newest-first — makes "is this evolution-over-time?" easier to see
        return sorted(
            self._by_topic.get(topic, []),
            key=lambda c: c.publication_date,
            reverse=True,
        )

    # ── CONCEPT: conflict detection input ─────────────────────────────────
    # The synthesizer keys off distinct VALUES per topic: one value is a
    # fact, two or more mean either evolution or conflict — the publication
    # dates decide which. See CONCEPTS.md#provenance
    def distinct_values(self, topic: str) -> list[str]:
        seen: list[str] = []
        for c in self.for_topic(topic):
            if c.value not in seen:
                seen.append(c.value)
        return seen


def main() -> None:
    sm = SourceMap()
    # Two truly conflicting claims about the same topic (same era)
    sm.add(Claim("acme_q3_2025_revenue", "$4.2B",
                 "ACME reported Q3 2025 revenue of $4.2 billion ...",
                 "https://news.example.com/acme-q3-2025", date(2025, 10, 24)))
    sm.add(Claim("acme_q3_2025_revenue", "$4.5B",
                 "Per ACME's 10-Q, Q3 2025 net revenue stood at $4.5B ...",
                 "https://sec.example.com/acme/10q-2025q3", date(2025, 10, 30)))
    # Two non-conflicting points-in-time about the same metric
    sm.add(Claim("acme_employees", "12,000",
                 "ACME's 2023 annual report lists 12,000 employees.",
                 "https://example.com/acme-2023-ar", date(2024, 3, 15)))
    sm.add(Claim("acme_employees", "15,500",
                 "ACME's 2025 annual report lists 15,500 employees.",
                 "https://example.com/acme-2025-ar", date(2026, 3, 10)))
    # A clean single-source fact
    sm.add(Claim("acme_hq_city", "Seattle, WA",
                 "ACME headquarters: 100 Pine St, Seattle, WA 98101.",
                 "https://example.com/acme-contact", date(2026, 1, 12)))

    print("=" * 72)
    print(" Claim + SourceMap — attributed evidence aggregation")
    print("=" * 72)
    for t in sm.topics():
        print(f"\n● topic: {t}")
        for c in sm.for_topic(t):
            print(f"  - value: {c.value!r}")
            print(f"    date:  {c.publication_date}")
            print(f"    src:   {c.source_url_or_doc}")
            print(f"    excerpt: {c.evidence_excerpt[:80]}...")
        print(f"  distinct values: {sm.distinct_values(t)}")

    print("\n--- WHY THE CLAIM SHAPE MATTERS ---")
    print("  - `value` is what the synthesizer compares (detect conflicts).")
    print("  - `publication_date` distinguishes temporal evolution from conflict.")
    print("  - `evidence_excerpt` lets the synthesizer quote the source.")
    print("  - `source_url_or_doc` is the audit trail back to a primary source.")
    print("  Strip any of these out and the synthesizer is back to guessing.")


if __name__ == "__main__":
    main()
