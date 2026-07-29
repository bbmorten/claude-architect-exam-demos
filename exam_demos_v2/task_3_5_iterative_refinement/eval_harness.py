"""Offline eval harness — scores each prompt against fixture I/O.

Each prompt variant in `prompts/` represents a refinement technique.
The harness simulates a deterministic fake-LLM that produces a
progressively better implementation as the prompt improves:

  v1 prose-only      → basic implementation (handles common cases, drops edges)
  v2 with examples   → matches example shapes, still rough on un-shown cases
  v3 test-driven     → passes all 10 stated tests
  v4 interview       → assumed asks the right Qs → near-perfect
  v5 batch fixes     → fixes the interacting bugs without regression

There is NO API call. The "model output" for each prompt is a
hand-written implementation that mimics what we'd expect at each
refinement stage. The harness scores them against a labeled fixture
of (input, expected) cases.

The point: see the lift between techniques materialize as test pass
rate, not as anecdote.

What this teaches
-----------------
Refinement is measurement, not vibes. Each technique changes WHAT the
prompt communicates (examples > prose; assertions > examples; an extra
question round trip > guessing), and a labeled fixture turns the effect
into a number you can compare across variants.

Concept map:
    few-shot examples   → CONCEPTS.md#few-shot-prompting
    verify-then-iterate → CONCEPTS.md#agentic-loop
    round trips         → CONCEPTS.md#message-user--assistant

Run:
    uv run python eval_harness.py
"""

from __future__ import annotations

import re
import sys
import unicodedata
from dataclasses import dataclass


# -------------------------------------------------------------------
# Fixture: labeled (input, expected) pairs covering the spectrum.
# -------------------------------------------------------------------
# ── CONCEPT: ground-truth fixture (measure, don't anecdote) ────────────────
# A labeled set of (input, expected) pairs is what turns "the prompt feels
# better" into a pass rate. The same fixture scores every variant, so the
# lift between refinement techniques is a comparable number — the offline
# equivalent of an eval suite. Note it includes NEGATIVE space too: empty
# input, punctuation-only, and a non-string that must raise.
FIXTURE: list[tuple[object, object]] = [
    ("Hello World", "hello-world"),
    ("  Trim This  ", "trim-this"),
    ("Multiple   spaces", "multiple-spaces"),
    ("Already-hyphenated", "already-hyphenated"),
    ("-leading and trailing-", "leading-and-trailing"),
    ("Café & Crème", "cafe-creme"),
    ("What?! Is this.", "what-is-this"),
    ("", ""),
    ("!!!", ""),
    ("foo--bar", "foo-bar"),
    ("a.b.c", "a-b-c"),
    ("UPPER lower", "upper-lower"),
    ("  ", ""),
    (123, TypeError),
]


# -------------------------------------------------------------------
# Five fake-LLM implementations, one per refinement stage.
# These are NOT the answer — they're what each prompt typically elicits.
# -------------------------------------------------------------------
# ── CONCEPT: offline driver (fake LLM) ─────────────────────────────────────
# No API call anywhere: each function below is a hand-written stand-in for
# what the corresponding prompt typically elicits from a model. That keeps
# the demo deterministic and key-free while still showing the real effect —
# the PROMPT is the variable, the fixture is the constant.

# ── CONCEPT: vague prose is not an instruction ─────────────────────────────
# "Be careful with edge cases" names no edge, so it cannot steer anything —
# the model handles the cases it would have handled anyway. This is the
# baseline every later technique is measured against.
def slugify_v1_prose_only(s):
    """Vague prose elicits a vague implementation: lowercase + spaces→dashes
    + strip punctuation. Misses diacritics, non-string handling, run-collapse,
    trim, leading/trailing strip."""
    if not isinstance(s, str):
        return ""
    s = s.lower()
    s = re.sub(r"[^a-z0-9 -]", "", s)
    s = s.replace(" ", "-")
    return s


# ── CONCEPT: few-shot examples ─────────────────────────────────────────────
# Prompt v2 adds 7 concrete input→output pairs. Examples carry precision
# prose can't: "Café & Crème" → "cafe-creme" pins down diacritic folding
# AND what happens to "&" in one line. But examples only cover what they
# SHOW — the un-shown non-string case still slips through here.
# See CONCEPTS.md#few-shot-prompting
def slugify_v2_with_examples(s):
    """Examples shape the output: now handles diacritics, trims, collapses
    runs of spaces, strips leading/trailing dashes. Still doesn't raise on
    non-string (no example said so explicitly enough)."""
    if not isinstance(s, str):
        return ""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower()
    s = re.sub(r"[^a-z0-9\s-]", "", s)
    s = re.sub(r"\s+", "-", s.strip())
    s = re.sub(r"-+", "-", s)
    return s.strip("-")


