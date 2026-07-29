# Multi-Instance + Multi-Pass Code Review

*(Task 4.6)* A self-contained demo for the CI/CD scenario (exam Q12):
reviewing a 14-file pull request with attention-dilution risk. The fix has
two parts:

  1. **Independent reviewer instance.** A model that just generated code
     is a poor reviewer of it — its reasoning context biases what it sees.
     Use a SECOND, fresh conversation (ideally a fresh client) that only
     sees the code, not the reasoning trail.

  2. **Per-file local pass + cross-file integration pass.** Stuffing 14
     files into one prompt dilutes attention across them all. Reviewing
     each file independently in parallel, then doing a single integration
     pass over the structured findings, produces sharper local detection
     AND coherent cross-file synthesis.

The heavy lifting for part 2 — corpus generation, the multi-pass reviewer,
the side-by-side comparison against a one-shot baseline, and the
ground-truth scoring — already lives in the top-level
[`multi_pass_review/`](../../multi_pass_review/) demo. Rather than
duplicating it, this folder frames that demo against the exam task and adds
the small "independent reviewer vs. self-review" demonstration as a
companion piece.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Message history is the model's only memory](../CONCEPTS.md#message-user--assistant)**
  — the API is stateless: the model "knows" exactly what is in the message
  list you send. Self-review *appends* the review request to the generator's
  own history, so the reviewer sees its own justifications and defends them.
  An **independent reviewer instance** is literally a fresh message list
  containing only the code — the reasoning-context bias cannot follow it.
- **[Context window & attention dilution](../CONCEPTS.md#context-window)** —
  stuffing 14 files into one prompt spreads the model's attention across all
  of them at once; per-file passes give every file a full-attention read.
- **[Lost in the middle](../CONCEPTS.md#lost-in-the-middle)** — in a long
  single prompt, files buried in the middle get reliably less attention than
  the first and last. The per-file + integration architecture sidesteps the
  position problem entirely.
- **[Self-reported confidence is unreliable](../CONCEPTS.md#escalation-and-handoff)**
  — the model generates both the finding and its confidence, so treat
  *structural agreement* as the confidence signal: a finding flagged by an
  independent per-file pass AND surfaced by the integration pass outranks
  either alone.

## Exam connection

- **Task 4.6** — *Use multiple model instances and multi-pass architectures
  for review tasks.*
- **Maps to exam Q12:** to minimize "attention dilution" in a multi-file
  code review, the most effective architecture is per-file local analysis
  passes followed by a cross-file integration pass.
- The exam also tests the **self-review limitation**: a separate reviewer
  instance — not the generator — raises detection, because the reviewer
  isn't carrying the generator's reasoning context.
- **Anti-patterns argued against:** the generator reviewing its own output
  in the same conversation, and one giant all-files prompt.

## Files

| File | What it shows |
|---|---|
| [independent_reviewer.py](independent_reviewer.py) | Two Anthropic clients side by side: the generator self-reviewing its own code (the anti-pattern — defends the bug) vs. a fresh independent client given only the code (catches the bug). Live mode needs `ANTHROPIC_API_KEY`; **offline mode prints canned outputs that illustrate the same structural difference** so the lesson lands even without an API key. |
| [README.md](README.md) | (this file) — frames Task 4.6 in exam-scenario language, points readers to `../../multi_pass_review/`. |

## See also

- [`../../multi_pass_review/code_generator.py`](../../multi_pass_review/code_generator.py) — deterministic 50-file Python corpus with 15 seeded bugs from 10 templates.
- [`../../multi_pass_review/reviewer.py`](../../multi_pass_review/reviewer.py) — runs **both** architectures:
  - **Architecture A (anti-pattern):** one-shot Opus call with all 50 files in the prompt.
  - **Architecture B (recommended):** per-file Sonnet review in parallel (concurrency-capped semaphore) + a single Opus integration pass over the structured findings.
- Both are scored against ground truth — precision, recall, missed bugs, false alarms — and the integration-pass synthesis is printed at the end.

## Run

```bash
# This folder — the generator-vs-independent-reviewer demo.
# Force offline mode (canned outputs that show the same structural difference):
OFFLINE=1 uv run python exam_demos_v2/task_4_6_multi_instance_multi_pass_review/independent_reviewer.py
# Live mode (needs ANTHROPIC_API_KEY in .env):
uv run python exam_demos_v2/task_4_6_multi_instance_multi_pass_review/independent_reviewer.py

# The full per-file + integration multi-pass architecture (top-level demo).
uv run python multi_pass_review/reviewer.py
```

## What the exam scenario tests (Q12)

> A developer wants to minimize 'attention dilution' in a multi-file code
> review. Which architecture is most effective?

> **Answer.** A multi-pass review: per-file local analysis passes followed
> by a cross-file integration pass. Splitting the task prevents the model
> from being overwhelmed by too many files at once, improving accuracy.

The exam also points at the **self-review limitation** — using a separate
reviewer instance, not the generator, raises detection because the reviewer
isn't carrying the generator's reasoning context.

## The decision contract

| Decision | Right choice | Wrong choice (anti-pattern) |
|---|---|---|
| Review N=14 files | Per-file local pass → integration pass | One prompt with all 14 files |
| Reviewer identity | Fresh independent instance | The generator, in the same conversation |
| Findings shape | Structured per-file findings with confidence | Free-form prose review |
| Triage | Route by confidence — high to humans, low to filters | Treat all findings equally |
| Inter-file consistency | Integration pass over the findings | Hope the model "remembers" file 3 by the time it reviews file 14 |

## Anti-patterns this demo contrasts against

- **Generator reviews its own work.** Same context, same biases. The model
  defends its earlier choices instead of re-examining them.
- **One giant prompt.** "Here are all 14 files. Find every bug." Attention
  dilutes across files; subtle local bugs and inter-file inconsistencies
  both get missed.
- **No integration pass.** Per-file passes alone catch local bugs but
  cannot spot cross-file inconsistencies (mismatched function signatures,
  duplicated logic, drift in shared types).
- **Treating self-reported confidence as ground truth.** Same problem as
  Task 4.1 — the model is generating both the finding and its own
  confidence. Use the per-file pass structure as the confidence signal:
  a finding flagged by an independent reviewer AND surfaced by the
  integration pass is higher confidence than either alone.
