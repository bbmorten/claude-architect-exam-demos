# Plan Mode vs Direct Execution

*(Task 3.4 — exam Q5)* A self-contained reference for when to use plan
mode, when to use direct execution, and when to delegate to an Explore
subagent for read-only discovery.

The exam scenario: splitting a monolith into microservices. The
seductive wrong answer is to dive in and start moving code. The right
answer is **plan mode** — multiple valid boundaries exist, the human
cares about which one is picked, and getting it wrong means weeks of
rework.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Plan mode](../CONCEPTS.md#plan-mode)** — a mode in which the agent
  researches and *proposes* changes without editing your source files. It
  can read, search, and run exploration commands, then presents a plan for
  approval before touching anything.
- **[Subagent](../CONCEPTS.md#subagent)** — the "Explore" branch of the
  rubric: a specialized assistant in its **own context window** does the
  read-heavy discovery and returns a **summary**, so the raw grep output
  never lands in the main conversation.
- **[Context window](../CONCEPTS.md#context-window)** — why the Explore
  branch exists at all: discovery noise (40 grep results, 50 file reads)
  consumes the main session's finite working memory and degrades every
  turn that follows.

## Exam connection

- **Task 3.4** — *determine when to use plan mode versus direct
  execution.*
- **Maps to sample question Q5** — a monolith→microservices restructure:
  large scale, architectural decisions, multiple valid approaches — the
  textbook case for plan mode. A single-file, well-scoped change is the
  case for direct execution.
- **Anti-pattern this demo argues against:** diving into direct execution
  on an architectural restructure ("run direct but *be careful*" is not a
  knob) — and its mirror image, paying plan-mode overhead for a typo fix.

## Files

| File | What it shows |
|---|---|
| [decision_rubric.md](decision_rubric.md) | The decision tree: direct vs plan vs Explore-then-decide. The criteria behind each branch. |
| [scenarios.md](scenarios.md) | Ten worked exam-style scenarios (monolith→microservices, single-file bugfix, 45-file library migration, public API change, flaky test, …) each with the right call and the **why**. |

## Run

This demo is reference documentation — no Python driver. Read the
rubric first, then the scenarios.

```bash
# Read the rubric, then the scenarios
less exam_demos_v2/task_3_4_plan_mode_vs_direct/decision_rubric.md
less exam_demos_v2/task_3_4_plan_mode_vs_direct/scenarios.md
```

## Three-way mode summary

| Mode | When | What you get |
|---|---|---|
| **Direct** | Scoped, obvious, one approach | Code changes immediately. Verify at the end. |
| **Plan mode** | Multi-file OR multi-approach OR load-bearing decision | A written plan with tradeoffs. Human approves before code is written. |
| **Explore subagent** | Read-heavy discovery before any decision | A condensed report (filenames + facts), main session stays clean. |

The three combine: **Explore → Plan → Direct (per chunk)** is the
canonical shape for a big migration.

## The exam Q5 trap

The wrong reflexes for monolith → microservices:

1. **Start coding the split right away** — you'll commit to a boundary
   the team hasn't agreed to. Expensive to undo.
2. **Ask the user to write a spec first** — that's offloading the
   decomposition work the model is supposed to do.
3. **Run direct mode but "be careful"** — there is no "be careful"
   knob that substitutes for getting the boundary right up front.

The right reflex: **plan mode**. The model proposes the boundary with
tradeoffs (HTTP vs queue, what moves vs what stays, data ownership),
the human picks, then execution proceeds per the plan.

## Anti-pattern contrast

| Anti-pattern | What goes wrong |
|---|---|
| Plan mode for a typo fix | Pure overhead. Direct it. |
| Direct mode for a 45-file migration | Halfway through, the model realizes the approach was wrong. Now there's partial state. |
| Explore subagent inline (no subagent) | Discovery noise (40 grep results, 50 file reads) pollutes the main context window. Subsequent turns get worse. |
| Plan mode + immediately ignoring the plan | The plan was overhead with no benefit. Either commit to following it or skip it. |
| Asking "should I use plan mode?" every turn | The decision is per-task, not per-turn. Decide once, then proceed. |
