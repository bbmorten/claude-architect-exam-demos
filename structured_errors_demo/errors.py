"""Structured error responses for MCP tools — the core data model.

Task 2.2: an MCP tool failure should NOT come back as an opaque
"Operation failed" string. It should carry enough *structure* for the agent
to make a recovery decision without guessing:

    errorCategory   transient | validation | business | permission
    isRetryable     bool   — may a blind retry plausibly succeed?
    description     human/customer-friendly explanation
    code            stable machine code (e.g. "credit_limit_exceeded")
    retryAfterMs    transient only — how long to back off
    remediation     what the agent (or the customer) can do about it
    attempted       the input that produced the failure
    partialResults  anything that DID succeed before the failure

The four categories map to four recovery strategies:

  transient   → service hiccup (timeout, 503). RETRY with backoff.
                isRetryable = True.
  validation  → bad input (malformed SKU, negative quantity). Fix the input,
                then call again. A blind retry is wasted. isRetryable = False.
  business    → a policy says no (credit limit, embargoed region). Retrying
                changes nothing. Relay the customer-friendly reason.
                isRetryable = False.
  permission  → caller isn't authorized. Retrying changes nothing; you need
                different credentials/authorization. isRetryable = False.

Crucial non-error case: a *successful* query that simply found nothing.
`empty_result()` is a SUCCESS (no isError flag). An empty result must never be
confused with an access failure — they demand opposite reactions (report "no
matches" vs. retry/escalate). See `Success` below.

This module imports nothing from the SDK — it is pure and unit-testable.
The MCP `@tool` wrappers in `mock_mcp.py` just call `.to_mcp()` on whatever
these builders return.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from typing import Any, Literal

ErrorCategory = Literal["transient", "validation", "business", "permission"]


# ----------------------------------------------------------------------------
# Success (including the valid-empty-result case)
# ----------------------------------------------------------------------------
@dataclass(frozen=True)
class Success:
    """A successful tool outcome. NEVER carries the MCP isError flag.

    `empty_result()` produces one of these with matchCount == 0. The whole
    point of modelling empty results as Success is to make the
    "valid empty result vs. access failure" distinction structural rather
    than something the agent has to infer from prose.
    """

    data: dict[str, Any]

    @property
    def is_empty(self) -> bool:
        return self.data.get("matchCount") == 0

    def to_mcp(self) -> dict[str, Any]:
        # No isError key → the SDK reports this to the model as a normal result.
        return {"content": [{"type": "text", "text": json.dumps(self.data, default=str)}]}


def success_result(data: dict[str, Any]) -> Success:
    return Success({"ok": True, **data})


def empty_result(*, query: dict[str, Any], note: str) -> Success:
    """A *successful* query that matched nothing. This is NOT an error.

    The agent should report "no matches" and move on — it must not retry or
    escalate, because nothing failed.
    """
    return Success(
        {"ok": True, "matchCount": 0, "matches": [], "query": query, "note": note}
    )


# ----------------------------------------------------------------------------
# Structured error
# ----------------------------------------------------------------------------
@dataclass(frozen=True)
class ToolError:
    category: ErrorCategory
    code: str
    description: str
    is_retryable: bool
    retry_after_ms: int | None = None
    attempted: dict[str, Any] | None = None
    partial_results: Any | None = None
    remediation: str | None = None

    def payload(self) -> dict[str, Any]:
        """The machine-readable metadata block the agent parses."""
        p: dict[str, Any] = {
            "ok": False,
            "errorCategory": self.category,
            "isRetryable": self.is_retryable,
            # `retriable` is the spelling some MCP servers use; emit both so a
            # consumer keying off either name behaves identically.
            "retriable": self.is_retryable,
            "code": self.code,
            "description": self.description,
        }
        if self.retry_after_ms is not None:
            p["retryAfterMs"] = self.retry_after_ms
        if self.remediation:
            p["remediation"] = self.remediation
        if self.attempted is not None:
            p["attempted"] = self.attempted
        if self.partial_results is not None:
            p["partialResults"] = self.partial_results
        return p

    def to_mcp(self) -> dict[str, Any]:
        """MCP tool-result shape. `isError: True` is the protocol-level signal;
        the JSON metadata in the text is what lets the agent choose a strategy
        instead of guessing from a sentence."""
        p = self.payload()
        text = (
            f"[{self.category} error: {self.code}] {self.description}\n"
            + json.dumps(p, indent=2, default=str)
        )
        return {"isError": True, "content": [{"type": "text", "text": text}]}

    def with_attempt_log(self, attempts: list[dict[str, Any]]) -> "ToolError":
        """Return a copy annotated with what was attempted before giving up —
        used when a transient failure exhausts local retries and must be
        propagated up with that context."""
        merged = dict(self.partial_results) if isinstance(self.partial_results, dict) else {}
        merged["attempts"] = attempts
        return replace(self, partial_results=merged)


Outcome = Success | ToolError


# ----------------------------------------------------------------------------
# Category constructors — each bakes in the right isRetryable default so call
# sites can't get it wrong.
# ----------------------------------------------------------------------------
def transient(
    code: str,
    description: str,
    *,
    retry_after_ms: int = 500,
    attempted: dict[str, Any] | None = None,
    partial_results: Any | None = None,
) -> ToolError:
    """Service-side hiccup (timeout, 503, rate limit). Safe to retry."""
    return ToolError(
        "transient", code, description, True, retry_after_ms, attempted, partial_results
    )


def validation(
    code: str,
    description: str,
    *,
    attempted: dict[str, Any] | None = None,
    remediation: str | None = None,
) -> ToolError:
    """Bad input. Retrying the SAME input is wasted — fix it first."""
    return ToolError(
        "validation", code, description, False, None, attempted, None, remediation
    )


def business(
    code: str,
    description: str,
    *,
    attempted: dict[str, Any] | None = None,
    remediation: str | None = None,
) -> ToolError:
    """A policy/rule said no (credit limit, embargo). Non-retryable.
    `description` should be phrased so the agent can relay it to a customer."""
    return ToolError(
        "business", code, description, False, None, attempted, None, remediation
    )


def permission(
    code: str,
    description: str,
    *,
    attempted: dict[str, Any] | None = None,
    remediation: str | None = None,
) -> ToolError:
    """Caller not authorized. Retrying with the same identity won't help."""
    return ToolError(
        "permission", code, description, False, None, attempted, None, remediation
    )


# ----------------------------------------------------------------------------
# The anti-pattern, for contrast (see README + recovery.py).
# ----------------------------------------------------------------------------
def opaque_failure(message: str = "Operation failed") -> dict[str, Any]:
    """The WRONG way: a uniform, structureless error.

    The agent can see `isError: True` but nothing else — no category, no
    isRetryable, no remediation. So it can only guess: retry blindly (wasting
    calls on validation/business errors) or give up entirely (abandoning a
    transient blip it should have retried). Included only so the demos can show
    the contrast.
    """
    return {"isError": True, "content": [{"type": "text", "text": message}]}
