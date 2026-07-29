"""Semantic validators for invoice extractions.

Task 4.4: Schema (Task 4.3) prevents SYNTACTIC errors. Semantic errors —
line items don't sum to total, dates don't parse, currency is inconsistent
— still slip through. This module is the pure validator layer.

Each validator returns a list of `ValidationError`s. Empty list = pass.

`ValidationError` carries:
  - field     : the JSON pointer to the problem field
  - reason    : why it failed (machine-checkable description)
  - remediation: what the agent should do to fix it on retry

The remediation strings are written so they can be dropped directly into the
retry prompt — see retry_loop.py's `build_feedback_prompt`. That is the
"retry with error feedback" pattern: don't just say "validation failed",
say "field X failed because Y; here's what to check on retry".

There is a hard ceiling on what retries can fix: information that is
genuinely absent from the source document. Validators should classify the
error so the retry policy can recognise "unresolvable" and stop wasting
tokens. `resolvable_by_retry` is that classification.

No SDK imports.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any


# ── CONCEPT: structured errors, not booleans ──────────────────────────────
# Same design as a well-built MCP tool error (errorCategory, isRetryable,
# remediation): a bare "failed" flag strips the agent of everything it needs
# to recover. field + reason localize the problem; remediation is written to
# drop straight into the retry prompt; resolvable_by_retry is the isRetryable
# split that stops wasted retries. See CONCEPTS.md#structured-tool-errors-and-iserror
@dataclass(frozen=True)
class ValidationError:
    field: str
    reason: str
    remediation: str
    resolvable_by_retry: bool = True   # False => info absent from source


def _to_decimal(x: Any) -> Decimal | None:
    try:
        return Decimal(str(x))
    except (InvalidOperation, TypeError, ValueError):
        return None


# ── CONCEPT: semantic validation ──────────────────────────────────────────
# The schema (Task 4.3) already guaranteed this extraction *parses*: types,
# required fields, enums, nullability. These validators check what a JSON
# Schema cannot express: cross-field arithmetic (sum-to-total), format
# meaning (ISO dates), real-world constraints (ISO 4217). The JSON being
# valid says nothing about the numbers being right.
# See CONCEPTS.md#structured-output-tool-use--json-schema
def line_items_sum_to_total(extraction: dict) -> list[ValidationError]:
    """The line totals must sum to (total - tax)."""
    items = extraction.get("line_items") or []
    if not items:
        return [ValidationError(
            field="line_items",
            reason="empty line_items array",
            remediation=(
                "Re-read the document and extract every line item including "
                "fees and adjustments."
            ),
        )]

    line_sum = Decimal("0")
    for i, li in enumerate(items):
        lt = _to_decimal(li.get("line_total"))
        if lt is None:
            return [ValidationError(
                field=f"line_items[{i}].line_total",
                reason=f"line_total is not numeric: {li.get('line_total')!r}",
                remediation="Each line_total must be a number — strip currency symbols.",
            )]
        line_sum += lt

    total = _to_decimal(extraction.get("total_amount"))
    if total is None:
        return [ValidationError(
            field="total_amount",
            reason="total_amount not numeric",
            remediation="Ensure total_amount is a number, not a string with commas/$.",
        )]

    tax = _to_decimal(extraction.get("tax_amount")) or Decimal("0")
    expected_subtotal = total - tax
    diff = abs(line_sum - expected_subtotal)

    if diff > Decimal("0.05"):
        return [ValidationError(
            field="line_items / total_amount",
            reason=(
                f"line_items sum to {line_sum}, but total ({total}) - tax "
                f"({tax}) = {expected_subtotal}. Off by {diff}."
            ),
            remediation=(
                "Re-extract the line items — one is likely missing, duplicated, "
                "or has the wrong line_total. Then re-confirm tax and total."
            ),
        )]
    return []


def dates_parse(extraction: dict) -> list[ValidationError]:
    """invoice_date and due_date (if present) must be ISO YYYY-MM-DD."""
    errors: list[ValidationError] = []
    for field in ("invoice_date", "due_date"):
        v = extraction.get(field)
        if v is None:
            continue
        try:
            date.fromisoformat(v)
        except (TypeError, ValueError):
            errors.append(ValidationError(
                field=field,
                reason=f"{field}={v!r} is not ISO 8601 YYYY-MM-DD",
                remediation=(
                    f"Reformat {field} to YYYY-MM-DD. "
                    f"E.g. '15/08/2024' -> '2024-08-15'."
                ),
            ))
    return errors


def currency_consistent(extraction: dict) -> list[ValidationError]:
    """currency must be uppercase ISO 4217 (3-letter alpha code)."""
    cur = extraction.get("currency")
    if cur is None:
        return [ValidationError(
            field="currency",
            reason="currency missing",
            remediation="Add the currency code (USD, EUR, GBP, ...).",
        )]
    if not isinstance(cur, str) or len(cur) != 3 or not cur.isalpha() or cur != cur.upper():
        return [ValidationError(
            field="currency",
            reason=f"currency={cur!r} is not a 3-letter uppercase code",
            remediation="Use the ISO 4217 alpha-3 code, e.g. USD not 'us dollars'.",
        )]
    return []


def required_field_present(extraction: dict, *, source_signals: dict[str, bool]
                           ) -> list[ValidationError]:
    """purchase_order_number is OPTIONAL — null is fine — but if the
    upstream parser detected a PO# in the source and the extraction has
    purchase_order_number=null, that is an UNRESOLVABLE inconsistency only
    if source_signals['has_po'] is False. Otherwise, it's resolvable
    (model missed it).

    For demo purposes we model source_signals as a side input from a
    pre-parser. In production this would come from a regex sweep over the
    raw document."""
    if extraction.get("purchase_order_number") is None and source_signals.get("has_po"):
        return [ValidationError(
            field="purchase_order_number",
            reason="source has a PO# pattern but extraction returned null",
            remediation="Look for 'PO:', 'Purchase Order #' in the source and extract it.",
        )]
    return []


def validate_all(extraction: dict, *, source_signals: dict[str, bool] | None = None
                 ) -> list[ValidationError]:
    """Run all semantic validators, collect errors."""
    sigs = source_signals or {}
    return (
        line_items_sum_to_total(extraction)
        + dates_parse(extraction)
        + currency_consistent(extraction)
        + required_field_present(extraction, source_signals=sigs)
    )
