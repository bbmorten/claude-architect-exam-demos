# Explicit Criteria vs. Vague Review Prompts

*(Task 4.1)* A self-contained demo for the CI/CD scenario: a code-comment
reviewer was generating too many false positives. The fix is **not** to add
"be conservative" or "only high-confidence" — those are not criteria the
model can apply. The fix is to **define what counts as a finding** with
concrete severity criteria and worked examples, and to drop self-reported
confidence scores entirely.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Explicit criteria beat vague instructions](../CONCEPTS.md#the-five-recurring-anti-patterns-exam-wide)**
  — "be conservative" is an *attitude*, not a decision rule. A categorical
  contract ("REPORT these two severities, DO NOT REPORT these two") is
  something the model can actually apply. This is the exam's recurring
  anti-pattern 3: prefer the root-cause fix over the elaborate one.
- **[Worked examples per criterion](../CONCEPTS.md#few-shot-prompting)** —
  the explicit prompt pairs every severity with a concrete code example, a
  few-shot technique: examples communicate judgment more reliably than
  prose descriptions.
- **Precision, recall, and false positives** — precision is the fraction of
  flags that are real; recall is the fraction of real problems that got
  flagged. False positives are the precision killers, and in a review tool
  they are what erodes reviewer trust. The fix here lifts precision
  *without* sacrificing recall.
- **[Self-reported confidence is not a signal](../CONCEPTS.md#escalation-and-handoff)**
  — the model generates both the finding *and* its confidence score, so the
  score is not independent evidence. The exam treats confidence scores as an
  unreliable proxy wherever they appear.

## Exam connection

- **Task 4.1** — *Design prompts with explicit criteria to improve precision
  and reduce false positives.*
- This demo embodies recurring **anti-pattern 3** from
  [the primer](../CONCEPTS.md#the-five-recurring-anti-patterns-exam-wide):
  when a reviewer over-flags, the most effective change is rewriting the
  criteria — not adding a confidence threshold, a routing classifier, or a
  second review layer.
- **Anti-pattern argued against:** "be conservative — only report
  high-confidence issues." Vague adjectives plus self-reported confidence
  produce false positives that erode trust in the whole review pipeline.

## Files

| File | What it shows |
|---|---|
| [prompt_vague.txt](prompt_vague.txt) | The original prompt — "check that comments are accurate", "be conservative", "report any comment that might be misleading", self-reported confidence. |
| [prompt_explicit.txt](prompt_explicit.txt) | The rewrite — two REPORT severities (`contradicts_behavior`, `stale_reference`) with code examples per severity, and two DO-NOT-REPORT severities (`imprecise_but_compatible`, `stylistic`). No confidence score. |
| [fixture_findings.json](fixture_findings.json) | 20 labeled comment situations with ground-truth flags and category labels. |
| [eval.py](eval.py) | Offline scorer. Simulates each prompt deterministically against the fixture and prints precision / recall / F1 lift. **No API key needed.** |

## Run

```bash
uv run python exam_demos_v2/task_4_1_explicit_criteria_vs_vague/eval.py
```

## What the eval shows

The vague prompt catches the real contradictions, but ALSO flags imprecise-
but-compatible comments and an occasional stylistic one. The explicit prompt
flags exactly the contradictions and stale references — same recall, far
fewer false positives.

| Prompt | Catches real contradictions | Over-flags imprecise/stylistic | Net effect |
|---|---|---|---|
| `prompt_vague.txt` | Yes | Yes (~half of imprecise + some stylistic) | Low precision, reviewer loses trust |
| `prompt_explicit.txt` | Yes | No | High precision, recall preserved |

## Anti-patterns this demo contrasts against

- **"Be conservative."** Has no operational meaning. The model can't conserve
  what it can't define.
- **Self-reported confidence scores.** The model is generating both the
  finding and its confidence, so a "low confidence" finding is noise. The
  severity contract IS the confidence — either the finding meets the
  contract or it doesn't.
- **"Report any comment that might be misleading."** Maximises recall at the
  cost of precision. When false-positive rate kills trust, temporarily
  disabling a high-FP category is sometimes the right call until the
  criterion can be sharpened.
