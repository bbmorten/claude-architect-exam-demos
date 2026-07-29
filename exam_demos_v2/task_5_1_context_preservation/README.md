# Context Preservation Across a Long Customer-Support Session

*(Task 5.1)* A multi-issue customer-support session naturally grows past the
useful context-window size. Three failure modes show up together: (1) the
**progressive summarizer** drops numerics, dates, and order IDs while keeping
narrative; (2) **verbose tool output** stuffs context with fields the agent
will never use; (3) **load-bearing facts buried mid-prompt** get *lost in the
middle* — the same fact placed first is recalled, placed in the middle is
hedged or hallucinated.

The fix is structural, not stylistic:

- **Persistent case-facts block** — a small, structured prefix re-injected
  verbatim on every turn. The model never has to recall it from earlier
  messages or trust a summary.
- **Tool-output projection** — return only the 5 fields the current branch
  needs; the other 35 stay on the server.
- **Position-aware ordering** — load-bearing facts go at the top (or bottom).
  Filler in the middle.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Context window](../CONCEPTS.md#context-window)** — the model's working
  memory for a session: conversation history, file contents, tool outputs,
  CLAUDE.md, system instructions. It is finite, and tool outputs consume it
  disproportionately to their relevance — which is why `trim_tool_output.py`
  projects a 40-field record down to 5.
- **[Lost in the middle](../CONCEPTS.md#lost-in-the-middle)** — models reliably
  use information at the *beginning* and *end* of a long input but may overlook
  content buried in the *middle*. `position_demo.py` holds content constant and
  varies only position: the same fact is recalled when placed first, hedged
  when buried.
- **[Compaction](../CONCEPTS.md#compaction)** — automatic summarization of the
  conversation when the context window approaches its limit. The risk: naive
  summarization loses precise numerics, dates, and stated expectations —
  exactly what `progressive_summarize_naive()` makes visible.
- **[Message (user / assistant)](../CONCEPTS.md#message-user--assistant)** —
  the API is stateless: you resend the full message history on every request,
  and the model knows only what that request contains. That is what makes the
  case-facts block work — it is re-injected *verbatim* into every prompt, so
  the model never has to recall the facts from a summary.

## Exam connection

- **Task 5.1** — *manage conversation context to preserve critical information
  across a long session.*
- **Anti-pattern argued against:** trusting progressive summarization to carry
  transactional facts — a narrative summary paraphrases away the order IDs,
  dollar amounts, and dates the agent needs in order to act. Keep those in a
  persistent structured block that is never summarized.

## Files

| File | What it shows |
|---|---|
| [case_facts.py](case_facts.py) | The persistent `CaseFacts` dataclass + `render_block()` that produces the verbatim prefix injected into every prompt. Includes `progressive_summarize_naive()` — a deliberately careless summarizer that drops dollar amounts, order IDs, and ISO dates — so you can see exactly what survives the block and what doesn't. **Pure — no SDK.** |
| [trim_tool_output.py](trim_tool_output.py) | A mock 40-field order record and `trim_for_returns(order) → 5 fields`. Prints the approximate token saving (~85% reduction) and explains when to trim. **Pure — no SDK.** |
| [position_demo.py](position_demo.py) | Key-first vs. key-buried prompts of identical content. Offline mode uses canned answers that illustrate the lost-in-the-middle effect; `--live` calls the real Anthropic SDK so you can reproduce it. |

## Run

```bash
# Offline — no API key needed:
uv run python exam_demos_v2/task_5_1_context_preservation/case_facts.py
uv run python exam_demos_v2/task_5_1_context_preservation/trim_tool_output.py
uv run python exam_demos_v2/task_5_1_context_preservation/position_demo.py

# Live — repros lost-in-the-middle with real model calls:
uv run python exam_demos_v2/task_5_1_context_preservation/position_demo.py --live
```

## Decision contract

| Symptom in the session | Cause | Mitigation |
|---|---|---|
| Agent confused about which order is which after 30+ turns | summarizer ate order IDs | persistent case-facts block |
| Agent forgets refund deadline mid-conversation | summarizer dropped ISO dates | persistent case-facts block |
| Context window near limit, lots of redundant tool data | 40-field records returned in full | `trim_for_returns`-style projection |
| Agent hedges or hallucinates a fact that IS in the prompt | fact is buried mid-prompt under filler | put fact at top (or bottom) |
| Multi-issue session — second issue introduced mid-call | facts about issue 1 paraphrased away | append new facts to the block, never collapse |

## Anti-pattern contrast

| Naive | Why it breaks | Replace with |
|---|---|---|
| "Trust the summary" | summarizer is a narrative tool, not a fact store — it paraphrases digits | persistent block re-injected verbatim |
| "Return the full payload, the model can ignore the rest" | every extra field is tokens of dilution + faster path to summarization | projection per branch |
| "Put context at the end, the question at the start" | both *ends* survive; the *middle* is where attention falls off | key facts first OR last, filler in the middle |
| "Increase max-tokens / use a bigger model" | scales linearly with cost; doesn't fix lost-in-the-middle | structural ordering |
