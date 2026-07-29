# exam_demos_v2 — Design Notes (teaching edition)

`exam_demos_v2/` is the **study-oriented** rebuild of the original
`exam_demos/` set. Same 30
demos (one per CCAF Foundations task statement), same working code, same
pure-core / offline-driver / live-demo structure — but re-annotated so a student
learns the **fundamental concepts** by reading the code.

The goal of v2, in one line: **if a demo shows code for a "turn," it explains
what a turn is.**

## How v2 was built

1. **Copied** `exam_demos/` → `exam_demos_v2/` verbatim, so the proven, tested
   code is the starting point (v2 changed the teaching, not the behavior).
2. **Wrote [CONCEPTS.md](CONCEPTS.md)** — one authoritative fundamentals primer,
   grounded in the official Claude Code docs (glossary, *How Claude Code works*,
   the Agent SDK agent-loop page) and the Claude API reference. It is the single
   source of truth for every definition; demos link into its anchors.
3. **Enriched every demo with Claude Fable 5.** Five subagents (one per exam
   domain) added the teaching layer against a shared enrichment spec, using
   CONCEPTS.md's exact wording and anchors.
4. **Verified**: every offline driver still runs with no `ANTHROPIC_API_KEY`;
   all `CONCEPTS.md#anchor` references resolve; run-command paths point at
   `exam_demos_v2/`.

## The teaching layer (what each demo gets)

On top of the v1 template (pure-core module, offline driver, optional live demo,
README), every v2 demo adds:

- **In-code concept annotations** — a greppable `# ── CONCEPT: <name> ──` block
  wherever the code first touches a fundamental. It explains the *concept*, not
  the line, in 2–5 lines, and ends with a `CONCEPTS.md#<anchor>` link. ~150
  across the tree; find them with `grep -rn "── CONCEPT:" exam_demos_v2/`.
- **README "## Concepts in this demo"** — a short glossary of the 3–7
  fundamentals the demo exercises, each linked to the primer.
- **README "## Exam connection"** — the task ID, the sample question it maps to
  (e.g. Q1, Q7), and the anti-pattern it argues against.

## Invariants preserved from v1

- **Pure core** — data model / policy / logic, no SDK imports at module top.
- **Offline driver** — runs with no API key and no network; demonstrates the
  pattern deterministically (fake-LLM stub or labeled fixture + scorer).
- **Live demo** (where meaningful) — Claude Agent SDK or raw Anthropic SDK,
  imported lazily. **Model strings are unchanged from v1** (Sonnet / Opus); v2
  did not switch demos to Fable 5 — Fable 5 was the model that *wrote* the
  teaching, not a runtime change.
- **Two pointer demos** reuse existing top-level demos rather than duplicating:
  - `task_2_2_structured_errors/` → `../structured_errors_demo/`
  - `task_4_6_multi_instance_multi_pass_review/` → `../multi_pass_review/`
  (their external targets are untouched; only the local README/`independent_reviewer.py`
  got the teaching layer).

## Layout

```text
exam_demos_v2/
├── README.md          # teaching-first index (start here for the demo list)
├── CONCEPTS.md        # the fundamentals primer (start here to learn the terms)
├── PLAN.md            # this file
└── task_<D>_<T>_<slug>/
    ├── README.md      # + "Concepts in this demo" and "Exam connection"
    └── *.py / config  # + "── CONCEPT:" annotations
```

## Running

```bash
# from the repository root
uv run python exam_demos_v2/task_<D>_<T>_<slug>/<driver>.py
```

Offline drivers need no key. Live demos need `ANTHROPIC_API_KEY` in `.env` and
the global `@anthropic-ai/claude-code` CLI.
