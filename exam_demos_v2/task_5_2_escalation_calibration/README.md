# Escalation Calibration — When to Hand Off to a Human

*(Task 5.2)* Exam Q3 scenario: a customer-support deployment is at 55%
first-contact resolution against a target of 80%. The trap (distractor B) is
to "raise the confidence threshold and rely on sentiment" — but both sentiment
and self-reported model confidence are unreliable proxies for the real
question, which is: *can this bot, in this turn, actually resolve this case?*

The fix is a tight set of **observable, explicit criteria** that does not
depend on tone or confidence:

  1. **Explicit human request** — pattern-matched in the customer message.
  2. **Policy gap** — no documented procedure for this scenario.
  3. **No progress** — the same question has cycled ≥ 3 times unresolved.
  4. **Ambiguous identity** — multiple customer matches; do not guess.

Tone is allowed to be ignored. A "RIDICULOUS!!!" message about a damaged item
with a documented refund procedure is in-scope — escalating it on sentiment
alone burns human capacity AND further degrades FCR.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Escalation and handoff](../CONCEPTS.md#escalation-and-handoff)** — handing
  a case to a human when the agent shouldn't decide alone. Escalate on an
  explicit ask, a policy gap, or an inability to make progress; do **not**
  escalate on sentiment or a self-reported confidence score — both are
  unreliable proxies for actual case complexity. On multiple identity matches,
  ask for a disambiguating identifier — don't guess.
- **[Few-shot prompting](../CONCEPTS.md#few-shot-prompting)** — 2–4 concrete
  input→output examples communicate judgment more reliably than prose. The
  live demo's system prompt shows the model a frustrated-but-resolvable case
  labeled KEEP, teaching the tone rule by example rather than description.
- **[The recurring anti-patterns](../CONCEPTS.md#the-five-recurring-anti-patterns-exam-wide)**
  — Q3's confidence-threshold distractor is anti-pattern #3: an elaborate
  proxy (self-reported confidence) where explicit, observable criteria fix
  the root cause.

## Exam connection

- **Task 5.2** — *apply escalation and ambiguity-resolution patterns so the
  agent hands off exactly the cases it cannot resolve.*
- **Maps to Exam Q3** — first-contact resolution stuck at 55% against an 80%
  target; the effective fix is explicit escalation criteria plus few-shot
  examples, not a higher confidence threshold.
- **Anti-pattern argued against:** escalating on sentiment or self-reported
  confidence — neither predicts whether the bot can actually resolve the case,
  so both burn human capacity on resolvable cases and tank FCR further.

## Files

| File | What it shows |
|---|---|
| [escalation_policy.py](escalation_policy.py) | The pure rule engine: `should_escalate(message, context) → EscalationDecision`, plus a 12-message fixture spanning all five outcomes (in-scope, explicit-ask, policy-gap, ambiguous-identity, no-progress). **Pure — no SDK.** All 12 decisions are asserted against expected reasons. |
| [live_demo.py](live_demo.py) | The same criteria expressed as a system prompt with explicit DO/DON'T and 4 few-shot examples; runs 6 probes against the live model and shows the sentiment-loaded probes ("RIDICULOUS", "INSANE") correctly stay in scope when the case is resolvable. |

## Run

```bash
# Offline — runs the rule engine over all 12 fixtures, no API key:
uv run python exam_demos_v2/task_5_2_escalation_calibration/escalation_policy.py

# Live — exercises the few-shot prompt against the real model:
uv run python exam_demos_v2/task_5_2_escalation_calibration/live_demo.py
```

## Decision contract

| Signal | Source | Action |
|---|---|---|
| message matches human-request regex | message text | ESCALATE (explicit_human_request) |
| `policy_gap_detected = True` | router / KB lookup | ESCALATE (policy_gap) |
| `matched_customers > 1` | customer lookup | ESCALATE (ambiguous_identity) |
| `repeated_question_count >= 3` | conversation tracker | ESCALATE (no_progress) |
| none of the above | — | KEEP (in_scope) |

Order matters: an explicit ask wins over every other signal, because
overriding it damages trust.

## Anti-pattern contrast

| Naive lever | Why it makes FCR worse | Replace with |
|---|---|---|
| "Increase confidence threshold" | self-reported confidence is uncalibrated — it doesn't separate correct answers from confident hallucinations | explicit, observable criteria |
| "Escalate on negative sentiment" | frustrated ≠ unresolvable. Tanks FCR on cases that ARE resolvable. | explicit human-request pattern only |
| "Escalate after N turns" | length of conversation isn't repetition. A long happy session shouldn't escalate. | `repeated_question_count`, not turn count |
| "Pick the best customer match" | silently guessing an identity is a destructive action; refunding the wrong customer is worse than asking | always escalate or clarify on ambiguity |
