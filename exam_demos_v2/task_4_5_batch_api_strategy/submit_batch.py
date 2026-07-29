"""Submit a Message Batch — live demo.

Task 4.5: shows how to submit N extraction requests as one batch using the
Anthropic Message Batches API, with `custom_id` correlation so the result
file can be joined back to source documents. Needs `ANTHROPIC_API_KEY`.

The submission shape:

    client.messages.batches.create(requests=[
        {
            "custom_id": "doc-001",
            "params": {
                "model": "claude-sonnet-4-5",
                "max_tokens": 1024,
                "messages": [{"role": "user", "content": "..."}],
            },
        },
        ...
    ])

Notes:
  - Each `params` is a normal Messages API call — same model, same
    tools/system fields. Tool use is allowed WITHIN a single request, but
    multi-turn tool calling (where you'd send tool_result back) is NOT —
    that requires the real-time API.
  - `custom_id` must be unique per batch. Use a stable identifier you can
    rejoin against your source corpus.
  - The submission returns a batch id; results are fetched later (see
    handle_failures.py for the result-side flow).

This file is intentionally short — the real complexity in batch workflows
lives in result handling, which has an offline driver in handle_failures.py.
"""

from __future__ import annotations

import os
from pathlib import Path

SAMPLE_DOCUMENTS = [
    ("doc-001", "Acme Widgets   INV-2024-0815   2024-08-15   Total 1220.40 USD"),
    ("doc-002", "Coffee Stop   RCPT-0001   2024-08-15   Total 4.75 USD"),
    ("doc-003", "Quick Mart    QM-771      2024-08-15   Total 3.00 USD"),
    ("doc-004", "Big Distributor   INV-9988   2024-08-14   Total 50000.00 EUR"),
]


# ── CONCEPT: one batch request = one single-turn Messages call ─────────────
# `params` is a normal Messages API request, but batch is fire-and-forget:
# there is no way to return a tool_result and continue the conversation, so
# multi-turn tool calling is impossible inside a batch. Anything that needs
# the tool_use → tool_result round trip belongs on the real-time API.
# See CONCEPTS.md#message-batches-api
def build_request(custom_id: str, doc: str) -> dict:
    return {
        # ── CONCEPT: custom_id assigned at submission ──────────────────────
        # Results come back unordered; this stable, unique-per-batch id is
        # the join key back to the source document and the handle a
        # resubmission plan uses. See CONCEPTS.md#message-batches-api
        "custom_id": custom_id,
        "params": {
            "model": "claude-sonnet-4-5",
            "max_tokens": 512,
            "messages": [{
                "role": "user",
                "content": (
                    "Extract structured invoice fields as JSON: "
                    "invoice_number, vendor_name, invoice_date, total_amount, "
                    f"currency.\n\nDocument:\n{doc}"
                ),
            }],
        },
    }


def main() -> None:
    if not os.getenv("ANTHROPIC_API_KEY"):
        from dotenv import load_dotenv  # noqa: PLC0415
        load_dotenv(dotenv_path=Path(__file__).parent.parent.parent / ".env")
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY not set — see handle_failures.py / sla_calculator.py for offline paths.")
        return

    import anthropic  # noqa: PLC0415

    client = anthropic.Anthropic()
    requests = [build_request(cid, doc) for cid, doc in SAMPLE_DOCUMENTS]

    batch = client.messages.batches.create(requests=requests)
    print(f"submitted batch: id={batch.id}")
    print(f"  status         = {batch.processing_status}")
    print(f"  request_counts = {batch.request_counts}")
    print(f"  created_at     = {batch.created_at}")
    print()
    print("Poll the batch with client.messages.batches.retrieve(batch.id) until")
    print("processing_status == 'ended', then fetch results with .results(batch.id).")
    print("Pipe the result file (.jsonl) through handle_failures.py to triage.")


if __name__ == "__main__":
    main()
