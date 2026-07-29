# Iterative Prompt Refinement

*(Task 3.5)* A self-contained demo of five refinement techniques applied
to the same task — generating a `slugify(input: str) -> str` function —
each producing a measurably better result than the last.

The core teaching: **examples beat prose, tests beat examples, and the
interview pattern beats both when the spec is incomplete**. Batch fixes
matter when bugs interact through ordering. The harness makes the lift
visible as a pass-rate number, not an anecdote.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Few-shot prompting](../CONCEPTS.md#few-shot-prompting)** — giving the
  model a handful of concrete input→output examples instead of relying on
  prose instructions alone. Examples communicate format and judgment more
  reliably than description — the v1→v2 lift in the scoreboard is this
  concept measured.
- **[Agentic loop](../CONCEPTS.md#agentic-loop)** — gather context → take
  action → **verify results** → repeat until done. Test-driven refinement
  (v3) turns the verify step into the prompt itself: iterate until every
  assertion holds, instead of hoping prose was understood.
- **[Message (user / assistant)](../CONCEPTS.md#message-user--assistant)** —
  the interview pattern (v4) spends one extra user↔assistant round trip to
  make the spec explicit *before* any code. The model does not remember
  anything you don't send, so the clarifications must land in the
  conversation as messages.
- **[The five recurring anti-patterns](../CONCEPTS.md#the-five-recurring-anti-patterns-exam-wide)** —
  the exam-wide "proportionate fix" instinct. It cuts both ways here:
  vague prose under-specifies, but interview-patterning a trivial
  function over-engineers.

## Exam connection

- **Task 3.5** — *apply iterative refinement techniques to improve
  outputs.*
- **No single sample question maps here**, but the same instinct is
  tested in Domain 4 (Task 4.2, few-shot prompting): *when detailed
  instructions still produce inconsistent output, concrete examples are
  the highest-leverage fix.*
- **Anti-pattern this demo argues against:** "be careful with edge cases"
  — an instruction the model cannot act on because it names no edge — and
  fixing interacting bugs one at a time, which regresses or oscillates
  instead of converging.

## Files

| File | What it shows |
|---|---|
| [prompts/01_prose_only.md](prompts/01_prose_only.md) | The vague-prose baseline. "be careful with edge cases" — useless instruction. |
| [prompts/02_with_examples.md](prompts/02_with_examples.md) | Same task + 7 input→output examples covering the main edge classes. |
| [prompts/03_test_driven.md](prompts/03_test_driven.md) | The full pytest suite **first**. Implementation iterates until every assertion holds. |
| [prompts/04_interview_pattern.md](prompts/04_interview_pattern.md) | Claude asks up to 5 clarifying questions BEFORE coding. The output is a function + a written spec. |
| [prompts/05_batch_fixes.md](prompts/05_batch_fixes.md) | Four interacting bugs fixed in one pass — sequential fixes would either regress or fail to converge. |
| [eval_harness.py](eval_harness.py) | Offline harness. Models a fake-LLM whose output gets progressively better as the prompt does. Scores each against a labeled fixture. **Pure Python — no API key.** |

## Run

```bash
uv run python exam_demos_v2/task_3_5_iterative_refinement/eval_harness.py
```

Typical output (the lift is intentional and reproducible):

```
prompt variant           passed   failed      pct
------------------------------------------------------------
01_prose_only                 6        8    42.9%
02_with_examples             12        2    85.7%
03_test_driven               14        0   100.0%
04_interview                 14        0   100.0%
05_batch_fixes               14        0   100.0%
```

## Decision: which technique for which situation

| Situation | Technique |
|---|---|
| You can describe the task in one paragraph and you know what success looks like | **Examples** — show, don't tell. |
| You have a written behavior contract (tests, type spec, schema) | **Test-driven** — paste the contract, iterate to green. |
| The spec is incomplete and you don't yet know what edge cases matter | **Interview pattern** — let Claude surface the open questions, then answer them in writing. |
| Multiple bugs whose fixes interact (ordering of steps matters) | **Batch fixes** — fix together, not in sequence. |
| The task is simple and well-known to the model | **Prose only** is fine. Don't over-engineer the prompt. |

## Why each step lifts the score

| Step | What changes | Why it helps |
|---|---|---|
| Prose → examples | Adds concrete I/O pairs | Examples disambiguate what "strip punctuation" means for `&`, dots, leading dashes. Words can't carry that precision. |
| Examples → tests | Adds assertions on un-shown cases (TypeError on non-string, punctuation-only → empty) | Tests cover **negative space** examples don't — what the function should NOT produce, what it should raise. |
| Tests → interview | Surfaces the hidden questions before code | Avoids "the model picked a reasonable default that's wrong for our system". The spec becomes explicit. |
| One fix at a time → batch | All fixes land in one consistent state | Sequential fixes regress: fix A, but A's new code path triggers B's bug again. Or B's fix exposes C as latent. |

## Anti-pattern contrast

| Anti-pattern | What goes wrong |
|---|---|
| "Be careful with edge cases" | Cannot be acted on. Tells the model to try harder without telling it where. |
| One vague example | Looks like a hint, conveys no constraint. Add 3-5 examples spanning the edge classes. |
| Tests + prose that contradict each other | The model picks one, you don't know which. Pick a source of truth (the tests) and remove the prose. |
| Interview pattern for a trivial task | "Ask me 5 questions about a `validateEmail(s)` function" — wastes a round trip. Use it when the spec is genuinely ambiguous. |
| Sequential bug fixes when bugs interact | Each fix regresses the last. Symptom: the conversation oscillates between two bug reports forever. |
