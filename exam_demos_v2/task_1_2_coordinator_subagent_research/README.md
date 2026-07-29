# Coordinator + Subagent Research (Hub-and-Spoke)

*(Task 1.2)* Hub-and-spoke topology for multi-agent research: a coordinator
decomposes the goal into independent, sector-scoped subtasks, dispatches them
in parallel to specialized subagents, and only the `synthesizer` composes the
final cross-sector report.

**Scenario:** *"How is AI affecting the creative industries?"* — the exam Q7
failure mode is the model decomposing this into **visual arts only** (the
most-cited sub-sector) and silently presenting that as the full picture. The
recommended pattern explicitly enumerates the taxonomy and runs one searcher
per sector.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Subagent](../CONCEPTS.md#subagent)** — a specialized assistant with its
  own fresh context window, custom system prompt, and restricted tool list.
  It works on one delegated task and returns a *summary* to the coordinator.
- **Context isolation** (see [Subagent](../CONCEPTS.md#subagent)) — a
  subagent does **not** see the coordinator's conversation history. Verbose
  per-sector exploration stays out of the hub's context; the flip side is
  the subagent only knows what its prompt tells it.
- **[The `Task` tool](../CONCEPTS.md#the-task-tool-and-context-isolation)** —
  how subagents are spawned. The coordinator's `allowed_tools` must include
  the delegation tool (`Agent` here) or it cannot delegate at all.
- **[Turn](../CONCEPTS.md#turn)** — emitting multiple `Agent`/`Task`
  tool_use blocks in **one** assistant turn is what makes the six searchers
  run *concurrently*; spread across turns they run one at a time.
- **Task decomposition / hub-and-spoke** — the coordinator's first decision:
  slice the goal into one subtask per taxonomy sector (spokes), then let a
  single synthesizer merge. The Q7 trap is a *decomposition* failure — too
  narrow a slice, presented as the whole (see
  [Subagent — why it matters](../CONCEPTS.md#subagent)).

## Exam connection

- **Task 1.2** — *orchestrate multi-agent systems with coordinator-subagent
  patterns.*
- **Maps to exam Q7** — the "creative industries" narrow-decomposition trap:
  a fluent single-sector answer silently presented as full coverage.
- **Anti-pattern this demo argues against:** trusting the model to decompose
  (and to self-audit its coverage) implicitly — enumerate the taxonomy in
  the prompt and verify coverage with a deterministic gap check *before*
  fan-out.

## Files

| File | What it shows |
|---|---|
| [offline_topology.py](offline_topology.py) | **Pure Python.** `decompose()` (full taxonomy), `narrow_decompose()` (the Q7 trap), `coverage_gap_detector()` that flags the trap BEFORE fan-out, and a deterministic `simulate_research()` so you can see the hub-and-spoke shape without any LLM call. No SDK import. |
| [subagents.py](subagents.py) | The `searcher`, `analyzer`, and `synthesizer` `AgentDefinition`s — each with a narrow tool surface. Imports `claude_agent_sdk` (used only by `coordinator.py`). |
| [coordinator.py](coordinator.py) | Live SDK demo: coordinator emits one `Agent`/`Task` tool_use per sector in a single assistant turn → SDK dispatches them concurrently → synthesizer merges. |

## Run

```bash
# Offline — narrow vs. correct decomposition + coverage-gap detection.
uv run python exam_demos_v2/task_1_2_coordinator_subagent_research/offline_topology.py

# Live — full hub-and-spoke fan-out (needs ANTHROPIC_API_KEY).
uv run python exam_demos_v2/task_1_2_coordinator_subagent_research/coordinator.py
```

## The taxonomy the coordinator must cover

| Sector | Example sub-areas |
|---|---|
| visual arts | painting, sculpture, photography, illustration |
| music | recording, performance, songwriting |
| writing | publishing, journalism, screenwriting |
| film | film, television, streaming media |
| performing arts | theatre, dance, live performance |
| design | graphic, fashion, industrial, UX |

`coverage_gap_detector(decomp)` returns the missing sector ids. The recommended
decomposition produces six subtasks (one per sector); the Q7-style narrow
decomposition produces one (`visual_arts`) and the detector flags the other
five as gaps.

## Anti-pattern contrast

**Narrow decomposition (the Q7 trap):**

```text
Q: How is AI affecting the creative industries?
  → spawn ONE searcher for visual_arts
  → synthesize
  → produce a well-written answer about visual arts
```

The answer reads as fluent and authoritative. Nothing in the output flags
that **75% of the topic was never investigated**. The coverage gap detector
catches this *before* fan-out — that's the point of running it programmatically
rather than trusting the model to self-audit.

**Recommended decomposition:**

```text
Q: How is AI affecting the creative industries?
  → emit 6 Agent tool_use blocks IN ONE assistant turn (SDK runs them in parallel)
       searcher(visual_arts) | searcher(music) | searcher(writing)
       searcher(film)        | searcher(performing_arts) | searcher(design)
  → for each, route through an analyzer
  → ONE synthesizer composes the final report with ONE BULLET PER SECTOR
```

The synthesizer is told: if a searcher returned nothing, the bullet still has
to exist and say `no findings` — silently dropping a sector is the Q7 bug.

## Concurrency note

In `coordinator.py` concurrency is **model-driven**: when the coordinator
emits multiple `Agent` tool_use blocks within a single assistant turn, the
SDK dispatches them in parallel. This is the recommended pattern when
independence is plain from the topology (the six sectors don't depend on
each other). For cases where you want Python-controlled fan-out instead, see
[[task-1-3]] and the `parallel_research_demo/explicit_fanout.py` pattern.
