<!-- ── CONCEPT: interview pattern ──
Spend one extra user↔assistant round trip to make the spec explicit
BEFORE any code. The model only knows what the conversation contains —
answered questions become part of the message history, replacing the
"reasonable default" it would otherwise guess.
See CONCEPTS.md#message-user--assistant -->

# Prompt v4 — interview pattern (ask first, then build)

I want a `slugify` function. Before you write any code, ask me up to
five clarifying questions. Then I'll answer them, and ONLY THEN should
you implement the function.

Topics worth asking about (don't ask all of them — pick the most
load-bearing):

- How should diacritics / non-ASCII be handled?
- Should punctuation become empty, or a separator?
- What about underscores, dots, slashes?
- Maximum length? Truncation behavior?
- Case sensitivity rules?
- Behavior on empty input, whitespace-only, non-string input?

After my answers, write the function — and at the end of your reply,
list every clarification I gave you so we have a written spec.
