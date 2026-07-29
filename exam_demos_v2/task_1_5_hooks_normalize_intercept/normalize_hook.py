"""PostToolUse normalization hook — pure transform, no API key.

Exam reference: Task 1.5. Backend tools return heterogeneous formats:
  - timestamp:   Unix epoch (int) OR ISO 8601 (str)
  - status:      numeric code (200) OR string ("ok", "OK", "delivered")
  - currency:    cents (8950) OR dollars ("89.50")
A PostToolUse hook can normalize EVERY tool result before it ever reaches the
model, so the model never has to guess which shape this particular tool used.
That's a DETERMINISTIC guarantee — the same input always produces the same
normalized output — which a prompt instruction ("please convert timestamps")
can never give.

This file is pure transform: feed it fixture inputs, it prints normalized
outputs. The live wiring is in `live_hooks.py`.

Run:
    uv run python exam_demos_v2/task_1_5_hooks_normalize_intercept/normalize_hook.py
"""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

ISO_FMT = "%Y-%m-%dT%H:%M:%SZ"


def _to_iso(value: Any) -> str | None:
    """Coerce a timestamp value into ISO-8601 (UTC). Returns None on miss."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            return (dt.datetime.utcfromtimestamp(int(value))
                    .strftime(ISO_FMT))
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str):
        # Numeric string → epoch.
        if value.isdigit():
            return _to_iso(int(value))
        # Try a few parse formats.
        for fmt in (ISO_FMT, "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S",
                    "%Y-%m-%d"):
            try:
                return dt.datetime.strptime(value.rstrip("Z"),
                                            fmt.rstrip("Z")).strftime(ISO_FMT)
            except ValueError:
                continue
    return None


_STATUS_MAP_NUMERIC = {
    200: "ok", 201: "created", 202: "accepted", 204: "no_content",
    400: "bad_request", 401: "unauthorized", 403: "forbidden",
    404: "not_found", 429: "rate_limited", 500: "server_error",
}
_STATUS_MAP_STRING = {
    "ok": "ok", "OK": "ok", "success": "ok", "Success": "ok",
    "delivered": "ok",
    "fail": "error", "Failed": "error", "failure": "error",
    "pending": "pending", "Pending": "pending",
}


def _normalize_status(value: Any) -> str | None:
    if isinstance(value, int):
        return _STATUS_MAP_NUMERIC.get(value, f"http_{value}")
    if isinstance(value, str):
        return _STATUS_MAP_STRING.get(value, value.lower())
    return None


def _normalize_currency(record: dict[str, Any]) -> None:
    """If a record carries `amount_cents`, also expose `amount_usd` (float)."""
    if "amount_cents" in record and "amount_usd" not in record:
        try:
            record["amount_usd"] = round(int(record["amount_cents"]) / 100.0, 2)
        except (TypeError, ValueError):
            pass


# Field-name aliases the normalizer recognizes
_TIMESTAMP_FIELDS = {"timestamp", "ts", "created_at", "updated_at",
                     "delivered_at", "ordered_at"}
_STATUS_FIELDS = {"status", "state", "result"}


# ── CONCEPT: PostToolUse normalization ────────────────────────────────
# A PostToolUse hook intercepts a tool RESULT after the tool runs but
# BEFORE the model sees it. This pure transform is the hook's body: same
# input → same normalized output, every time, for every tool — a
# deterministic guarantee no "please convert timestamps" prompt can match.
# See CONCEPTS.md#hook
def normalize_record(record: dict[str, Any]) -> dict[str, Any]:
    """Return a NEW record with normalized timestamp/status/currency fields.

    The original raw values are preserved under `_raw_*` so the model can see
    both (and downstream code can audit drift).
    """
    out: dict[str, Any] = dict(record)
    for f in list(record):
        if f in _TIMESTAMP_FIELDS:
            iso = _to_iso(record[f])
            if iso is not None and iso != record[f]:
                out[f"_raw_{f}"] = record[f]
                out[f] = iso
        elif f in _STATUS_FIELDS:
            norm = _normalize_status(record[f])
            if norm is not None and norm != record[f]:
                out[f"_raw_{f}"] = record[f]
                out[f] = norm
    _normalize_currency(out)
    return out


def normalize_tool_result_payload(text: str) -> str:
    """Apply normalization to a tool-result JSON payload (best-effort).

    This is the shape the live hook consumes: a tool_result's text content
    (see CONCEPTS.md#tool_use-and-tool_result-blocks) is JSON from the
    backend; we rewrite it in place and the model only ever sees the
    canonical form.

    If `text` is not JSON, returned unchanged. If it's a JSON object,
    its top-level fields are normalized; if it's a list of objects, each is
    normalized.
    """
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return text
    if isinstance(data, dict):
        return json.dumps(normalize_record(data))
    if isinstance(data, list):
        return json.dumps(
            [normalize_record(d) if isinstance(d, dict) else d for d in data]
        )
    return text


# ---------------------------------------------------------------------------
# Fixtures + driver
# ---------------------------------------------------------------------------
_FIXTURES = [
    # (label, raw record)
    ("legacy backend — epoch ts + HTTP code",
     {"order_id": "ORD-1001", "timestamp": 1717286400, "status": 200,
      "amount_cents": 8950}),
    ("modern backend — ISO ts + string status",
     {"order_id": "ORD-1002", "timestamp": "2024-06-02T00:00:00Z",
      "status": "delivered", "amount_usd": 250.00}),
    ("partner backend — numeric-string ts + 'Success'",
     {"order_id": "ORD-1003", "ordered_at": "1717286400", "result": "Success",
      "amount_cents": 1200}),
    ("error envelope — 404",
     {"order_id": "ORD-9999", "status": 404,
      "delivered_at": "2024-06-02"}),
]


def main() -> None:
    print("=" * 74)
    print(" PostToolUse normalization — OFFLINE (no API key needed)")
    print("=" * 74)
    for label, raw in _FIXTURES:
        print(f"\n● {label}")
        print(f"  raw         : {raw}")
        print(f"  normalized  : {normalize_record(raw)}")

    print("\n──── normalize_tool_result_payload on a JSON string ────")
    payload = json.dumps({"timestamp": 1717286400, "status": "OK",
                          "amount_cents": 8950})
    print(f"  in : {payload}")
    print(f"  out: {normalize_tool_result_payload(payload)}")


if __name__ == "__main__":
    main()
