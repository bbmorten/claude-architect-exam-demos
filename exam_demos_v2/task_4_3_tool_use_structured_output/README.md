# Tool Use for Structured Output

*(Task 4.3)* A self-contained demo for the Structured Extraction scenario:
invoice / receipt extraction. The core idea — `tool_use` with a JSON Schema
beats asking the model to "return JSON" in free-form text. Syntactic errors
become impossible; nullable optional fields prevent hallucination on missing
data; the enum + `"other" + detail` pattern handles the long tail without
loss.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Tool](../CONCEPTS.md#tool)** — an action the model can take, defined by
  a `name`, a `description`, and an `input_schema` (JSON Schema). Here the
  "action" is the extraction itself: calling the tool *is* producing the
  structured output.
- **[Structured output (tool use + JSON schema)](../CONCEPTS.md#structured-output-tool-use--json-schema)**
  — the most reliable way to get schema-valid output. The model's tool
  arguments must conform to the schema, which **eliminates JSON *syntax*
  errors but not *semantic* errors** — the output parses, but line items may
  still not sum to the total (Task 4.4's job).
- **[`tool_use` block](../CONCEPTS.md#tool_use-and-tool_result-blocks)** —
  the content block the model emits when it calls a tool; its `input` field
  is the schema-conforming dict we harvest. In an agentic loop we would send
  a `tool_result` back; for one-shot extraction we just read the `input`.
- **[`tool_choice`](../CONCEPTS.md#tool_choice)** — controls whether and
  which tool the model may call: `"auto"` (model decides), `"any"` (must
  call some tool), `{"type": "tool", "name": …}` (must call this one). The
  forced form is the strongest structured-output guarantee.
- **[Nullable fields & enum + "other"](../CONCEPTS.md#structured-output-tool-use--json-schema)**
  — nullable/optional fields let the model say "not present" instead of
  fabricating a value to satisfy a required field; an enum with an `"other"`
  \+ detail field keeps categories extensible without losing off-list values.

## Exam connection

- **Task 4.3** — *Enforce structured output via tool use and JSON schemas.*
- The distinction the exam hammers: **a schema eliminates syntax errors but
  not semantic errors** — see the two-column table below, and Task 4.4 for
  the validators that catch the right-hand column.
- **Anti-pattern argued against:** "return JSON in your reply" (free-form
  JSON in prose — every guarantee becomes probabilistic), required fields
  for genuinely optional data (pressures fabrication), and closed enums with
  no `"other"` hatch (forces the nearest wrong value).

## Files

| File | What it shows |
|---|---|
| [schemas.py](schemas.py) | The invoice extraction schema: Pydantic models (`Invoice`, `LineItem`, `PaymentMethod`) AND the raw `INVOICE_TOOL_SCHEMA` JSON Schema. Required core fields, nullable optionals (`purchase_order_number`, `due_date`, `tax_amount`), enum + `"other"` extensibility (`payment_method` + `payment_method_detail`). **Pure data model — no SDK.** |
| [extract.py](extract.py) | Live extraction: the same prompt run three times with `tool_choice` = `"auto"`, `"any"`, and forced. Makes the three modes observable. Needs `ANTHROPIC_API_KEY`. |
| [offline_schema_demo.py](offline_schema_demo.py) | Offline: drives the Pydantic models against three fixture invoices (happy path, missing PO, off-enum payment method) plus a "what nullable buys you" anti-pattern reconstruction. **No API key needed.** |

## Run

```bash
# Offline — Pydantic round-trips on fixture invoices.
uv run python exam_demos_v2/task_4_3_tool_use_structured_output/offline_schema_demo.py

# Live — three tool_choice modes on a real Anthropic call.
uv run python exam_demos_v2/task_4_3_tool_use_structured_output/extract.py
```

## What `tool_choice` controls

| Mode | What the model is allowed to do | When to use |
|---|---|---|
| `"auto"` | May call the tool, or may reply in text. | Conversational agents where extraction is optional. |
| `"any"` | MUST call SOME tool (here there's only one, so it's effectively a force). | When extraction is mandatory and there are multiple tools. |
| `{"type": "tool", "name": "extract_invoice"}` | MUST call THIS specific tool. | Batch / pipeline extraction. Strongest guarantee. |

## What the schema guarantees — and what it does NOT

| Guaranteed by the schema | NOT guaranteed (needs validators) |
|---|---|
| Valid JSON syntax | Line items sum to total |
| Required fields present | Dates parse |
| Field types match | Currency code is real ISO 4217 |
| Enum values are in-list | invoice_date < due_date |
| `null` permitted only where nullable | Tax math is internally consistent |

Task 4.4 picks up the right column — semantic validators + retry-with-feedback.

## The two schema patterns this demo highlights

**Nullable optional fields.** `"purchase_order_number": {"type": ["string", "null"]}`
gives the model permission to say "absent from source". Without `null`,
the field is a required string and the model is pushed to invent a
plausible-looking value to satisfy the schema.

**Enum + `"other"` + detail.** `payment_method` is constrained to a small
enum (credit_card, wire, check, cash, ach, other). When the source says
something like "SWIFT wire via Bank ABC (ref XYZ)", the model picks `other`
and lands the raw phrasing in `payment_method_detail`. Without the
extensibility hatch, the model would force the value into the nearest wrong
enum and the downstream consumer would never know.

## Anti-patterns this demo contrasts against

- **"Return JSON in your reply."** Free-form JSON tied to no schema gives
  no guarantee about anything. Brace-matching, types, required fields —
  all probabilistic.
- **Required-string fields for genuinely optional data.** Pressures the
  model to invent values rather than report absence.
- **Closed enums for free-text-ish fields.** Forces the model to pick the
  wrong-but-nearest enum value. The `other` + detail hatch is what keeps
  the schema honest.
