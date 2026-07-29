# Claude Certified Architect — Foundations: Teaching Demos

**30 self-contained, runnable teaching demos — one per task statement in the
*Claude Certified Architect — Foundations* (CCAF) exam guide — organized into
the exam's 5 domains.**

Every demo is built to be *studied*, not just executed: a fundamentals primer
([CONCEPTS.md](exam_demos_v2/CONCEPTS.md)) defines every core term the exam is
built on, ~150 greppable `# ── CONCEPT: <name> ──` annotations in the code link
back into it, and each demo's README has a **Concepts in this demo** glossary
and an **Exam connection** section mapping it to the task ID and sample
question it answers.

> **Start here → [exam_demos_v2/CONCEPTS.md](exam_demos_v2/CONCEPTS.md)** for
> the fundamentals (turns, `stop_reason`, tool results, subagents, hooks, MCP,
> sessions, `tool_choice`, structured output, Message Batches, context
> windows, provenance), then
> **[exam_demos_v2/README.md](exam_demos_v2/README.md)** for the full index of
> all 30 demos.

## The five domains

| Domain | Exam weight | Demos |
|---|---|---|
| 1 — Agentic Architecture & Orchestration | 27% | 7 |
| 2 — Tool Design & MCP Integration | 18% | 5 |
| 3 — Claude Code Configuration & Workflows | 20% | 6 |
| 4 — Prompt Engineering & Structured Output | 20% | 6 |
| 5 — Context Management & Reliability | 15% | 6 |

## What every demo looks like

Each `exam_demos_v2/task_<D>_<T>_<slug>/` folder follows the same template:

- **Pure core module** — the data model / policy / logic, with no SDK imports
  at module top-level.
- **Offline driver** — runs with **no `ANTHROPIC_API_KEY` and no network**,
  demonstrating the pattern deterministically (a fake-LLM stub returning
  canned `tool_use` blocks, or a labeled fixture plus a heuristic scorer).
- **Live demo** (where meaningful) — Claude Agent SDK or raw Anthropic SDK,
  imported lazily inside the functions that need it.
- **README.md** — the scenario, a files table, run instructions, the concepts
  it teaches, and the anti-pattern it argues against.

Two tasks reuse fuller companion demos that live at the repository root
instead of duplicating them:

- **Task 2.2** (structured tool errors) → [structured_errors_demo/](structured_errors_demo/) —
  an `errorCategory` / `isRetryable` error contract, a mock MCP server that
  returns every category, and a pure retry/escalate recovery policy.
- **Task 4.6** (multi-instance, multi-pass review) → [multi_pass_review/](multi_pass_review/) —
  per-file local passes + a cross-file integration pass over a generated
  50-file corpus, scored against ground truth versus a one-shot baseline.

## Quick start

Prerequisites: [uv](https://docs.astral.sh/uv/) (it will provision the pinned
Python automatically).

```bash
git clone https://github.com/bbmorten/claude-architect-exam-demos.git
cd claude-architect-exam-demos
uv sync
```

Run any **offline driver** — no API key, no network:

```bash
uv run python exam_demos_v2/task_1_4_prereq_gate_handoff/prereq_gate.py
uv run python exam_demos_v2/task_5_2_escalation_calibration/escalation_policy.py
uv run python structured_errors_demo/recovery.py
```

Each demo's README lists its drivers; the full driver-per-task table is in
[exam_demos_v2/README.md](exam_demos_v2/README.md).

### Live demos

The live paths call the Claude API and need two more things:

1. An API key in a `.env` file at the repository root (copy
   [.env.example](.env.example) and fill in `ANTHROPIC_API_KEY`).
2. The Claude Code CLI installed globally — the Claude Agent SDK shells out
   to it:

   ```bash
   npm install -g @anthropic-ai/claude-code
   ```

## Repository layout

```text
.
├── README.md                  # this file
├── pyproject.toml             # uv-managed dependencies
├── exam_demos_v2/
│   ├── README.md              # index of all 30 demos (start here for the list)
│   ├── CONCEPTS.md            # the fundamentals primer (start here to learn)
│   ├── PLAN.md                # design notes: how the teaching edition was built
│   └── task_<D>_<T>_<slug>/   # 30 demo folders, one per exam task statement
├── structured_errors_demo/    # companion demo for task 2.2
└── multi_pass_review/         # companion demo for task 4.6
```

## Finding the teaching layer

The concept annotations are greppable:

```bash
grep -rn "── CONCEPT:" exam_demos_v2/
```

## Disclaimer

This is a personal study project. It is not affiliated with, endorsed by, or
an official resource of Anthropic; the exam name is referenced only to
describe what the demos teach. Live demos call the Claude API and incur normal
API usage costs.
