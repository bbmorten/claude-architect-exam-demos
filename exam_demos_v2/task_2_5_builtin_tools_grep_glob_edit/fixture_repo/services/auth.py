"""User authentication service — the fixture's identity layer."""

from __future__ import annotations

from utils.logging import get_logger


log = get_logger(__name__)


_USERS = {
    "u-001": {"verified": True, "email": "alice@example.com"},
    "u-002": {"verified": False, "email": "bob@example.com"},
}


def authenticate_user(user_id: str) -> dict:
    """Look up a user record. Returns {"verified": bool, "email": str}."""
    log.info("authenticate_user", extra={"user": user_id})
    return _USERS.get(user_id, {"verified": False, "email": ""})
