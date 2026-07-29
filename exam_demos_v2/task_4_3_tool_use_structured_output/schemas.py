"""Schemas for invoice/receipt extraction — the structural contract.

Task 4.3: `tool_use` + JSON Schema beats free-form JSON because:

  - The model is forced into the schema by the SDK's tool_use machinery.
    Syntactic errors (missing braces, trailing commas, wrong types) cannot
    happen — but semantic correctness still needs validators (Task 4.4).

  - Nullable optional fields prevent HALLUCINATION on missing data. If
    purchase_order_number is `"string | null"` and absent from the document,
    the model returns `null` rather than inventing a plausible-looking PO#.

  - Enum + `"other" + detail` extensibility handles the long tail of values
    the schema designer didn't enumerate. Without the `other` escape hatch,
    the model picks the *nearest wrong enum value* and the downstream
    consumer never knows the input was off-list.

This module exposes:
  - INVOICE_TOOL_SCHEMA: the raw JSON schema dict, suitable to pass to
    `client.messages.create(..., tools=[INVOICE_TOOL_SCHEMA], ...)`.
  - Invoice / LineItem (pydantic): for round-trip validation. Pydantic
    enforces nullable, enum, and required vs. optional at the Python level.

No SDK imports here — pure data model.
"""

from __future__ import annotations

from decimal import Decimal
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# ----------------------------------------------------------------------------
# Pydantic models — round-trip validation for offline_schema_demo.py
# ----------------------------------------------------------------------------
# ── CONCEPT: enum + "other" + detail ──────────────────────────────────────
# A closed enum forces the model to pick the nearest WRONG value when the
# source says something off-list ("SWIFT wire via Bank ABC"). The `other`
# member plus the free-text payment_method_detail field keeps the category
# set extensible without losing the source phrasing.
# See CONCEPTS.md#structured-output-tool-use--json-schema
class PaymentMethod(str, Enum):
    credit_card = "credit_card"
    wire = "wire"
    check = "check"
    cash = "cash"
    ach = "ach"
    other = "other"  # extensibility hatch — see payment_method_detail


class LineItem(BaseModel):
    description: str
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal


class Invoice(BaseModel):
    # Required core fields — invoice cannot exist without these.
    invoice_number: str
    vendor_name: str
    invoice_date: str            # ISO 8601 (YYYY-MM-DD)
    total_amount: Decimal
    currency: str                # ISO 4217 (USD, EUR, ...)
    line_items: list[LineItem] = Field(default_factory=list)

    # ── CONCEPT: nullable optional fields prevent fabrication ─────────────
    # A required field MUST be filled — so when the document has no PO#, a
    # required-string schema pushes the model to invent a plausible-looking
    # one. Allowing null gives the model a legal way to say "not present".
    # See CONCEPTS.md#structured-output-tool-use--json-schema
    # Optional + nullable — present in some invoices, absent in others.
    # `None` means "absent from source", NOT "model guessed a value".
    purchase_order_number: Optional[str] = None
    due_date: Optional[str] = None
    tax_amount: Optional[Decimal] = None

    # Enum + detail-extensibility — payment_method is constrained to the
    # PaymentMethod enum; if the source says "Apple Pay" or "wire (SWIFT)"
    # the model picks "other" and puts the source phrasing in detail.
    payment_method: Optional[PaymentMethod] = None
    payment_method_detail: Optional[str] = None


# ----------------------------------------------------------------------------
# Raw JSON Schema — what gets passed to the Anthropic tool_use API.
# Mirrors the pydantic model but in JSON Schema form so the model itself sees
# the constraints. nullable optional fields are encoded as `["type", "null"]`.
# ----------------------------------------------------------------------------
# ── CONCEPT: structured output via tool_use + JSON Schema ─────────────────
# A tool is name + description + input_schema (JSON Schema). When the model
# "calls" extract_invoice, its arguments MUST conform to input_schema — that
# eliminates JSON *syntax* errors (unparseable output, wrong types, missing
# required fields). It does NOT eliminate *semantic* errors: the JSON parses
# even if line items don't sum to the total. Task 4.4 catches those.
# See CONCEPTS.md#structured-output-tool-use--json-schema
INVOICE_TOOL_SCHEMA: dict = {
    "name": "extract_invoice",
    # ── CONCEPT: tool description as an instruction channel ───────────────
    # The description is not documentation for humans — it is where we tell
    # the model HOW to use the schema: when to return null, when to pick
    # "other". See CONCEPTS.md#tool-description
    "description": (
        "Extract structured invoice data from the provided document. "
        "Set optional fields to null when the information is genuinely absent "
        "from the source — do NOT guess plausible values. For payment_method, "
        "use 'other' and fill payment_method_detail when the source value is "
        "not in the enum."
    ),
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": [
            "invoice_number", "vendor_name", "invoice_date",
            "total_amount", "currency", "line_items",
        ],
        "properties": {
            "invoice_number": {"type": "string"},
            "vendor_name":    {"type": "string"},
            "invoice_date":   {"type": "string", "description": "ISO 8601 YYYY-MM-DD"},
            "total_amount":   {"type": "number"},
            "currency":       {"type": "string", "description": "ISO 4217, e.g. USD, EUR"},
            "line_items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["description", "quantity", "unit_price", "line_total"],
                    "properties": {
                        "description": {"type": "string"},
                        "quantity":    {"type": "number"},
                        "unit_price":  {"type": "number"},
                        "line_total":  {"type": "number"},
                    },
                },
            },

            # Nullable optional fields. The "or null" is the key part — it is
            # what gives the model permission to say "absent" instead of guessing.
            "purchase_order_number": {"type": ["string", "null"]},
            "due_date":              {"type": ["string", "null"]},
            "tax_amount":            {"type": ["number", "null"]},

            # Enum + extensibility hatch.
            "payment_method": {
                "type": ["string", "null"],
                "enum": ["credit_card", "wire", "check", "cash", "ach", "other", None],
            },
            "payment_method_detail": {
                "type": ["string", "null"],
                "description": (
                    "Only set when payment_method == 'other'. The verbatim "
                    "phrasing from the source document."
                ),
            },
        },
    },
}