def _correct_slugify(s):
    if not isinstance(s, str):
        raise TypeError("slugify expects a string")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower()
    # Convert non-alphanumeric to space (incl. existing dashes, dots, &)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    s = s.strip()
    s = re.sub(r"\s+", "-", s)
    return s


# ── CONCEPT: test-driven refinement (the loop's verify step) ───────────────
# Prompt v3 pastes the full test suite and says "iterate until green".
# That is the agentic loop's gather → act → VERIFY cycle applied to prompt
# design: tests assert the negative space examples can't (must RAISE on
# 123, punctuation-only → empty), so completion is checked, not hoped for.
# See CONCEPTS.md#agentic-loop
def slugify_v3_test_driven(s):
    """Explicit tests force every edge: diacritics, runs, non-string raise,
    empty stays empty, punctuation-only collapses to empty."""
    return _correct_slugify(s)


# ── CONCEPT: interview pattern (spend a round trip, buy a spec) ────────────
# Prompt v4 has the model ask up to 5 clarifying questions FIRST. The
# answers arrive as ordinary user messages — the model knows only what the
# conversation contains, so making the spec explicit in messages beats
# letting it guess a "reasonable default" that's wrong for your system.
# See CONCEPTS.md#message-user--assistant
def slugify_v4_interview(s):
    """Interview pattern surfaces all the same edges as v3 plus whatever the
    human asked back. Modeled as identical-correct here."""
    return _correct_slugify(s)


# ── CONCEPT: batch fixes for interacting bugs ──────────────────────────────
# Prompt v5's four bugs interact through STEP ORDERING (fold before strip,
# collapse after all dash-introducing steps, strip after collapse). Fixed
# one at a time, each fix regresses the last and the conversation
# oscillates; fixed together, the pipeline lands in one consistent state.
def slugify_v5_batch_fixes(s):
    """The four interacting bugs from prompt 5, fixed together: ordering
    of folding → punctuation→space → collapse → strip is correct."""
    return _correct_slugify(s)


VARIANTS = {
    "01_prose_only":    slugify_v1_prose_only,
    "02_with_examples": slugify_v2_with_examples,
    "03_test_driven":   slugify_v3_test_driven,
    "04_interview":     slugify_v4_interview,
    "05_batch_fixes":   slugify_v5_batch_fixes,
}


# -------------------------------------------------------------------
# Scoring
# -------------------------------------------------------------------

@dataclass
class Result:
    variant: str
    passed: int
    failed: int
    failures: list[str]

    @property
    def total(self) -> int:
        return self.passed + self.failed

    @property
    def pct(self) -> float:
        return 100.0 * self.passed / self.total if self.total else 0.0


def _run_one(fn, inp, expected):
    if expected is TypeError:
        try:
            fn(inp)
            return False
        except TypeError:
            return True
        except Exception:
            return False
    try:
        return fn(inp) == expected
    except Exception:
        return False


def evaluate(fn) -> tuple[int, int, list[str]]:
    passed = failed = 0
    failures: list[str] = []
    for inp, expected in FIXTURE:
        if _run_one(fn, inp, expected):
            passed += 1
        else:
            failed += 1
            actual: object
            try:
                actual = fn(inp)
            except Exception as e:
                actual = f"raised {type(e).__name__}"
            failures.append(
                f"    in={inp!r:>30}  expected={expected!r}  got={actual!r}"
            )
    return passed, failed, failures


def main() -> int:
    results: list[Result] = []
    for name, fn in VARIANTS.items():
        p, f, fails = evaluate(fn)
        results.append(Result(name, p, f, fails))

    print()
    print("Refinement-technique scoreboard")
    print("=" * 60)
    print(f"{'prompt variant':<22} {'passed':>8} {'failed':>8} {'pct':>8}")
    print("-" * 60)
    for r in results:
        print(f"{r.variant:<22} {r.passed:>8} {r.failed:>8} {r.pct:>7.1f}%")
    print()

    print("Failures by variant:")
    for r in results:
        if r.failed:
            print(f"\n  {r.variant} ({r.failed} failed):")
            for line in r.failures:
                print(line)
    print()

    print("Takeaway: examples beat prose, tests beat examples, "
          "interview matches tests (when the Qs are right), and batch "
          "fixes preserve all earlier gains.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
