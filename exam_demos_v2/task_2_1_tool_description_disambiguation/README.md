# Task 2.1 — Tool Description Disambiguation

> **Task statement.** A customer-support agent has both a `get_customer`
> and a `lookup_order` tool. Both descriptions are minimal ("Get customer
> information.", "Look up an order."), and the model misroutes prompts
> like *"Look up customer 12345 and tell me their email"* — sometimes
> calling `lookup_order` because the prompt contains the word "look up".
> What's the fix?

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Tool](../CONCEPTS.md#tool)** — an action the model can take. Each tool is
  defined by exactly three things: a `name`, a `description`, and an
  `input_schema` (JSON Schema). Both files in this demo define the *same* two
  tools — only the descriptions differ.
- **[Tool description](../CONCEPTS.md#tool-description)** — the **primary
  mechanism the model uses to choose a tool**. It is a selection signal for
  the model, not documentation for humans. This whole demo is about what
  happens when that signal is too weak to disambiguate two similar tools.
- **[`tool_use` block](../CONCEPTS.md#tool_use-and-tool_result-blocks)** — when
  the model picks a tool, its assistant message carries a `tool_use` block
  with the tool's `name` and `input`. The live test reads that block's `name`
  to see where each prompt was routed.
- **[`tool_choice`](../CONCEPTS.md#tool_choice)** — controls whether the model
  may answer in prose instead of calling a tool. The live test sets
  `{"type": "any"}` so the model *must* pick a tool — it cannot dodge the
  routing decision we are measuring.

## Exam connection

- **Task 2.1** — *design effective tool interfaces with clear descriptions
  and boundaries.*
- **Maps to sample question Q2** — misrouting between `get_customer` and
  `lookup_order`. The correct answer is the *first, highest-leverage* fix:
  **rewrite the descriptions** with input formats, example queries, and
  when-to-use-vs-the-similar-tool boundaries — not add a routing classifier
  and not consolidate the two tools into one.
- **Anti-pattern this demo argues against:** shipping one-line descriptions
  ("Get customer information.") and compensating with extra machinery, when
  the root cause is that the model's primary selection signal — the
  description — carries no disambiguating information.

## What this demo teaches

- **Vague descriptions cause unreliable routing.** When two tools look
  superficially related, the model picks based on shallow lexical cues
  ("look up" → `lookup_order`) and gets it wrong half the time.
- **Three things to add to a description** to make routing reliable:
  1. **Input format** — explicit shape rules (regex, prefixes, examples)
     so the model can rule a tool in or out from the user's wording.
  2. **Example queries** — *what routes here, what does not*. The
     `DO NOT USE THIS TOOL for…` clause is as important as the positive
     examples.
  3. **Explicit boundary statements** — "use `get_customer` for
     account-wide questions; use `lookup_order` for a specific purchase".
- The whole tool list is in the model's context at routing time, so the
  description *is* the place to put disambiguation hints — not the system
  prompt.

## Files

| File | What it shows |
|---|---|
| [tools_bad.py](tools_bad.py) | The minimal-description pair (the anti-pattern). Two tools whose only description is `"Get customer information."` / `"Look up an order."`. Includes canned implementations for fair offline scoring. |
| [tools_good.py](tools_good.py) | The rewritten pair — input formats (`CUS-NNNNNN` vs. `ORD-NNNN`/`#NNNN`), 3 example queries that DO route here, 2 example queries that DO NOT, plus an explicit boundary line. |
| [eval.py](eval.py) | **Offline** — a labeled fixture of 10 user prompts mapped to the correct tool. A deterministic keyword-overlap scorer fakes LLM routing. Demonstrates the lift from bad → good. **No API key needed.** |
| [live_routing_test.py](live_routing_test.py) | **Live** — same fixture, but asks Claude (Haiku, raw Anthropic SDK) with `tool_choice={"type": "any"}` to actually pick a tool. Counts accuracy. |

## Run

```bash
# Offline — keyword-overlap router on both tool sets. NO API key needed.
uv run python exam_demos_v2/task_2_1_tool_description_disambiguation/eval.py

# Live — real Claude routing over the same 10 prompts.
uv run python exam_demos_v2/task_2_1_tool_description_disambiguation/live_routing_test.py
```

## The fixture (10 prompts → expected tool)

| Prompt | Expected |
|---|---|
| Look up customer CUS-000123 and tell me their email. | `get_customer` |
| Is CUS-000456 a gold-tier customer? | `get_customer` |
| What email is on file for customer CUS-000789? | `get_customer` |
| Show me the account profile for CUS-000222. | `get_customer` |
| Tell me the loyalty tier for customer CUS-000333. | `get_customer` |
| Where is order ORD-9912? | `lookup_order` |
| Has order #5567 shipped yet? | `lookup_order` |
| What was on order ORD-100200? | `lookup_order` |
| Did my order #4422 ship today? | `lookup_order` |
| Check the status of order ORD-77881. | `lookup_order` |

The "Look up customer …" prompt is the exam's misrouting trap — the words
"look up" appear in the `lookup_order` description, so a router that picks
on keyword overlap routes it incorrectly.

## Anti-pattern contrast

| | `tools_bad.py` | `tools_good.py` |
|---|---|---|
| description length | one sentence | input format + 3 positive examples + 2 negative examples + boundary |
| input schema | `id: string` | `customer_id` shape `CUS-NNNNNN` / `order_id` shape `ORD-NNNN[NN]` or `#NNNN` |
| disambiguating tokens in description | none unique to either tool | `CUS-`, `ORD-`, `#`, "profile", "tier", "shipped", "purchase" |
| offline routing accuracy | ~50% (coin flip on overlapping prompts) | ~100% (disjoint vocabulary per tool) |

The fix is mechanical: when two tools' descriptions could plausibly apply
to the same user wording, add input-format rules and the explicit "DO NOT
USE THIS TOOL when…" clause until the descriptions become structurally
disjoint.
