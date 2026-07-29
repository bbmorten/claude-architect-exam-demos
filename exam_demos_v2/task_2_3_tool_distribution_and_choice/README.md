# Task 2.3 — Tool Distribution and `tool_choice`

> **Task statement.** A multi-agent research system's synthesizer keeps
> calling the broad `fetch_url` tool to re-download URLs the searcher
> already pulled. How should you redistribute the tools across the
> subagents, and how should `tool_choice` be set for the verification
> step?

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Tool](../CONCEPTS.md#tool)** — an action the model can take, defined by
  a `name`, `description`, and `input_schema`. Every tool a subagent holds
  is one more candidate competing for selection at every step.
- **[Subagent](../CONCEPTS.md#subagent)** — a specialized assistant with its
  own context window and its own `tools` list. That list is the security
  boundary *and* the selection problem: this demo models how inventory
  breadth degrades tool selection.
- **[Tool description](../CONCEPTS.md#tool-description)** — the model's
  primary selection signal. A generic description ("Download the raw
  contents of any URL") plausibly matches every step; a scoped one ("Check
  whether ONE claim is supported by ONE named source") matches exactly one.
- **[`tool_choice`](../CONCEPTS.md#tool_choice)** — whether and which tool
  the model may call: `auto` (may answer in prose), `any` (must call *some*
  tool), `{"type": "tool", "name": ...}` (must call *this* tool), `none`
  (no tools). The demo cycles the same prompt through the modes.
- **[`stop_reason`](../CONCEPTS.md#stop_reason)** — why the model stopped: a
  prose answer ends with `end_turn`; a tool call stops with `tool_use`. The
  fake-LLM stub mirrors both shapes so you can see how `tool_choice`
  changes the response you get back.

## Exam connection

- **Task 2.3** — *distribute tools across agents and configure tool choice.*
- **Maps to sample question Q9** — the multi-agent research synthesizer that
  kept re-downloading URLs with the broad `fetch_url`. The correct answer is
  a **scoped cross-role tool**: give the synthesizer `verify_fact(claim,
  source_id)` instead of the searcher's generic `fetch_url`.
- **Anti-patterns this demo argues against:** giving every subagent every
  tool "because it might need it" (breadth degrades selection), and leaving
  `tool_choice="auto"` on a verification step (prose becomes an escape
  hatch — the model can declare a claim "looks right" without ever calling
  `verify_fact`).

## What this demo teaches

- **Per-subagent inventories are the security/quality boundary.** Each
  subagent should hold *only* the tools its role needs, plus at most one
  **scoped cross-role tool** for the high-frequency need that would
  otherwise force it to reach into another subagent's surface.
- **Generic tools degrade selection.** `fetch_url` is generic — it
  competes with every other tool at every step. A scoped
  `verify_fact(claim, source_id)` competes with nothing because there is
  exactly one situation in which it applies. The synthesizer in exam Q9
  wants the second, not the first.
- **`tool_choice` decides whether a tool MUST be used:**
  - `"auto"` — the model may answer in prose. Wrong for routing /
    verification steps where prose is an escape hatch.
  - `"any"` — model must call *some* tool. Right when "do not answer in
    prose" is the contract you want.
  - `{"type": "tool", "name": "X"}` — pins the call. Right for fixed-shape
    extraction.

## Files

| File | What it shows |
|---|---|
| [tool_inventory.py](tool_inventory.py) | **Offline.** Dataclass model of `Tool` / `Subagent` / `Inventory`. Two inventories — `BROAD_INVENTORY` (every subagent gets everything) vs. `SCOPED_INVENTORY` (synthesizer gets a scoped `verify_fact` instead of `fetch_url`). `simulate_misuse_rate()` is a deterministic estimator showing the broad inventory has a higher per-subagent confusion. **No API key needed.** |
| [tool_choice_modes.py](tool_choice_modes.py) | **Offline + live.** Same prompt and tool set, cycled through `tool_choice` ∈ `auto` / `any` / forced. The offline mode uses a fake-LLM stub returning canned tool_use blocks so the comparison runs without a key; the `--live` flag hits the Anthropic API. |

## Run

```bash
# Offline misuse-rate model.
uv run python exam_demos_v2/task_2_3_tool_distribution_and_choice/tool_inventory.py

# Offline tool_choice comparison (fake LLM).
uv run python exam_demos_v2/task_2_3_tool_distribution_and_choice/tool_choice_modes.py

# Live tool_choice against the Anthropic API (needs ANTHROPIC_API_KEY).
uv run python exam_demos_v2/task_2_3_tool_distribution_and_choice/tool_choice_modes.py --live
```

## Inventory comparison

| Subagent | `BROAD_INVENTORY` (anti-pattern) | `SCOPED_INVENTORY` (recommended) |
|---|---|---|
| `searcher` | `search_web`, `fetch_url`, `load_document`, `analyze_citations`, `summarize_chunk`, `verify_fact` | `search_web`, `load_document`, `analyze_citations` |
| `analyzer` | (same six) | `load_document`, `summarize_chunk` |
| `synthesizer` | (same six) | `summarize_chunk`, **`verify_fact`** ← the scoped cross-role tool |

The synthesizer's job is to compose the final report, which sometimes
requires re-checking a single claim against a single source. In the broad
inventory it does that with `fetch_url` and effectively repeats the
searcher's job. In the scoped inventory it calls `verify_fact(claim,
source_id)` — a one-purpose tool whose specificity prevents misuse.

## `tool_choice` decision table

| Situation | Recommended `tool_choice` |
|---|---|
| The model may legitimately answer from its own knowledge (open-ended question, conversational) | `"auto"` |
| Every step must yield a tool call (routing, verification, structured extraction) | `"any"` |
| A specific tool MUST be used (forcing a JSON extraction shape) | `{"type": "tool", "name": "X"}` |

## Anti-pattern contrast

- Giving the synthesizer `fetch_url` because "it might need to read a page" — this generic tool competes with every step and gets called for things the searcher already produced.
- Leaving `tool_choice="auto"` on a verification step — the model can declare a claim "looks right" without ever calling `verify_fact`.
- Adding tools because "they might be useful" — every extra tool in a subagent's inventory raises its misuse rate; `tool_inventory.py` models that drift.
