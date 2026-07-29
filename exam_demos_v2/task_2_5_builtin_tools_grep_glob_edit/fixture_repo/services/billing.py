"""Billing service — wraps a fake payment processor."""

from __future__ import annotations

from utils.logging import get_logger


log = get_logger(__name__)


def charge_card(card_token: str, amount_usd: float) -> dict:
    """Charge a card. Returns {"ok": True, "id": "txn_..."} on success."""
    if amount_usd <= 0:
        return {"ok": False, "error": "invalid_amount"}
    log.info("charge_card", extra={"amount": amount_usd})
    txn_id = f"txn_{abs(hash(card_token)) % 10**8:08d}"
    return {"ok": True, "id": txn_id}


def refund_charge(txn_id: str) -> dict:
    """Refund a previously-charged transaction."""
    log.info("refund_charge", extra={"txn": txn_id})
    return {"ok": True, "refund_id": f"rfd_{txn_id[-6:]}"}
