"""Structured handoff payload for human escalation — pure data model.

Exam reference: Task 1.4. When the prereq gate (or any policy) blocks an
action that needs human review, the agent should NOT just write "escalating"
into the chat. It should emit a STRUCTURED payload the routing layer can
consume programmatically — what the customer asked, what was attempted, what
blocked it, partial results so far, and the customer-friendly description the
human can paste straight into a reply.

This module is pure: no SDK, no API. Import it from `live_gate.py` and
`prereq_gate.py` to keep the schema identical across the offline and live
paths.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any


# ── CONCEPT: escalation & handoff ─────────────────────────────────────
# A handoff carries a TIGHT STRUCTURED PAYLOAD — the case id, what blocked
# it, the attempts so far, a paste-ready reply — NOT the raw chat
# transcript. The human lacks the conversation context and needs the
# decision-relevant facts, machine-routable by `blocking_reason` and
# `severity`. See CONCEPTS.md#escalation-and-handoff
@dataclass
class HandoffPayload:
    """The contract between the agent and the human-review queue.

    Phrasing rules:
      - `customer_message` is what the customer sent in (verbatim where possible).
      - `customer_facing_summary` is human-paste-able — written so a support
        rep can read it straight to or send straight to the customer.
      - `attempts` is the audit trail: every tool call the agent tried, in
        order, with its outcome.
      - `blocking_reason` is the machine-readable code that caused the
        escalation (e.g. "prereq_unverified_customer", "policy_violation").
    """

    case_id: str
    reason: str
    blocking_reason: str
    severity: str  # "low" | "normal" | "high"
    customer_message: str
    customer_facing_summary: str
    attempts: list[dict[str, Any]] = field(default_factory=list)
    partial_results: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": "human_handoff",
            "case_id": self.case_id,
            "reason": self.reason,
            "blocking_reason": self.blocking_reason,
            "severity": self.severity,
            "customer_message": self.customer_message,
            "customer_facing_summary": self.customer_facing_summary,
            "attempts": list(self.attempts),
            "partial_results": dict(self.partial_results),
            "metadata": dict(self.metadata),
        }

    def render(self) -> str:
        """Human-readable view for a CLI demo or a log line."""
        lines = [
            f"═══ HUMAN HANDOFF [{self.severity.upper()}] {self.case_id} ═══",
            f"reason            : {self.reason}",
            f"blocking_reason   : {self.blocking_reason}",
            f"customer_message  : {self.customer_message!r}",
            "",
            "customer_facing_summary (paste-ready):",
            f"  {self.customer_facing_summary}",
            "",
            f"attempts ({len(self.attempts)}):",
        ]
        for i, a in enumerate(self.attempts, 1):
            lines.append(f"  {i}. {a.get('tool')}({a.get('args')}) → {a.get('outcome')}")
        if self.partial_results:
            lines.append("partial_results:")
            for k, v in self.partial_results.items():
                lines.append(f"  - {k}: {v}")
        if self.metadata:
            lines.append("metadata:")
            for k, v in self.metadata.items():
                lines.append(f"  - {k}: {v}")
        lines.append("═" * 60)
        return "\n".join(lines)


def render_payload(payload: HandoffPayload) -> str:
    """Free function so callers can `render_payload(p)` without method-style."""
    return payload.render()


def payload_to_json(payload: HandoffPayload) -> str:
    return json.dumps(payload.to_dict(), indent=2)
