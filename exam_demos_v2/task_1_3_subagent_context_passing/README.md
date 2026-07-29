# Subagent Context Passing & Parallel Fan-out

*(Task 1.3)* Subagents do NOT inherit the coordinator's context. Whatever they
need — prior findings, URLs, dates, IDs, confidence scores, sector
constraints — must be carried in the prompt the coordinator constructs for
them. Parallel fan-out is achieved by emitting **multiple `Agent`/`Task`
tool_use blocks in one assistant turn**; the SDK dispatches them concurrently.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Subagent](../CONCEPTS.md#subagent)** — runs in its own context window
  with its own system prompt and tool list. **It does not inherit the
  parent's conversation** — a subagent is a *separate* message list, so it
  knows only what its prompt says.
- **[Message](../CONCEPTS.md#message-user--assistant)** — why the above is
  true: the API is stateless and a conversation is just a list of messages;
  a new subagent starts a new list. If you want it to know something, you
  put that something into *its* prompt.
- **Prompt-carried context + structured metadata** — the fix: embed prior
  findings *with* their `{source, date, evidence_type, confidence, sector}`
  fields, not as a lossy prose blurb (see
  [Subagent](../CONCEPTS.md#subagent)).
- **[Turn](../CONCEPTS.md#turn)** /
  **[`Task` tool](../CONCEPTS.md#the-task-tool-and-context-isolation)** —
  multiple `Task` calls emitted in **one** assistant turn run concurrently;
  one call per turn runs serially. `live_parallel.py` counts blocks-per-turn
  to verify the parallel shape.
- **[Fork](../CONCEPTS.md#session-resume-and-fork)** — the contrast case:
  forking a *session* copies the full history into a new session ID, so a
  fork **does** start with the parent's context. `Task` subagents get no
  such copy — they start fresh. (Forking is demo
  [task_1_7](../task_1_7_session_resume_fork/).)

## Exam connection

- **Task 1.3** — *configure subagent invocation, context passing, and
  spawning.*
- **Anti-pattern this demo argues against:** a naked one-line `Task`
  ("investigate music") that hands the subagent zero context — it re-derives
  what was already known, drifts out of scope, and every citation the
  coordinator had is lost.

## Files

| File | What it shows |
|---|---|
| [context_passing.py](context_passing.py) | **Offline.** Renders the same `Finding` set as a naive prose summary (lossy) and as an enriched structured-metadata block (preserves source, date, evidence type, confidence, sector). Includes a self-check that every metadata field survives the enriched render. |
| [live_parallel.py](live_parallel.py) | **Live SDK.** Coordinator instructed to emit 3 sector researchers in a single assistant turn; counts how many `Agent` blocks appear per turn so you can verify the fan-out is parallel and not serial. |

## Run

```bash
# Offline — naive vs. enriched prompt rendering (no API key).
uv run python exam_demos_v2/task_1_3_subagent_context_passing/context_passing.py

# Live — parallel Task dispatch with enriched per-subagent context.
uv run python exam_demos_v2/task_1_3_subagent_context_passing/live_parallel.py
```

## The enriched-prompt schema

| Field | Why it must be passed explicitly |
|---|---|
| sector | Subagent has no idea what its scope is otherwise. |
| topic | Subagent doesn't see the coordinator's system prompt. |
| prior findings (each with source, date, confidence) | Without these, the subagent re-derives what is already known and citations are lost. |
| constraints (stay-in-sector, mark unattributed, no URL fabrication) | The subagent's own system prompt cannot enforce coordinator-specific rules; they must be embedded inline. |

## Anti-pattern contrast

A naive `Task("investigate music")` call hands the subagent zero context. It
starts from a blank slate, may drift into adjacent sectors (because nothing
told it not to), and any citations it produces won't link back to the prior
research the coordinator already collected. `context_passing.py` shows this
side-by-side: every source URL is preserved in the enriched render and dropped
in the naive one.

## Why parallel Task in one turn

In `live_parallel.py` the coordinator's system prompt instructs the model to
emit three `Agent` tool_use blocks **side by side in one assistant turn**.
When the SDK sees multiple tool_use blocks in a single turn, it dispatches
them concurrently — so three sector researchers run in parallel rather than
serially. The demo counts the max number of `Agent` blocks per turn so you
can confirm the parallel shape (should observe `3`).

For Python-driven `asyncio.gather` fan-out, see
`parallel_research_demo/explicit_fanout.py` in the repo root.
