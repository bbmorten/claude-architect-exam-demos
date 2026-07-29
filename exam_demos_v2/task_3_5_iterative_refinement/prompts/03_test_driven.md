<!-- ── CONCEPT: test-driven refinement ──
The test suite IS the spec: assertions cover the negative space examples
can't (must RAISE on non-string, punctuation-only → empty), and "iterate
until every assertion holds" makes completion verifiable — the agentic
loop's verify step, applied to prompting.
See CONCEPTS.md#agentic-loop -->

# Prompt v3 — test-driven

Implement `slugify(input: str) -> str` so that **all** of the following
tests pass. Iterate on your implementation until every assertion holds.

```python
import pytest

def test_basic():
    assert slugify("Hello World") == "hello-world"

def test_trim():
    assert slugify("  Trim This  ") == "trim-this"

def test_runs_collapse():
    assert slugify("Multiple   spaces") == "multiple-spaces"

def test_already_hyphenated():
    assert slugify("Already-hyphenated") == "already-hyphenated"

def test_leading_trailing_hyphens_stripped():
    assert slugify("-leading and trailing-") == "leading-and-trailing"

def test_diacritics_folded():
    assert slugify("Café & Crème") == "cafe-creme"

def test_punctuation_stripped():
    assert slugify("What?! Is this.") == "what-is-this"

def test_empty():
    assert slugify("") == ""

def test_only_punctuation():
    assert slugify("!!!") == ""

def test_non_string_raises():
    with pytest.raises(TypeError):
        slugify(123)
```

Write the code, then mentally run each test before submitting.
