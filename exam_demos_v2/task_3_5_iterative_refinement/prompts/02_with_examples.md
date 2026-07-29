<!-- ── CONCEPT: few-shot examples ──
Concrete input→output pairs carry precision prose can't: one line pins
down diacritic folding AND what "&" becomes. Cover the edge CLASSES
(trim, runs, empty, already-hyphenated) — but remember examples only
teach what they show. See CONCEPTS.md#few-shot-prompting -->

# Prompt v2 — prose + examples

Generate a function `slugify(input: str) -> str` that turns a title
into a URL slug.

Examples (input → output):

- `"Hello World"` → `"hello-world"`
- `"  Trim This  "` → `"trim-this"`
- `"Already-hyphenated"` → `"already-hyphenated"`
- `"Café & Crème"` → `"cafe-creme"`              # diacritics folded
- `"Multiple   spaces"` → `"multiple-spaces"`     # runs collapse
- `"-leading and trailing-"` → `"leading-and-trailing"`
- `""` → `""`                                     # empty stays empty

Reject input that is not a string (raise `TypeError`).
