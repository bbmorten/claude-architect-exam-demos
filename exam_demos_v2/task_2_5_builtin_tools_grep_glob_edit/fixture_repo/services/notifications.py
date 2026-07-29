"""Notification service — sends receipts after a successful purchase."""

from __future__ import annotations

from utils.logging import get_logger


log = get_logger(__name__)


def send_receipt(user_id: str, txn_id: str, amount_usd: float) -> None:
    log.info(
        "send_receipt",
        extra={"user": user_id, "txn": txn_id, "amount": amount_usd},
    )


def send_refund_notice(user_id: str, refund_id: str) -> None:
    log.info("send_refund_notice", extra={"user": user_id, "refund": refund_id})
