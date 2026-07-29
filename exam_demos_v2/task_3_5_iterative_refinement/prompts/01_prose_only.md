<!-- ── CONCEPT: vague prose ──
"Be careful with edge cases" names no edge, so the model cannot act on
it. This is the baseline the other four prompts improve on.
See CONCEPTS.md#few-shot-prompting -->

# Prompt v1 — prose only

Generate a function `slugify(input: str) -> str` that turns a title
into a URL slug. It should be lowercase, replace spaces with dashes,
and strip punctuation. Be careful with edge cases.
