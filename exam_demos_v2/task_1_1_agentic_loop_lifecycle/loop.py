"""The recommended agentic loop for a customer-support refund flow.

Exam reference: Task 1.1 — the agentic loop lifecycle. The exit condition is
the API's `response.stop_reason`, not a regex over the assistant's prose and
not the iteration counter. The iteration counter exists ONLY as a safety
valve; the model decides what to do next based on each tool result.

Why this matters: in the refund flow the model must FIRST call `lookup_order`
to learn whether the order is even refundable, then decide what to do. A
hard-coded `lookup → refund` pipeline would issue refunds on ineligible
orders. With a stop_reason-driven loop, the model can:
  - lookup, see "past return window", and report apology without a refund.
  - lookup, see eligible, then refund.
  - lookup an unknown id, recover by asking for clarification.

How the loop works (the fundamental this file teaches):
  1. Send the FULL message history to the API (the API is stateless).
  2. Read `response.stop_reason` — the API's own statement of WHY it stopped.
  3. "tool_use"  → execute the requested tools, send their results back as
     `tool_result` blocks in one user message, and loop.
  4. "end_turn"  → the model finished naturally; return its text. Every other
     stop_reason gets its own explicit handling — never a silent re-loop.

Concept map: turn → CONCEPTS.md#turn · agentic loop → #agentic-loop ·
stop_reason → #stop_reason · tool_use/tool_result → #tool_use-and-tool_result-blocks

Run live (needs ANTHROPIC_API_KEY):
    uv run python exam_demos_v2/task_1_1_agentic_loop_lifecycle/loop.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent.parent.parent / ".env")

# Anthropic SDK imported lazily so this file is importable without the package.

MODEL = "claude-sonnet-4-6"

# ── CONCEPT: iteration cap = safety valve ─────────────────────────────
# A cap guards against a catastrophic runaway loop; it is NEVER the primary
# exit. The loop below exits on `stop_reason` (the API telling us the model
# is done). Ending "after N iterations" is anti-pattern B in
# anti_patterns.py. See CONCEPTS.md#agentic-loop
MAX_ITERATIONS = 12  # safety valve; NOT the primary exit condition

SYSTEM_PROMPT = (
    "You are a customer-support agent for an e-commerce shop. You can use the "
    "lookup_order and process_refund tools. ALWAYS lookup the order before "
    "deciding whether to refund — refund eligibility, total, and delivery "
    "status depend on the lookup result. If a tool returns an error, read the "
    "structured fields (error_type, message) and choose a sensible recovery: "
    "apologize, suggest alternatives, or ask the customer for clarification. "
    "Never fabricate an order id or refund without a successful lookup."
)


def run_agent(user_message: str) -> str:
    import anthropic

    from tools import TOOL_SCHEMAS, execute_tool, reset_state

    reset_state()
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    # ── CONCEPT: message (user / assistant) ───────────────────────────────
    # The conversation is a list of role-tagged messages. The API is
    # STATELESS: we resend this full history on every request, and the model
    # remembers nothing we don't send. Our requests are `user` messages; the
    # model's responses are `assistant`. See CONCEPTS.md#message-user--assistant
    messages: list[dict[str, Any]] = [{"role": "user", "content": user_message}]

    # ── CONCEPT: turn / agentic loop ──────────────────────────────────────
    # Each pass is one round trip of the agentic loop: send the history, get
    # one assistant response, act on it. Turns continue until Claude produces
    # output with no tool calls — the natural end is the MODEL's decision
    # (signalled via stop_reason), not ours. See CONCEPTS.md#turn, #agentic-loop
    for iteration in range(1, MAX_ITERATIONS + 1):
        print(f"\n── iteration {iteration} ──")
        response = client.messages.create(
            model=MODEL,
            max_tokens=4096,
            system=SYSTEM_PROMPT,
            tools=TOOL_SCHEMAS,
            messages=messages,
        )
        print(f"stop_reason: {response.stop_reason}")

        # Always append the assistant turn — preserving tool_use blocks so the
        # tool_result IDs match on the next user turn.
        messages.append({"role": "assistant", "content": response.content})

        # ── CONCEPT: stop_reason ──────────────────────────────────────────
        # Every API response says WHY the model stopped generating. We branch
        # on it: "end_turn" = finished naturally, "tool_use" = run my tools
        # and continue, and max_tokens / refusal / pause_turn each get their
        # own explicit handling. We NEVER infer completion from the
        # assistant's prose. See CONCEPTS.md#stop_reason
        # Control flow is driven by stop_reason ONLY.
        if response.stop_reason == "end_turn":
            return _extract_text(response.content)
        if response.stop_reason == "max_tokens":
            return "[max_tokens — increase max_tokens or use streaming]"
        if response.stop_reason == "refusal":
            return f"[model refused: {getattr(response, 'stop_details', None)}]"
        if response.stop_reason == "pause_turn":
            continue  # server-side tool paused; just resend
        if response.stop_reason == "tool_use":
            # ── CONCEPT: tool_use / tool_result blocks ────────────────────
            # The assistant message carries one or more `tool_use` blocks
            # (id + name + input). We execute each and send back ALL results
            # as `tool_result` blocks — matched by tool_use_id — inside ONE
            # `user` message. See CONCEPTS.md#tool_use-and-tool_result-blocks
            results: list[dict[str, Any]] = []
            for block in response.content:
                if block.type != "tool_use":
                    continue
                print(f"  ↳ tool_use: {block.name}({json.dumps(block.input)})")
                result = execute_tool(block.name, block.input)
                print(f"    result: {json.dumps(result)[:140]}")
                results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": json.dumps(result),
                        # ── CONCEPT: is_error ─────────────────────────────
                        # Failures ride back on the SAME tool_result channel,
                        # flagged is_error=True. That is how the model learns
                        # THIS call failed and can recover; we never swallow
                        # errors. See CONCEPTS.md#tool_use-and-tool_result-blocks
                        "is_error": not result.get("ok", False),
                    }
                )
            messages.append({"role": "user", "content": results})
            continue

        return f"[unexpected stop_reason: {response.stop_reason}]"

    return f"[safety valve: {MAX_ITERATIONS} iterations without end_turn]"


def _extract_text(content: list[Any]) -> str:
    return "\n".join(b.text for b in content if b.type == "text")


if __name__ == "__main__":
    task = (
        "Hi, I bought something a week ago and it just isn't working out. "
        "Order ORD-1001 — can I get a refund for the full amount?"
    )
    print(f"USER:\n  {task}\n")
    answer = run_agent(task)
    print("\n══ FINAL ANSWER ══")
    print(answer)
