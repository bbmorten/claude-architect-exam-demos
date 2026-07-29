# Provenance, Conflicting Sources, and Content-Aware Rendering

*(Task 5.6)* When N research subagents return findings independently, two
problems arise during synthesis:

  1. **Two values for the same topic** — silently picking one drops the
     evidence the reader would need to investigate. A news article and an
     SEC filing both reporting Q3 revenue with different numbers is a
     **conflict** worth flagging, not noise to average away.
  2. **Two values across time** — values that change because reality changed
     (employee headcount over two years) are **temporal evolution**, not
     contradiction. Treating them as conflicts stales the report.

The fix is structural at every layer:

  - **`Claim` is the unit** — value + evidence excerpt + source URL +
    publication date. Strip any of those and the synthesizer is back to
    guessing.
  - **Synthesizer classifies divergence** — single_source / temporal_evolution
    / conflict. Each gets its own rendering.
  - **Renderer is content-type-aware** — financial stats → markdown table,
    news → prose, technical/procedural → bullets.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Provenance](../CONCEPTS.md#provenance)** — the mapping from each claim
  back to its source: the URL/document, the verbatim excerpt, and the
  publication date. Attribution is lost during summarization unless each claim
  carries its source *with it* — which is why `Claim` bundles all four fields
  into one unit.
- **[Conflict annotation](../CONCEPTS.md#provenance)** — when credible sources
  disagree on the same value in the same era, annotate the conflict with both
  values and both sources — don't silently pick one. And include publication
  dates so a *temporal* difference (2023 data vs. 2025 data) isn't misread as
  a *contradiction*.
- **[Subagent](../CONCEPTS.md#subagent)** — each research subagent returns
  findings independently, from its own isolated context; none saw the others'
  results. The synthesizer is the first place the claims meet, so the `Claim`
  structure is the contract that lets it merge without losing attribution.

## Exam connection

- **Task 5.6** — *preserve provenance and handle uncertainty when synthesizing
  from multiple sources.*
- **Anti-pattern argued against:** silently picking the "most credible" value
  when sources conflict — it erases the disagreement the reader needed to see,
  and its cousin misfiles temporal evolution (headcount across two years) as
  contradiction.

## Files

| File | What it shows |
|---|---|
| [claim_source.py](claim_source.py) | The `Claim` dataclass (value, evidence_excerpt, source_url_or_doc, publication_date) and the `SourceMap` aggregator. `for_topic()` returns claims newest-first; `distinct_values()` is what the synthesizer keys off. **Pure — no SDK.** |
| [synthesizer.py](synthesizer.py) | `synthesize_topic(topic, claims)` → `SynthesizedTopic` with `resolution ∈ {single_source, temporal_evolution, conflict}`. The temporal heuristic: topic keyword matches a time-series term (revenue / employees / users / …) AND date span ≥ 180 days. Fixture has 3 subagent outputs producing one true conflict, one evolution, and one single-source fact. **Pure — no SDK.** |
| [report_render.py](report_render.py) | Classifier (`financial_stat / news / technical / fact`) + three renderers (`render_table`, `render_prose`, `render_bullets`). Conflict callouts and evolution callouts render differently in tables. **Pure — no SDK.** |

## Run

```bash
uv run python exam_demos_v2/task_5_6_provenance_and_conflict/claim_source.py
uv run python exam_demos_v2/task_5_6_provenance_and_conflict/synthesizer.py
uv run python exam_demos_v2/task_5_6_provenance_and_conflict/report_render.py
```

## Decision contract (synthesizer)

| Distinct values | Topic looks temporal | Date span ≥ 180d | Resolution |
|---|---|---|---|
| 1 | — | — | `single_source` |
| ≥ 2 | yes | yes | `temporal_evolution` |
| ≥ 2 | yes | no | `conflict` |
| ≥ 2 | no | — | `conflict` |

## Decision contract (renderer)

| Topic keyword class | Renderer |
|---|---|
| revenue / employees / headcount / price / users / valuation / spend | table (financial_stat) |
| announcement / incident / launch / release / news | prose (news) |
| config / endpoint / api / schema / command / step | bullets (technical) |
| anything else | prose (fact) |

## Anti-pattern contrast

| Naive | Why it breaks | Replace with |
|---|---|---|
| "Pick the most credible source per topic" | the synthesizer becomes a single point of bias; the reader can't see the disagreement | emit BOTH with attribution + conflict callout |
| "Average / median the values" | for non-numeric values this is undefined; for numeric values it hides the *fact* of disagreement | preserve both, label the conflict |
| "Use the most recent value" | confuses temporal evolution with conflict — the older value is THE answer to a question about that era | sort chronologically, label as evolution |
| "Render everything as JSON" | reader scans tables fast, prose flows; uniform JSON loses both | classify content type and render accordingly |
| Drop the source URL "for brevity" | breaks audit trail; reader can't verify a single number | every value carries its `source_url_or_doc` + publication date |
