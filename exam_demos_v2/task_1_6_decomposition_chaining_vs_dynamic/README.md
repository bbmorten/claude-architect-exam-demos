# Decomposition: Prompt-Chaining vs Single-Shot

*(Task 1.6 / exam Q12)* For a multi-file PR review, prompt chaining
(per-file local pass → cross-file integration pass) outperforms a single-shot
"review these N files" prompt. The single-shot baseline suffers from
**attention dilution** — issues in any one file get washed out by the
surrounding files of context — so recall drops as N grows.

This demo uses a small 8-file corpus (3 seeded bugs) so the pattern is
visible in seconds. The full 50-file version is at
[`multi_pass_review/`](../../multi_pass_review/) in the repo root.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **Prompt chaining (static decomposition)** — when the task's shape is
  known up front ("one pass per file, then synthesize"), chain fixed steps.
  Contrast with **dynamic decomposition**, where an orchestrator spawns
  [subagents](../CONCEPTS.md#subagent) reactively based on what the previous
  step returned (demos [task_1_2](../task_1_2_coordinator_subagent_research/)
  and [task_1_3](../task_1_3_subagent_context_passing/)).
- **[Context window](../CONCEPTS.md#context-window)** — the model's finite
  working memory. Each pass-1 call holds *one* file, so the model's full
  attention is on it; the monolithic prompt spends the same budget on all 8
  at once.
- **[Lost in the middle](../CONCEPTS.md#lost-in-the-middle)** / attention
  dilution — models reliably use content at the beginning and end of a long
  input but may overlook the middle. That is why the monolithic review
  silently drops the low-prominence bugs.
- **Integration pass** — pass 2 consumes only the compact pass-1 findings,
  never the raw files: the same "return a summary, keep the exploration out
  of the parent's context" idea as a
  [subagent](../CONCEPTS.md#subagent).

## Exam connection

- **Task 1.6** — *task decomposition strategies (prompt chaining vs. dynamic
  decomposition).*
- **Maps to exam Q12** — the multi-file PR review: per-file local pass +
  cross-file integration pass beats one giant prompt.
- **Anti-pattern this demo argues against:** the monolithic single-shot
  review — recall drops as file count grows, and the failure is silent
  because the output still reads as a complete review.

## Files

| File | What it shows |
|---|---|
| [corpus_gen.py](corpus_gen.py) | Deterministic 8-file corpus generator. 3 of the 8 carry seeded bugs (off-by-one, SQL injection, mutable default). Writes to `./corpus/` and emits `ground_truth.json`. |
| [chained_review.py](chained_review.py) | The recommended pattern. Pass 1 reviews each file **independently** (one LLM call per file). Pass 2 synthesizes cross-file (sev/category grouping, theme detection). **Offline by default** via a fake-LLM stub; pass `--live` with `ANTHROPIC_API_KEY` for the real model. |
| [monolithic_baseline.py](monolithic_baseline.py) | The anti-pattern: every file concatenated into one prompt. Models attention-dilution by keeping only the security finding from the per-file results — the off-by-one and mutable-default bugs are dropped. |

## Run

```bash
# Offline — chained review with the fake-LLM stub.
uv run python exam_demos_v2/task_1_6_decomposition_chaining_vs_dynamic/chained_review.py

# Offline — monolithic baseline; counts how many findings are lost.
uv run python exam_demos_v2/task_1_6_decomposition_chaining_vs_dynamic/monolithic_baseline.py

# Live pass-1 (real LLM per file), deterministic pass-2 synthesizer.
uv run python exam_demos_v2/task_1_6_decomposition_chaining_vs_dynamic/chained_review.py --live
```

## Why chaining (when the task has structure)

| Property | Single-shot | Chained |
|---|---|---|
| Per-file attention | Diluted across N files | Full per file |
| Repro / partial reruns | All-or-nothing | Re-run any one file |
| Findings dedupe / theme detection | Implicit, fragile | Explicit pass-2 |
| Failure mode | Silent recall drop | Easy to inspect each pass |

## When to choose dynamic decomposition instead

Chaining (the pattern in this demo) is a STATIC decomposition: you know up
front the work is "one pass per file", then "synthesize". For tasks whose
shape isn't known up front — open-ended research, debugging an unfamiliar
system — use **dynamic** decomposition: an orchestrator-led loop that spawns
subagents reactively based on what the previous step returned. The
coordinator demos in [[task-1-2]] and [[task-1-3]] are dynamic.

## Anti-pattern contrast

The monolithic baseline concatenates all 8 files into one user message. In the
fake-LLM model used here, the dilution is approximated by keeping only the
security finding (which stands out lexically). In a real run with a frontier
model the effect is softer but the direction is consistent: per-file pass-1
finds bugs the monolithic prompt drops, especially low-prominence ones
(mutable default, off-by-one slice arithmetic) that are easy to glance past
in a long context.
