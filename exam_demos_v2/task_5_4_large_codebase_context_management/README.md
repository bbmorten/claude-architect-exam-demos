# Context Management for Long Codebase-Exploration Sessions

*(Task 5.4)* A developer-productivity agent working in a large repo for hours
accumulates more context than can fit in any window. Three patterns,
independent and stacked, make this sustainable:

  1. **Scratchpad** — markdown on disk, append-only, grouped by phase. The
     prompt carries only a compact `index()`; full content is recalled by
     substring (or, in production, semantic) query.
  2. **Manifest** — a small typed JSON snapshot of *control state*: current
     phase, completed findings, in-flight subagents, files touched. The
     answer to "where was I" when an agent restarts.
  3. **Delegation decision rules** — when to keep work inline vs. spawn an
     Explore subagent (isolate verbose output) vs. spawn a Plan subagent
     (read-only, ordered plan).

The scratchpad answers *what did I learn*. The manifest answers *where am I*.
Delegation rules answer *should this work go in my own context window or
someone else's*.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Context window](../CONCEPTS.md#context-window)** — the model's finite
  working memory. Hours of exploration produce more findings than any window
  holds; state that must outlive the window belongs on disk, with only a
  compact index in the prompt.
- **[Compaction](../CONCEPTS.md#compaction)** — automatic summarization when
  the window nears its limit, which loses precise details. Files on disk are
  immune: after `/compact` (or a crash) the scratchpad and manifest re-derive
  exactly what the summary dropped.
- **[Subagent](../CONCEPTS.md#subagent)** — a subagent runs in its own fresh
  context window and returns a summary, so verbose discovery output never
  enters the parent's window. That isolation is the entire payoff of the
  EXPLORE / PLAN delegation modes — and its tool list is the boundary that
  keeps a planner read-only.
- **[Session, resume, and fork](../CONCEPTS.md#session-resume-and-fork)** —
  when prior tool results are stale, starting fresh with an injected summary
  beats resuming. The manifest is exactly that summary: typed control state a
  restarted agent loads to know where it was.

## Exam connection

- **Task 5.4** — *manage context during long, large-codebase exploration
  sessions.*
- **Anti-pattern argued against:** keeping every finding in the conversation
  history — the window fills, compaction summarizes the numerics away, and a
  crash loses everything. The mirror-image mistake is also called out:
  reflexively spawning a subagent for a three-line grep the parent could
  absorb for free.

## Files

| File | What it shows |
|---|---|
| [scratchpad.py](scratchpad.py) | `Scratchpad` class — markdown file at `./scratchpad/<session>.md`, `append(phase, finding)` clusters under existing phase headings, `recall(query)` substring-matches across all phases, `index()` returns a compact phase→count summary suitable for inclusion in a prompt. Worked example walks a fictional 3-phase exploration. **Pure — no SDK.** |
| [manifest.py](manifest.py) | `Manifest` dataclass + `dump()` / `load()` JSON round-trip for crash recovery. Demonstrates write → simulate restart → reload. **Pure — no SDK.** |
| [delegation_pattern.py](delegation_pattern.py) | `recommend(task) → Recommendation` decision logic across 6 fixture tasks. Decides INLINE / EXPLORE / PLAN based on output volume, multi-step-ness, and whether a decision is needed. **Pure — no SDK.** |

## Run

```bash
uv run python exam_demos_v2/task_5_4_large_codebase_context_management/scratchpad.py
uv run python exam_demos_v2/task_5_4_large_codebase_context_management/manifest.py
uv run python exam_demos_v2/task_5_4_large_codebase_context_management/delegation_pattern.py
```

## Decision contract (delegation)

| Task shape | Mode | Reason |
|---|---|---|
| Plain grep / glob, ≤ 50 lines output | INLINE | overhead of subagent spawn exceeds cost of output |
| Single-file Read | INLINE | nothing to isolate |
| Moderate volume (≤ 100 lines), no decision | INLINE | no isolation benefit |
| Multi-step trace, > 200 lines, decision required | EXPLORE subagent | isolate verbose output; return summary |
| Open-ended *what should we do* with tradeoffs | PLAN subagent | read-only; produces ordered plan |
| Anything > 100 lines that isn't a decision | EXPLORE subagent | keep parent context clean |

## When scratchpad ≠ manifest

| Question | Use |
|---|---|
| "What did we learn about the refund flow?" | scratchpad — `recall("refund")` |
| "Which phase am I in after the restart?" | manifest — `current_phase` |
| "Which files have I touched so far?" | manifest — `files_touched` |
| "Was the boundary-bug hypothesis confirmed?" | scratchpad — `recall("boundary")` |
| "Are there subagents still running from before the crash?" | manifest — `in_flight_subagents` |

## Anti-pattern contrast

| Naive | Why it breaks | Replace with |
|---|---|---|
| Keep all findings in the conversation history | window fills; eventually summarized → numerics lost | scratchpad on disk + compact index in prompt |
| Re-run discovery from scratch after a crash | wastes hours of prior work; re-pollutes context | manifest reload + scratchpad recall |
| "When in doubt, spawn a subagent" | spawn tax compounds; coordinator latency degrades | delegation rules — INLINE is the default for cheap work |
| "When in doubt, do it inline" | verbose Grep / multi-file trace blows out parent context | spawn an Explore subagent for any work with > 200 lines of intermediate output |
