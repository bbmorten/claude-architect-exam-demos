"""Offline demonstration of what the extraction schema enforces.

Task 4.3: Drives the Pydantic models against fixture invoices to show what
the schema lets through, and what it prevents. NO API key needed.

Three fixtures are exercised:

  1. happy_path     — every field populated cleanly.
  2. missing_po     — purchase_order_number absent. The nullable schema
                      ACCEPTS None — no hallucinated PO. Compare with the
                      anti-pattern at the bottom of this file.
  3. payment_other  — payment is "SWIFT wire (Bank ABC)" which is NOT in the
                      enum. The `other` + detail extensibility pattern works:
                      the value lands in payment_method_detail.

What the schema does NOT guarantee (Task 4.4 will pick this up):
  - line_items sum to total
  - dates parse correctly
  - currency strings are valid ISO 4217

Run:
    uv run python exam_demos_v2/task_4_3_tool_use_structured_output/offline_schema_demo.py
"""

from __future__ import annotations

from decimal import Decimal

from pydantic import ValidationError

from schemas import Invoice, LineItem, PaymentMethod


FIXTURES = {
    "1) happy_path": {
        "invoice_number": "INV-2024-0815",
        "vendor_name": "Acme Widgets Inc.",
        "invoice_date": "2024-08-15",
        "due_date": "2024-09-14",
        "total_amount": Decimal("1220.40"),
        "tax_amount": Decimal("90.40"),
        "currency": "USD",
        "purchase_order_number": "PO-77231",
        "payment_method": PaymentMethod.wire,
        "payment_method_detail": None,
        "line_items": [
            LineItem(description="Widget Type A (gold)",
                     quantity=Decimal("5"), unit_price=Decimal("120.00"),
                     line_total=Decimal("600.00")),
            LineItem(description="Widget Type B (silver)",
                     quantity=Decimal("10"), unit_price=Decimal("45.00"),
                     line_total=Decimal("450.00")),
            LineItem(description="Custom engraving fee",
                     quantity=Decimal("1"), unit_price=Decimal("80.00"),
                     line_total=Decimal("80.00")),
        ],
    },
    "2) missing_po (purchase_order_number absent)": {
        "invoice_number": "RCPT-9921",
        "vendor_name": "Coffee Stop",
        "invoice_date": "2024-08-15",
        "total_amount": Decimal("4.75"),
        "currency": "USD",
        # purchase_order_number / due_date / tax_amount intentionally absent.
        # The schema permits None — no hallucination. This is the GOOD path.
        "line_items": [
            LineItem(description="Latte", quantity=Decimal("1"),
                     unit_price=Decimal("4.75"), line_total=Decimal("4.75")),
        ],
    },
    "3) payment_other (off-enum payment string)": {
        "invoice_number": "INV-3300",
        "vendor_name": "International Supplies Ltd",
        "invoice_date": "2024-08-01",
        "total_amount": Decimal("5000.00"),
        "currency": "EUR",
        "payment_method": PaymentMethod.other,
        "payment_method_detail": "SWIFT wire via Bank ABC (ref XYZ-77)",
        "line_items": [
            LineItem(description="Bulk components",
                     quantity=Decimal("1"), unit_price=Decimal("5000.00"),
                     line_total=Decimal("5000.00")),
        ],
    },
}


# ── CONCEPT: schema eliminates SYNTAX errors, not SEMANTIC errors ──────────
# Pydantic plays the role here that the tool_use machinery plays live: it
# enforces types, required fields, enums, and nullability — the syntactic
# contract. Notice what is NOT checked anywhere in this file: nothing
# verifies that line_items sum to total_amount. That is a SEMANTIC check,
# and it belongs to validators + retry (Task 4.4).
# See CONCEPTS.md#structured-output-tool-use--json-schema
def _round_trip(name: str, payload: dict) -> None:
    print(f"\n● {name}")
    inv = Invoice(**payload)
    serialized = inv.model_dump(mode="json")
    # Round-trip back through the model to prove the JSON shape is also valid.
    inv2 = Invoice(**serialized)
    print(f"  invoice_number       = {inv2.invoice_number}")
    print(f"  vendor_name          = {inv2.vendor_name}")
    print(f"  total_amount         = {inv2.total_amount} {inv2.currency}")
    print(f"  purchase_order_number= {inv2.purchase_order_number!r}  "
          f"({'absent (nullable accepted)' if inv2.purchase_order_number is None else 'present'})")
    print(f"  payment_method       = {inv2.payment_method}")
    print(f"  payment_method_detail= {inv2.payment_method_detail!r}")
    print(f"  line_items           = {len(inv2.line_items)}")


# ── CONCEPT: nullable fields prevent fabrication ────────────────────────────
# A required (non-nullable) field cannot express "absent". The validation
# pressure travels UPSTREAM to the model, which satisfies the schema the only
# way it can: by inventing a value. Making the field nullable gives the model
# a legal way to report absence instead.
# See CONCEPTS.md#structured-output-tool-use--json-schema
def _demonstrate_hallucination_block() -> None:
    """What happens if the schema does NOT make purchase_order_number
    nullable: the field becomes "required string" and the model is pushed
    toward inventing a plausible-looking value. We can't simulate the model
    side here, but we CAN show what the validator rejects in the bad shape."""
    print("\n" + "-" * 74)
    print(" Why nullable matters — the anti-pattern reconstructed")
    print("-" * 74)

    # If purchase_order_number were required-string-not-null, then OMITTING it
    # would raise a validation error, pressuring the model upstream to invent
    # a value. Show that with a non-nullable equivalent.

    from pydantic import BaseModel

    class StrictInvoice(BaseModel):
        purchase_order_number: str  # NOT nullable. The bad pattern.

    try:
        StrictInvoice(purchase_order_number=None)  # type: ignore[arg-type]
    except ValidationError as e:
        print("  Strict (non-nullable) schema rejects null:")
        print(f"    {e.errors()[0]['type']}: {e.errors()[0]['msg']}")
        print("  -> Model pressured to invent a fake PO# rather than say 'absent'.")
    print("\n  Nullable schema accepts None cleanly:")
    print("    Invoice(... purchase_order_number=None) -> OK, absence recorded.")


def main() -> None:
    print("=" * 74)
    print(" Invoice extraction schema — OFFLINE round-trip demo (no API key)")
    print("=" * 74)
    for name, payload in FIXTURES.items():
        _round_trip(name, payload)
    _demonstrate_hallucination_block()
    print("\n" + "-" * 74)
    print("  Takeaway: schema = syntactic correctness + nullable + enum 'other'.")
    print("  Semantic checks (sum-to-total, date parsing) belong to Task 4.4.")
    print("-" * 74)


if __name__ == "__main__":
    main()
