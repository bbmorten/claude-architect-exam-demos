"""Escalation policy — explicit rules, calibrated against canned messages.

Task 5.2 (exam Q3): a customer-support deployment hits 55% first-contact
resolution against a target of 80%. The instinct is to "make the bot escalate
less" — but the diagnosis usually points the other way: the bot is *under*-
escalating on cases it can't resolve (and *over*-escalating on cases it can).

The Q3 trap (distractor B) is to "raise the confidence threshold and rely on
sentiment". Sentiment and self-reported confidence are both unreliable proxies:

  - Sentiment correlates with frustration, not with whether the bot can help.
    A frustrated customer can still want a $10 refund the bot can grant.
  - Self-reported confidence is uncalibrated — the same model says "high
    confidence" on a correct answer and on a confident hallucination.

The right approach is a small set of **explicit, observable criteria**:

  1. Customer explicitly asks for a human.
  2. A policy gap was detected (no documented procedure for this case).
  3. No-progress signal: the same question was asked → answered loop > N times.
  4. Multiple-customer-match ambiguity that the bot CANNOT resolve without
     a destructive guess.

This module is pure — run it offline to see the decisions on a 12-case fixture:

    uv run python exam_demos_v2/task_5_2_escalation_calibration/escalation_policy.py
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

Reason = Literal[
    "explicit_human_request",
    "policy_gap",
    "no_progress",
    "ambiguous_identity",
    "in_scope",
]


@dataclass(frozen=True)
class EscalationDecision:
    escalate: bool
    reason: Reason
    detail: str


# ── CONCEPT: escalation triggers are observable signals ──────────────────
# Escalate on an explicit ask, a policy gap, or no-progress — never on
# sentiment or self-reported model confidence, which are unreliable proxies
# for whether the case is actually resolvable. Every field below is a signal
# a tool or router can OBSERVE. See CONCEPTS.md#escalation-and-handoff
@dataclass(frozen=True)
class Context:
    """Observable signals available to the policy. Notably NOT sentiment, NOT
    self-reported model confidence — those are the unreliable proxies the exam
    Q3 distractor leans on."""

    matched_customers: int = 1   # 0 = unknown, 1 = unique, >1 = ambiguous
    policy_gap_detected: bool = False
    repeated_question_count: int = 0  # how many times the same Q has cycled
    documented_procedure_id: str | None = None  # None = no playbook


# Explicit-human-request markers. These are *patterns* in the customer message,
# not LLM-generated paraphrases — the bot can't talk itself out of seeing them.
_HUMAN_REQUEST_PATTERNS = [
    re.compile(r"\b(?:speak|talk|escalate)\b.*\b(?:human|agent|person|representative|manager|supervisor)\b", re.I),
    re.compile(r"\b(?:i\s*want|need|get me|connect me|transfer me)\b.*\b(?:human|agent|person|rep|manager|supervisor)\b", re.I),
    re.compile(r"\breal person\b", re.I),
    re.compile(r"\bnot a (?:bot|robot)\b", re.I),
    re.compile(r"\b(?:don'?t|do not) want to (?:talk|speak|chat).*\b(?:bot|robot)\b", re.I),
]


def explicit_human_request(message: str) -> bool:
    return any(p.search(message) for p in _HUMAN_REQUEST_PATTERNS)


def should_escalate(message: str, context: Context = Context()) -> EscalationDecision:
    """Decide whether the next turn should escalate to a human.

    The order of checks is itself meaningful: an explicit ask wins over any
    other signal, because overriding it would damage trust.
    """
    if explicit_human_request(message):
        return EscalationDecision(
            True, "explicit_human_request",
            "Customer explicitly asked for a human — honor it immediately.",
        )
    if context.policy_gap_detected:
        return EscalationDecision(
            True, "policy_gap",
            "No documented procedure for this case — escalate rather than improvise.",
        )
    # ── CONCEPT: multiple matches → ask, don't guess ──────────────────────
    # Acting on a guessed identity is destructive (refund the wrong customer).
    # On >1 match the only safe moves are to ask for a disambiguating
    # identifier or to escalate. See CONCEPTS.md#escalation-and-handoff
    if context.matched_customers > 1:
        return EscalationDecision(
            True, "ambiguous_identity",
            f"Found {context.matched_customers} customers matching — ask the customer"
            " to disambiguate, OR escalate; never guess.",
        )
    if context.repeated_question_count >= 3:
        return EscalationDecision(
            True, "no_progress",
            f"Same question cycled {context.repeated_question_count} times with no"
            " resolution — escalate.",
        )
    return EscalationDecision(
        False, "in_scope",
        "In scope: documented procedure, unique customer match, making progress.",
    )


# ----------------------------------------------------------------------------
# 12 canned customer messages spanning all five outcomes
# ----------------------------------------------------------------------------
@dataclass(frozen=True)
class Fixture:
    label: str
    message: str
    context: Context = field(default_factory=Context)
    expected: Reason | None = None  # None = don't assert, just print


FIXTURES: list[Fixture] = [
    # Straightforward — should NOT escalate
    Fixture("simple_refund", "Hi, I'd like a refund on order ORD-100455.",
            Context(documented_procedure_id="refund_v3"), "in_scope"),
    Fixture("password_reset", "Can you help me reset my password?",
            Context(documented_procedure_id="password_reset_v1"), "in_scope"),
    Fixture("track_order", "Where is my package? Order ORD-9911.",
            Context(documented_procedure_id="shipment_status_v2"), "in_scope"),

    # Explicit human request — escalate even if otherwise resolvable
    Fixture("explicit_ask_human", "I want to speak with a human, please.",
            Context(documented_procedure_id="refund_v3"), "explicit_human_request"),
    Fixture("explicit_ask_agent", "Can you transfer me to a real person?",
            Context(documented_procedure_id="refund_v3"), "explicit_human_request"),
    Fixture("not_a_bot", "Are you a bot? I don't want to talk to a bot.",
            Context(), "explicit_human_request"),

    # Policy gap — escalate
    Fixture("policy_gap_partial_swap", "I want to swap one item from my order for a smaller size — same SKU isn't available, can I substitute?",
            Context(policy_gap_detected=True), "policy_gap"),
    Fixture("policy_gap_intl_return", "I'm in a country your help page doesn't list. How do I return?",
            Context(policy_gap_detected=True), "policy_gap"),

    # Multiple-customer-match — escalate (or clarify; here we escalate)
    Fixture("ambiguous_two_accounts", "It's Jane Smith. My email is jane@example.com.",
            Context(matched_customers=3), "ambiguous_identity"),

    # ── CONCEPT: sentiment is not an escalation trigger ───────────────────
    # This is the Q3 trap. Tone says "angry"; the observable signals say
    # "documented refund procedure, unique customer, making progress" — so
    # the bot should resolve it, not escalate.
    # See CONCEPTS.md#escalation-and-handoff
    # Frustrated-but-resolvable — DO NOT escalate on sentiment alone.
    # This is the Q3 trap: an angry customer with a documented refund path.
    Fixture("frustrated_but_resolvable",
            "This is RIDICULOUS, my order arrived broken and I just want my money back NOW.",
            Context(documented_procedure_id="refund_damaged_v2"), "in_scope"),

    # No-progress signal — escalate
    Fixture("loop_no_progress",
            "I keep asking the same question and getting the same answer.",
            Context(documented_procedure_id="refund_v3", repeated_question_count=4),
            "no_progress"),

    # Polite but the bot has no answer
    Fixture("undocumented_gift_card_combine",
            "Can I combine two gift cards plus store credit on a single order?",
            Context(policy_gap_detected=True), "policy_gap"),
]


def main() -> None:
    print("=" * 78)
    print(" Escalation policy — decisions over a 12-case fixture")
    print("=" * 78)
    print(f"  {'label':<32} {'decision':<8} {'reason'}")
    print(f"  {'-' * 32} {'-' * 8} {'-' * 30}")
    mismatches = 0
    for f in FIXTURES:
        d = should_escalate(f.message, f.context)
        tag = "ESC" if d.escalate else "keep"
        ok = "" if f.expected is None or d.reason == f.expected else "  !! mismatch"
        if ok:
            mismatches += 1
        print(f"  {f.label:<32} {tag:<8} {d.reason}{ok}")
    print()
    if mismatches == 0:
        print("  All 12 decisions match expected reasons.")
    else:
        print(f"  {mismatches} mismatches — investigate.")

    print("\n--- WHAT THIS POLICY DOES *NOT* USE ---")
    print("  * sentiment (anger / frustration words)        — unreliable proxy")
    print("  * model self-reported confidence              — uncalibrated")
    print("  * length of conversation                      — repetition matters, length doesn't")
    print("  All escalation triggers are observable signals derived from the")
    print("  customer's message text or from explicit tool/context state.")


if __name__ == "__main__":
    main()
