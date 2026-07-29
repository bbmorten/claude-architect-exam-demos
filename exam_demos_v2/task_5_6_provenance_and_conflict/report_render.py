"""Content-type-aware rendering for the synthesized report.

Task 5.6: not every synthesized topic should be rendered the same way.
Financial / numeric stats want a markdown table (fast scan + comparison);
news-style narrative wants prose; technical/procedural findings want bullets.

A single uniform format costs the reader for every type that doesn't match.
This module classifies each synthesized topic and renders accordingly.

Pure Python. Offline:

    uv run python exam_demos_v2/task_5_6_provenance_and_conflict/report_render.py
"""

from __future__ import annotations

from typing import Literal

from synthesizer import SynthesizedTopic, synthesize, _fixture

ContentType = Literal["financial_stat", "news", "technical", "fact"]


# ── CONCEPT: content-type-aware rendering ─────────────────────────────────
# The synthesis layer decided WHAT to say (conflict / evolution / fact); the
# renderer decides HOW: stats → table, narrative → prose, procedure → bullets.
# The conflict and evolution callouts travel with the content so attribution
# lands where the reader is already looking. See CONCEPTS.md#provenance
def classify(topic: str) -> ContentType:
    t = topic.lower()
    if any(k in t for k in ("revenue", "employees", "headcount", "price", "users", "valuation", "spend")):
        return "financial_stat"
    if any(k in t for k in ("announcement", "incident", "launch", "release", "news")):
        return "news"
    if any(k in t for k in ("config", "endpoint", "api", "schema", "command", "step")):
        return "technical"
    return "fact"


def render_table(s: SynthesizedTopic) -> str:
    import re
    out = [f"### {s.topic}  _({s.resolution})_", "",
           "| value | source | date |", "|---|---|---|"]
    iso = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
    for line in s.rendered:
        # Patterns: "VALUE — SRC (DATE)" | "VALUE per SRC (DATE)" | "VALUE as of DATE — SRC"
        m = re.match(r"^(?P<v>.+?) as of (?P<d>\d{4}-\d{2}-\d{2}) [—-] (?P<s>.+)$", line)
        if m:
            out.append(f"| {m['v'].strip()} | {m['s'].strip()} | {m['d']} |")
            continue
        m = re.match(r"^(?P<v>.+?) (?:—|per) (?P<s>.+?) \((?P<d>\d{4}-\d{2}-\d{2})\)$", line)
        if m:
            out.append(f"| {m['v'].strip()} | {m['s'].strip()} | {m['d']} |")
            continue
        # fallback — extract date if any, dump the rest
        d = iso.search(line)
        out.append(f"| {line} | | {d.group(1) if d else ''} |")
    if s.resolution == "conflict":
        out.append("")
        out.append("> ⚠ Sources disagree in the same era — both are reported with attribution.")
    elif s.resolution == "temporal_evolution":
        out.append("")
        out.append("> Values change over time on a time-series metric — chronological order.")
    return "\n".join(out)


def render_prose(s: SynthesizedTopic) -> str:
    body = "; ".join(s.rendered)
    if s.resolution == "conflict":
        return f"### {s.topic}\n\nReports conflict: {body}.\n"
    if s.resolution == "temporal_evolution":
        return f"### {s.topic}\n\nOver time: {body}.\n"
    return f"### {s.topic}\n\n{body}.\n"


def render_bullets(s: SynthesizedTopic) -> str:
    out = [f"### {s.topic}  _({s.resolution})_", ""]
    for line in s.rendered:
        out.append(f"  - {line}")
    return "\n".join(out)


def render(s: SynthesizedTopic) -> tuple[ContentType, str]:
    ct = classify(s.topic)
    if ct == "financial_stat":
        return ct, render_table(s)
    if ct == "news":
        return ct, render_prose(s)
    if ct == "technical":
        return ct, render_bullets(s)
    return ct, render_prose(s)


def main() -> None:
    sm = _fixture()
    syn = synthesize(sm)
    print("=" * 78)
    print(" Content-type-aware rendering of the synthesized report")
    print("=" * 78)
    for s in syn:
        ct, rendered = render(s)
        print(f"\n--- topic={s.topic}  classified={ct} ---")
        print(rendered)

    print("\n--- WHY NOT ONE UNIFORM FORMAT? ---")
    print("  Tables compare values fast (financial stats live here).")
    print("  Prose flows for narrative (news / announcement).")
    print("  Bullets read top-down for procedures / technical findings.")
    print("  A report that mixes them where appropriate is faster to scan than a")
    print("  uniform JSON-dump or a uniform Markdown list — and it lets the")
    print("  attribution and conflict callouts land in the spot the reader is")
    print("  already focused on.")


if __name__ == "__main__":
    main()
