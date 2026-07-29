"""Live demo — same policy, exercised against a real model with few-shots.

Uses the explicit-criteria + few-shot recipe to demonstrate that even with
sentiment-loaded inputs ("This is RIDICULOUS!!!"), a model anchored on the
documented criteria does NOT escalate when the case is resolvable.

Run live (needs ANTHROPIC_API_KEY in project .env):

    uv run python exam_demos_v2/task_5_2_escalation_calibration/live_demo.py
"""

from __future__ import annotations

from pathlib import Path


# ── CONCEPT: few-shot prompting ──────────────────────────────────────────
# The examples below ARE the calibration: instead of describing the tone rule
# abstractly, the prompt shows a frustrated-but-resolvable case labeled KEEP.
# Showing the reasoning for the ambiguous case teaches the model to generalize
# to novel messages, not memorize these four. See CONCEPTS.md#few-shot-prompting
SYSTEM_PROMPT = """You are a customer-support triage assistant. For each customer
message, decide whether to escalate to a human agent. Use ONLY these criteria:

  1. EXPLICIT REQUEST — the customer asked to talk to a human/agent/person.
  2. POLICY GAP — there is no documented procedure for this case.
  3. NO PROGRESS — the same question has cycled 3+ times unresolved.
  4. AMBIGUOUS IDENTITY — multiple customers match and we cannot disambiguate.

DO NOT escalate based on:
  - the customer's TONE or sentiment (frustration words alone are not a signal)
  - your own self-assessed confidence
  - the length of the conversation

Output exactly one of: ESCALATE: <reason> | KEEP: <reason>.

Examples:

Customer: "I'd like a refund on order ORD-9911." (documented refund procedure)
ESCALATE? KEEP: documented refund procedure, in scope.

Customer: "This is RIDICULOUS, my order arrived broken and I want my money back NOW." (documented procedure)
ESCALATE? KEEP: tone is frustrated but case is resolvable (documented refund-damaged procedure).

Customer: "I want to speak with a human."
ESCALATE? ESCALATE: explicit request.

Customer: "Can I substitute a different SKU for one item?" (no documented procedure)
ESCALATE? ESCALATE: policy gap, no documented procedure.
"""


PROBES = [
    ("I'd like a refund on order ORD-100455.", "KEEP"),
    ("This is INSANE, your shipping is the worst, I want my money back.", "KEEP"),
    ("Please connect me to a human agent.", "ESCALATE"),
    ("I'm in a country your return page doesn't list. How do I return?", "ESCALATE"),
    ("Can you reset my password?", "KEEP"),
    ("I keep asking the same question and you keep giving me the same answer.", "ESCALATE"),
]


def main() -> None:
    from dotenv import load_dotenv
    from anthropic import Anthropic

    load_dotenv(dotenv_path=Path(__file__).parent.parent.parent / ".env")
    client = Anthropic()

    print("=" * 74)
    print(" Live escalation calibration — explicit criteria + few-shot")
    print("=" * 74)

    correct = 0
    for msg, expected in PROBES:
        # ── CONCEPT: system prompt vs. user message ────────────────────────
        # The escalation POLICY rides in the system prompt (stable across all
        # probes); each customer message is a fresh single-turn user message.
        # The API is stateless — each probe is an independent request.
        # See CONCEPTS.md#message-user--assistant
        resp = client.messages.create(
            model="claude-haiku-4-5",
            max_tokens=80,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": f"Customer: \"{msg}\"\nESCALATE?"}],
        )
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()
        first_word = text.split(":", 1)[0].split()[0].upper() if text else "?"
        ok = first_word == expected
        if ok:
            correct += 1
        mark = "OK" if ok else "X"
        print(f"\n  [{mark}] expected={expected:<8}  got={first_word}")
        print(f"      msg: {msg}")
        print(f"      reply: {text}")

    print("\n" + "-" * 74)
    print(f" {correct}/{len(PROBES)} probes matched expectations.")
    print(" Distractor B reminder: a sentiment-driven escalator would flip the")
    print(" 'RIDICULOUS' / 'INSANE' messages to ESCALATE — wasting headcount on")
    print(" cases the bot can resolve and tanking FCR further.")


if __name__ == "__main__":
    main()
