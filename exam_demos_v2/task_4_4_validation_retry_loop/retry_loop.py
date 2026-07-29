"""Retry-with-error-feedback loop for structured extraction.

Task 4.4: when the FIRST extraction passes the schema (Task 4.3) but fails
the SEMANTIC validators (validators.py), we don't just re-call the model
with the same prompt — we tell the model exactly what failed and what to
check. Bounded retries (default 2). When the source genuinely lacks the
information, retries are wasted, so the loop surfaces that as a final
unresolvable error.

The loop is decomposed so the OFFLINE driver (offline_demo.py) can feed it
canned LLM responses without an API key — `extractor` is just a callable
that maps (prompt, attempt_number) -> dict.

Live extractor (needs ANTHROPIC_API_KEY) is `live_extractor()`, lazy-built.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from validators import ValidationError, validate_all


Extractor = Callable[[str, int], dict[str, Any]]


@dataclass(frozen=True)
class RetryOutcome:
    success: bool
    final_extraction: dict[str, Any]
    attempts: int
    last_errors: list[ValidationError]
    unresolvable: bool        # info absent from source; retries cannot help


# ── CONCEPT: retry WITH error feedback ─────────────────────────────────────
# A blind retry re-sends the same prompt and hopes the dice land differently.
# A feedback retry CHANGES THE INPUT: document + the model's own failed
# output + per-field reason + remediation. The model can only correct what it
# can see failed — that is why generic "validation failed, try again"
# feedback doesn't work. See CONCEPTS.md#structured-tool-errors-and-iserror
def build_feedback_prompt(
    document: str,
    failed_extraction: dict[str, Any],
    errors: list[ValidationError],
    attempt: int,
) -> str:
    """Compose the next-attempt prompt: document + the failed JSON + per-error
    feedback. Putting the failed extraction in the prompt is key — the model
    can see exactly what it produced before, not just what failed."""
    error_block = "\n".join(
        f"  - field={e.field}\n    reason: {e.reason}\n    fix: {e.remediation}"
        for e in errors
    )
    return (
        f"Your previous extraction (attempt {attempt}) failed validation. "
        f"Re-extract from the document, addressing each error below.\n\n"
        f"Document:\n{document}\n\n"
        f"Previous extraction:\n{json.dumps(failed_extraction, indent=2, default=str)}\n\n"
        f"Validation errors:\n{error_block}\n\n"
        f"Return a corrected extraction matching the schema."
    )


# ── CONCEPT: when retry is wasted ──────────────────────────────────────────
# Retry-with-feedback can fix "the model made a mistake". It can NEVER fix
# "the information is not in the source document". The detected pattern: if
# the SAME error signature survives a feedback round — the model saw exactly
# what failed and still produced the same answer — the bottleneck is the
# source, not the model. Classify as unresolvable and stop paying for
# attempts. This is the retryable/non-retryable split from
# CONCEPTS.md#structured-tool-errors-and-iserror applied to validation.
def _detect_unresolvable(
    errors: list[ValidationError],
    history: list[list[ValidationError]],
) -> bool:
    """Stop retrying when:
      1. Every current error is flagged not-resolvable-by-retry, OR
      2. The same error signature has now appeared TWICE in a row — strong
         signal that the info is absent from source and feedback isn't
         helping. Cheaper than spending 3 retries to find out."""
    if errors and all(not e.resolvable_by_retry for e in errors):
        return True
    if len(history) >= 1 and history[-1]:
        prev_sig = {(e.field, e.reason) for e in history[-1]}
        curr_sig = {(e.field, e.reason) for e in errors}
        if curr_sig and curr_sig == prev_sig:
            return True
    return False


def extract_with_retry(
    document: str,
    extractor: Extractor,
    *,
    max_attempts: int = 3,
    source_signals: dict[str, bool] | None = None,
    log: Callable[[str], None] = print,
) -> RetryOutcome:
    """Drive the document through extract -> validate -> retry-with-feedback.

    `extractor(prompt, attempt)` is the only Anthropic-touching primitive.
    The offline driver passes a canned-response stub; the live driver
    passes `live_extractor()`.
    """
    prompt = (
        f"Extract structured invoice data from the document below. "
        f"Return ONLY a JSON object with fields: invoice_number, "
        f"vendor_name, invoice_date, total_amount, currency, line_items, "
        f"purchase_order_number, due_date, tax_amount, payment_method.\n\n"
        f"Document:\n{document}"
    )

    attempts = 0
    last_errors: list[ValidationError] = []
    extraction: dict[str, Any] = {}
    history: list[list[ValidationError]] = []

    # ── CONCEPT: bounded loop with a principled exit ──────────────────────
    # extract → validate → (feedback) → re-extract. Like the agentic loop,
    # the iteration cap is a SAFETY VALVE, not the primary exit: the loop
    # really ends on "validators pass" (success) or "unresolvable detected"
    # (retries can't help). See CONCEPTS.md#agentic-loop
    while attempts < max_attempts:
        attempts += 1
        log(f"  attempt {attempts}: extracting...")
        extraction = extractor(prompt, attempts)
        last_errors = validate_all(extraction, source_signals=source_signals)
        if not last_errors:
            log(f"  attempt {attempts}: PASSED validation.")
            return RetryOutcome(True, extraction, attempts, [], False)

        log(f"  attempt {attempts}: {len(last_errors)} validation error(s):")
        for e in last_errors:
            log(f"    - {e.field}: {e.reason}")

        if _detect_unresolvable(last_errors, history):
            log("  same error repeats — info likely absent from source. Stop retrying.")
            return RetryOutcome(False, extraction, attempts, last_errors, True)

        history.append(last_errors)
        # Build the feedback prompt for the NEXT attempt.
        prompt = build_feedback_prompt(document, extraction, last_errors, attempts)

    log(f"  exhausted {max_attempts} attempts.")
    return RetryOutcome(False, extraction, attempts, last_errors,
                        _detect_unresolvable(last_errors, history))


# ----------------------------------------------------------------------------
# Live extractor — lazy import so this module is safe to import offline.
# ----------------------------------------------------------------------------
def live_extractor() -> Extractor:
    """Build an Extractor backed by the Anthropic SDK + tool_use schema from
    Task 4.3. Lazy: the SDK is only imported when this function is called."""
    if not os.getenv("ANTHROPIC_API_KEY"):
        from dotenv import load_dotenv  # noqa: PLC0415
        load_dotenv(dotenv_path=Path(__file__).parent.parent.parent / ".env")

    import anthropic  # noqa: PLC0415
    # Re-use the schema from Task 4.3 — same shape, same contract.
    import sys  # noqa: PLC0415
    sys.path.insert(0, str(Path(__file__).parent.parent / "task_4_3_tool_use_structured_output"))
    from schemas import INVOICE_TOOL_SCHEMA  # type: ignore  # noqa: PLC0415

    client = anthropic.Anthropic()

    def _extract(prompt: str, attempt: int) -> dict[str, Any]:
        # ── CONCEPT: forced tool_choice ────────────────────────────────────
        # {"type": "tool", "name": ...} makes the model call THIS tool, so
        # every attempt returns a schema-conforming tool_use input — the
        # retry loop then only ever fights SEMANTIC errors, never JSON
        # syntax. See CONCEPTS.md#tool_choice
        response = client.messages.create(
            model="claude-sonnet-4-5",
            max_tokens=1024,
            tools=[INVOICE_TOOL_SCHEMA],
            tool_choice={"type": "tool", "name": "extract_invoice"},
            messages=[{"role": "user", "content": prompt}],
        )
        for block in response.content:
            if block.type == "tool_use" and block.name == "extract_invoice":
                return dict(block.input)
        return {}

    return _extract


def main() -> None:
    """Live driver — extract one invoice with the retry loop."""
    sample = (
        "Acme Widgets Inc.   Invoice INV-2024-0815   Date: 2024-08-15\n"
        "  Widget A   5 x 120.00 = 600.00\n"
        "  Widget B  10 x  45.00 = 450.00\n"
        "  Engraving  1 x  80.00 =  80.00\n"
        "  Tax (8%):  90.40\n"
        "  Total:    1220.40 USD\n"
    )
    extractor = live_extractor()
    outcome = extract_with_retry(sample, extractor, max_attempts=3)
    print("\n=== outcome ===")
    print(f"  success={outcome.success}  attempts={outcome.attempts}  "
          f"unresolvable={outcome.unresolvable}")
    print(json.dumps(outcome.final_extraction, indent=2, default=str))


if __name__ == "__main__":
    main()
