# Few-Shot Examples for Varied Document Formats

*(Task 4.2)* A self-contained demo for the Structured Extraction scenario:
the source documents come in wildly different formats — inline-citation
prose, narrative paragraphs, numbered bibliographies, tables, informal
field-notes. A zero-shot prompt with detailed prose instructions handles the
easy formats and falls over on the rest. **2-4 well-chosen examples beat
prose for consistency** because the examples teach the disambiguation
strategy, not just the schema.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Few-shot prompting](../CONCEPTS.md#few-shot-prompting)** — giving the
  model a handful (typically 2–4) of concrete input→output examples instead
  of relying on prose instructions alone. Examples communicate format and
  judgment more reliably than description.
- **[Reasoning shown for ambiguous cases](../CONCEPTS.md#few-shot-prompting)**
  — each example here is input → *Reasoning* → output. Showing the reasoning
  for an ambiguous case teaches the model to *generalize* to novel patterns
  rather than memorizing the specific cases.
- **[Message (user / assistant)](../CONCEPTS.md#message-user--assistant)** —
  each extraction is one stateless API call: a single `user` message in, one
  `assistant` message out. Every call must contain everything the model
  needs — which is why the examples ride inside the prompt itself.
- **Hallucination reduction** — the zero-shot prompt's "if a field is
  unclear, do your best" invites fabrication; the few-shot prompt shows
  `null` and `uncertainty_note` in use, so the model has a modeled way to
  say "approximate" or "absent" (the same instinct as
  [nullable fields](../CONCEPTS.md#structured-output-tool-use--json-schema)
  in Task 4.3).

## Exam connection

- **Task 4.2** — *Use few-shot prompting to improve output consistency and
  quality.*
- The exam framing: when detailed instructions still produce inconsistent
  output across varied inputs, few-shot examples are the highest-leverage
  fix — and the examples must be chosen to cover the *ambiguous* cases, with
  their reasoning visible.
- **Anti-pattern argued against:** piling on more prose instructions ("be
  careful with fractions, watch for citations…") or repeating easy examples
  — neither gives the model a concrete pattern for the hard shapes.

## Files

| File | What it shows |
|---|---|
| [zero_shot.py](zero_shot.py) | Live extraction with prose-only instructions. No examples. The brittle baseline. |
| [few_shot.py](few_shot.py) | Same task + 3 worked examples covering the ambiguous-format cases: inline citation, bibliography + fraction phrase, informal field-notes. Each example shows input → reasoning → output. |
| [fixture_documents/](fixture_documents/) | Five short documents in different formats discussing the same population data. |
| [eval.py](eval.py) | Offline scorer. Uses canned LLM outputs to compare both prompts deterministically against ground truth. **No API key needed.** |

## Run

```bash
# Offline comparison — no API key needed.
uv run python exam_demos_v2/task_4_2_few_shot_examples/eval.py

# Live (needs ANTHROPIC_API_KEY in .env)
uv run python exam_demos_v2/task_4_2_few_shot_examples/zero_shot.py
uv run python exam_demos_v2/task_4_2_few_shot_examples/few_shot.py
```

## Documents in the fixture

| Document | Format | The tricky thing it tests |
|---|---|---|
| `doc1_inline_citation.txt` | Prose with `(Patel et al., 2024)` | Lifting the citation from an inline paren |
| `doc2_bibliography.txt` | Prose + numbered references | Resolving `[1]` to the right entry; converting "one-eighth" to 12.5% |
| `doc3_narrative.txt` | Ranger's field narrative | Converting "just shy of 200 from 220" to a percent |
| `doc4_table.txt` | ASCII table | Clean format — both prompts handle it |
| `doc5_informal.txt` | Lowercase shorthand notes | "12ish%" approximation; lowercased "pat patel" |

## Why few-shot wins here

Zero-shot prose tells the model **what** to extract. Few-shot also tells it
**how to handle the weird shapes** the source documents come in. Three
examples were chosen specifically to cover the three failure modes (informal
phrasing, fraction-to-percent, citation resolution), and the example bodies
include a Reasoning section so the disambiguation step is visible to the model.

## Anti-patterns this demo contrasts against

- **Pile-of-prose instructions** ("be careful with fractions, watch for
  citations, normalize informal phrasing"). The instructions grow without
  bound, conflict with each other, and the model still doesn't have a
  concrete pattern to follow.
- **Many examples of one format.** Repetition of the same easy format
  doesn't generalize. The examples must cover the AMBIGUOUS cases.
- **Examples without reasoning.** Input → output without showing the
  reasoning step deprives the model of the disambiguation strategy.
