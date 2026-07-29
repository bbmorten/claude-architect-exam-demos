"""Offline driver for the validation retry loop — NO API key needed.

Task 4.4: drives `retry_loop.extract_with_retry` with a deterministic
fake-LLM stub that returns CANNED extractions. Three scenarios:

  1) converges_on_attempt_2
     Attempt 1 has a sum-to-total mismatch (one line item missing).
     Attempt 2 — having seen the validation error in the prompt — emits
     the correct extraction. Loop exits with success after 2 attempts.

  2) malformed_date_recovers
     Attempt 1 emits invoice_date='15/08/2024' (wrong format).
     Attempt 2 fixes to '2024-08-15'. Success.

  3) unresolvable_missing_info
     The 'source document' has no purchase_order_number. But the upstream
     signal `has_po=True` triggers the required_field_present validator.
     Two attempts both come back with purchase_order_number=null — because
     the info is genuinely absent. The loop classifies as UNRESOLVABLE and
     stops wasting retries.

The point: structured feedback + bounded retries fix FIXABLE errors and
recognise UNRESOLVABLE ones, instead of burning calls forever.

Run:
    uv run python exam_demos_v2/task_4_4_validation_retry_loop/offline_demo.py
"""

from __future__ import annotations

from retry_loop import extract_with_retry


# ── CONCEPT: fake-LLM stub (the offline-driver pattern) ────────────────────
# `extract_with_retry` is parametric in `extractor` — any callable mapping
# (prompt, attempt) -> dict. A deterministic stub returning canned responses
# per attempt exercises the SAME loop the live path runs, so the pattern is
# demonstrable and testable with no API key and no network.

# Canned responses keyed by (scenario, attempt) — one entry per attempt.
# The fake-LLM stub looks up its next response from this table.

SCENARIOS = {
    "converges_on_attempt_2": {
        "document": (
            "Acme Widgets   INV-2024-0815   2024-08-15\n"
            "  Widget A   5 x 120.00 = 600.00\n"
            "  Widget B  10 x  45.00 = 450.00\n"
            "  Engraving  1 x  80.00 =  80.00\n"
            "  Tax 90.40   Total 1220.40 USD\n"
        ),
        "source_signals": {},
        "responses": [
            # Attempt 1 — missing the engraving line. Sum 1050+90.40 != 1220.40.
            {
                "invoice_number": "INV-2024-0815", "vendor_name": "Acme Widgets",
                "invoice_date": "2024-08-15", "currency": "USD",
                "total_amount": 1220.40, "tax_amount": 90.40,
                "line_items": [
                    {"description": "Widget A", "quantity": 5, "unit_price": 120.00, "line_total": 600.00},
                    {"description": "Widget B", "quantity": 10, "unit_price": 45.00, "line_total": 450.00},
                ],
                "purchase_order_number": None,
            },
            # Attempt 2 — sees the feedback, adds the missing line.
            {
                "invoice_number": "INV-2024-0815", "vendor_name": "Acme Widgets",
                "invoice_date": "2024-08-15", "currency": "USD",
                "total_amount": 1220.40, "tax_amount": 90.40,
                "line_items": [
                    {"description": "Widget A", "quantity": 5, "unit_price": 120.00, "line_total": 600.00},
                    {"description": "Widget B", "quantity": 10, "unit_price": 45.00, "line_total": 450.00},
                    {"description": "Engraving", "quantity": 1, "unit_price": 80.00, "line_total": 80.00},
                ],
                "purchase_order_number": None,
            },
        ],
    },

    "malformed_date_recovers": {
        "document": (
            "Coffee Stop   RCPT-0001   15/08/2024\n"
            "  Latte 1 x 4.75 = 4.75   Total 4.75 USD\n"
        ),
        "source_signals": {},
        "responses": [
            # Attempt 1 — wrong date format.
            {
                "invoice_number": "RCPT-0001", "vendor_name": "Coffee Stop",
                "invoice_date": "15/08/2024", "currency": "USD",
                "total_amount": 4.75,
                "line_items": [
                    {"description": "Latte", "quantity": 1, "unit_price": 4.75, "line_total": 4.75},
                ],
                "purchase_order_number": None,
            },
            # Attempt 2 — fixed.
            {
                "invoice_number": "RCPT-0001", "vendor_name": "Coffee Stop",
                "invoice_date": "2024-08-15", "currency": "USD",
                "total_amount": 4.75,
                "line_items": [
                    {"description": "Latte", "quantity": 1, "unit_price": 4.75, "line_total": 4.75},
                ],
                "purchase_order_number": None,
            },
        ],
    },

    # ── CONCEPT: the unresolvable case ─────────────────────────────────────
    # Both attempts return the same null — because the PO# genuinely isn't in
    # the source. Feedback cannot conjure absent information; the loop must
    # detect the repeated error signature and stop, not burn the budget.
    "unresolvable_missing_info": {
        "document": (
            "Quick Mart   QM-771   2024-08-15\n"
            "  Snacks 1 x 3.00 = 3.00   Total 3.00 USD\n"
            "  (no PO# on receipt)\n"
        ),
        # Upstream parser claims a PO# was detected, but it actually isn't there.
        # Both attempts come back null — info is genuinely absent.
        "source_signals": {"has_po": True},
        "responses": [
            {
                "invoice_number": "QM-771", "vendor_name": "Quick Mart",
                "invoice_date": "2024-08-15", "currency": "USD",
                "total_amount": 3.00,
                "line_items": [
                    {"description": "Snacks", "quantity": 1, "unit_price": 3.00, "line_total": 3.00},
                ],
                "purchase_order_number": None,
            },
            {
                "invoice_number": "QM-771", "vendor_name": "Quick Mart",
                "invoice_date": "2024-08-15", "currency": "USD",
                "total_amount": 3.00,
                "line_items": [
                    {"description": "Snacks", "quantity": 1, "unit_price": 3.00, "line_total": 3.00},
                ],
                "purchase_order_number": None,
            },
            {
                "invoice_number": "QM-771", "vendor_name": "Quick Mart",
                "invoice_date": "2024-08-15", "currency": "USD",
                "total_amount": 3.00,
                "line_items": [
                    {"description": "Snacks", "quantity": 1, "unit_price": 3.00, "line_total": 3.00},
                ],
                "purchase_order_number": None,
            },
        ],
    },
}


def make_canned_extractor(responses: list[dict]):
    """Return a fake extractor that yields responses[attempt-1]."""
    def _extractor(_prompt: str, attempt: int) -> dict:
        idx = min(attempt - 1, len(responses) - 1)
        return responses[idx]
    return _extractor


def run_scenario(name: str, spec: dict) -> None:
    print(f"\n● scenario: {name}")
    extractor = make_canned_extractor(spec["responses"])
    outcome = extract_with_retry(
        spec["document"], extractor,
        max_attempts=3,
        source_signals=spec.get("source_signals"),
        log=lambda s: print("   " + s),
    )
    status = "SUCCESS" if outcome.success else (
        "UNRESOLVABLE (info absent)" if outcome.unresolvable
        else "FAILED (retries exhausted)"
    )
    print(f"   => {status}  (attempts={outcome.attempts})")


def main() -> None:
    print("=" * 74)
    print(" Validation retry loop — OFFLINE driver (no API key)")
    print("=" * 74)
    for name, spec in SCENARIOS.items():
        run_scenario(name, spec)
    print("\n" + "-" * 74)
    print("  Two convergent scenarios: error -> structured feedback -> fix on retry.")
    print("  One unresolvable: info not in source, retries are wasted, loop stops.")
    print("-" * 74)


if __name__ == "__main__":
    main()
