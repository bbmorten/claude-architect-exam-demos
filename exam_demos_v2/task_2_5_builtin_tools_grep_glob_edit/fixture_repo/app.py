"""Tiny synthetic webapp entry point — used by the exploration walkthrough.

The point of this fixture is to give Grep and Glob something realistic to
chew on: an entry point that imports a small graph of modules so the
exploration story is meaningful.
"""

from __future__ import annotations

from services.auth import authenticate_user
from services.billing import charge_card
from services.notifications import send_receipt
from utils.logging import get_logger


log = get_logger(__name__)


def handle_purchase(user_id: str, card_token: str, amount_usd: float) -> dict:
    """Top-level purchase handler. Calls into auth, billing, and notifications."""
    user = authenticate_user(user_id)
    if not user["verified"]:
        log.warning("purchase rejected: user not verified", extra={"user": user_id})
        return {"ok": False, "reason": "not_verified"}

    txn = charge_card(card_token, amount_usd)
    if not txn["ok"]:
        return {"ok": False, "reason": "charge_failed", "detail": txn["error"]}

    send_receipt(user_id, txn["id"], amount_usd)
    return {"ok": True, "txn_id": txn["id"]}
