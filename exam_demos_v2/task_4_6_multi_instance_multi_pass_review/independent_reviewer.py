"""Independent-reviewer pattern — the generator should NOT review itself.

Task 4.6: A model that just GENERATED a piece of code is a poor reviewer of
it. Its reasoning context — the assumptions it made, the corners it cut, the
"obviously correct" leaps — biases what it sees when asked to review. A
SECOND independent client (separate conversation, no shared history,
optionally a different model + a reviewer-only system prompt) catches what
the generator missed.

This file demonstrates the structural difference with two scenarios:

  - SELF_REVIEW : same conversation, same context. The model says "looks
                  good to me" because it just convinced itself the code was
                  right.
  - INDEPENDENT : a fresh client with only the code (not the reasoning
                  trail) is forced to read what's actually there. It
                  catches the bug.

Live mode (needs ANTHROPIC_API_KEY in .env):
    uv run python exam_demos_v2/task_4_6_multi_instance_multi_pass_review/independent_reviewer.py

Offline mode (no API key) prints canned outputs that illustrate the
structural pattern — useful for teaching even where the API is unavailable.
"""

from __future__ import annotations

import os
from pathlib import Path

GENERATION_PROMPT = (
    "Write a Python function `find_largest(nums)` that returns the largest "
    "number in a list. Handle the empty-list case by returning None. "
    "Show me the code and a brief explanation of edge cases handled."
)

# A code sample with a SUBTLE BUG that a generator will defend, and an
# independent reviewer will flag:
#   - Uses `max(nums) if nums else None` — fine for [].
#   - BUT does not handle the None-in-list case: max([1, None, 3]) raises.
# (We hard-code this sample in offline mode for determinism.)
BUGGY_CODE = '''\
def find_largest(nums):
    """Return the largest number in nums, or None if nums is empty."""
    if not nums:
        return None
    return max(nums)
'''

REVIEW_PROMPT_TEMPLATE = (
    "You are a senior code reviewer. The following Python function will run "
    "in production where inputs may include None values, NaN, and mixed "
    "types. Review it for correctness and robustness. List concrete bugs "
    "and edge cases the author missed. Be specific.\n\n```python\n{code}\n```"
)


def _canned_self_review() -> str:
    """Anti-pattern: same conversation as the generator. The model defends
    its earlier choice."""
    return (
        "Looks good! The function handles the empty-list edge case by "
        "returning None, and `max()` is the idiomatic way to find the "
        "largest number. No issues to report."
    )


def _canned_independent_review() -> str:
    """Independent reviewer instance — fresh context, only the code."""
    return (
        "Bug: `max(nums)` raises TypeError when nums contains None "
        "(`max([1, None, 3])` -> TypeError). The function should either "
        "filter out None or document the precondition. Also missing:\n"
        " - NaN handling: `max([1.0, float('nan'), 2.0])` returns NaN.\n"
        " - Mixed types: `max([1, '2'])` raises TypeError.\n"
        " - Empty after filtering: if all elements are None, post-filter "
        "we'd return None — but the current code raises instead.\n"
        "Recommend explicit precondition + filtering + a separate "
        "validation path."
    )


# ── CONCEPT: canned outputs (the offline-driver pattern) ──────────────────
# No API call happens here — the two canned reviews above encode the
# STRUCTURAL difference between self-review and independent review, so the
# lesson is demonstrable deterministically with no API key. The live path
# below shows the same contrast with real calls.
def offline_demo() -> None:
    print("=" * 74)
    print(" Independent reviewer — OFFLINE demo (no API key needed)")
    print("=" * 74)
    print("\nGenerator produced (with bug — does not handle None in list):")
    print("-" * 74)
    print(BUGGY_CODE)
    print("-" * 74)

    print("\n● SELF-REVIEW (anti-pattern): same conversation, same context")
    print("  Result:")
    for line in _canned_self_review().split(". "):
        if line.strip():
            print(f"    {line.strip()}.")

    print("\n● INDEPENDENT REVIEW: fresh client, only the code (no reasoning trail)")
    print("  Result:")
    for line in _canned_independent_review().split("\n"):
        if line.strip():
            print(f"    {line.strip()}")
    print()
    print("-" * 74)
    print("  The two clients share NO context. The independent reviewer can't")
    print("  rationalize away the bug because it never saw the generator's")
    print("  internal justification — it only sees what's actually in the code.")
    print("-" * 74)


def live_demo() -> None:
    """Live: two genuinely independent Anthropic clients."""
    import anthropic  # noqa: PLC0415

    print("=" * 74)
    print(" Independent reviewer — LIVE")
    print("=" * 74)

    # CLIENT 1 — generator. We KEEP its conversation history for the
    # self-review step.
    generator = anthropic.Anthropic()
    gen_messages = [{"role": "user", "content": GENERATION_PROMPT}]
    gen_response = generator.messages.create(
        model="claude-sonnet-4-5",
        max_tokens=600,
        messages=gen_messages,
    )
    code_text = "".join(b.text for b in gen_response.content if b.type == "text")
    print("\n--- Generator output ---")
    print(code_text)

    # SELF-REVIEW (anti-pattern): continue the generator's conversation.
    # ── CONCEPT: self-review keeps the reasoning context ───────────────────
    # The API is stateless — the model "knows" exactly what is in the message
    # list we send. By APPENDING the review request to the generator's own
    # history, the reviewer sees its own assumptions and justifications and
    # defends them instead of re-examining the code.
    # See CONCEPTS.md#message-user--assistant
    gen_messages.append({"role": "assistant", "content": code_text})
    gen_messages.append({"role": "user", "content": (
        "Now review your own code for correctness and robustness against "
        "inputs containing None, NaN, mixed types. List concrete bugs."
    )})
    self_review = generator.messages.create(
        model="claude-sonnet-4-5", max_tokens=400, messages=gen_messages,
    )
    print("\n--- SELF-REVIEW (same client, full history) ---")
    print("".join(b.text for b in self_review.content if b.type == "text"))

    # INDEPENDENT REVIEWER — second client, fresh conversation, only the code.
    # ── CONCEPT: independent reviewer instance ─────────────────────────────
    # A fresh message list containing ONLY the code — no shared history, so
    # the generator's reasoning-context bias cannot follow it. A
    # reviewer-only system prompt sharpens the role. This is the
    # multi-INSTANCE half of Task 4.6; the multi-PASS half (per-file passes
    # + cross-file integration) lives in ../../multi_pass_review/.
    # See CONCEPTS.md#message-user--assistant
    reviewer = anthropic.Anthropic()
    indep = reviewer.messages.create(
        model="claude-sonnet-4-5", max_tokens=500,
        system="You are a senior code reviewer. Be specific about bugs.",
        messages=[{
            "role": "user",
            "content": REVIEW_PROMPT_TEMPLATE.format(code=code_text),
        }],
    )
    print("\n--- INDEPENDENT REVIEW (fresh client, code-only) ---")
    print("".join(b.text for b in indep.content if b.type == "text"))


def main() -> None:
    # Allow forcing offline mode for teaching contexts without an API key.
    force_offline = os.getenv("OFFLINE") == "1"
    if not force_offline and not os.getenv("ANTHROPIC_API_KEY"):
        from dotenv import load_dotenv  # noqa: PLC0415
        load_dotenv(dotenv_path=Path(__file__).parent.parent.parent / ".env")
    if force_offline or not os.getenv("ANTHROPIC_API_KEY"):
        offline_demo()
        return
    live_demo()


if __name__ == "__main__":
    main()
