"""Simulating the Edit-fails-on-non-unique-anchor case → Read+Write fallback.

The `Edit` built-in requires its `old_string` anchor to appear EXACTLY
ONCE in the target file. When the anchor is ambiguous, Edit errors out
("old_string is not unique in the file") and you have to recover.

This file simulates that flow end-to-end with a tiny in-memory filesystem
so the demo runs OFFLINE with no API key:

  1. Naive attempt — call `mock_edit("log.info", "log.debug")` on the
     fixture; FAILS because `log.info` is in three places.
  2. Recovery — `mock_read()` the file, locate the SPECIFIC instance, and
     `mock_write()` the new contents back. This is the same algorithm
     Claude Code performs internally when its Edit tool surfaces the
     ambiguity error.
  3. A SUCCESSFUL Edit — pick a uniquer anchor (line including the
     surrounding context) and it works without falling back.

Run:
    uv run python exam_demos_v2/task_2_5_builtin_tools_grep_glob_edit/edit_fallback.py
"""

from __future__ import annotations

from dataclasses import dataclass


# A tiny representative file shape — three log.info() calls, deliberately.
ORIGINAL = '''\
from utils.logging import get_logger

log = get_logger(__name__)


def charge_card(card_token: str, amount_usd: float) -> dict:
    if amount_usd <= 0:
        return {"ok": False, "error": "invalid_amount"}
    log.info("charge_card", extra={"amount": amount_usd})
    txn_id = f"txn_{abs(hash(card_token)) % 10**8:08d}"
    return {"ok": True, "id": txn_id}


def refund_charge(txn_id: str) -> dict:
    log.info("refund_charge", extra={"txn": txn_id})
    return {"ok": True, "refund_id": f"rfd_{txn_id[-6:]}"}


def void_charge(txn_id: str) -> dict:
    log.info("void_charge", extra={"txn": txn_id})
    return {"ok": True, "void_id": f"void_{txn_id[-6:]}"}
'''


# ── mock Read / Edit / Write — same semantics as the real built-ins ────────
@dataclass
class _FS:
    contents: str


class EditNotUniqueError(RuntimeError):
    """Raised by mock_edit when the old_string appears more than once."""


def mock_read(fs: _FS) -> str:
    return fs.contents


def mock_write(fs: _FS, new_contents: str) -> None:
    fs.contents = new_contents


def mock_edit(fs: _FS, old: str, new: str) -> None:
    """Faithful stand-in for the Edit tool: refuses to operate if `old` is
    not unique in the file."""
    # ── CONCEPT: tool errors come back as tool_result (is_error) ───────────
    # When a real Edit call fails, the failure is not silent and not fatal:
    # it rides back to the model as a `tool_result` flagged is_error: true,
    # whose text explains WHAT went wrong and HOW to recover ("expand it
    # with surrounding context, or use Read+Write"). That message is what
    # lets the agentic loop continue instead of the task dying.
    # See CONCEPTS.md#tool_use-and-tool_result-blocks
    n = fs.contents.count(old)
    if n == 0:
        raise EditNotUniqueError(f"old_string not found in file: {old!r}")
    if n > 1:
        raise EditNotUniqueError(
            f"old_string is not unique in the file (matches {n} times); "
            "expand it with surrounding context, or use Read+Write."
        )
    fs.contents = fs.contents.replace(old, new, 1)


# ── The walkthrough ────────────────────────────────────────────────────────
def _sep(title: str) -> None:
    print("\n" + "─" * 74)
    print(f" {title}")
    print("─" * 74)


def main() -> None:
    print("=" * 74)
    print(" Edit fallback — non-unique anchor → Read+Write recovery (OFFLINE)")
    print("=" * 74)

    _sep("Step 1 — Naive Edit attempt: old_string is the bare 'log.info'")
    fs = _FS(ORIGINAL)
    try:
        mock_edit(fs, "log.info", "log.debug")
    except EditNotUniqueError as e:
        print(f"  Edit FAILED ↯  {e}")
        print("  (Edit refuses to operate when the anchor is ambiguous — we'd")
        print("  otherwise rewrite all three call sites silently.)")

    _sep("Step 2 — Recovery: Read the file, locate the SPECIFIC instance, Write")
    # ── CONCEPT: agentic loop (recover, don't abort) ───────────────────────
    # Gather context → take action → verify → repeat. The Edit failure was
    # just a tool result informing the next step: gather more context (Read
    # the whole file), pick the exact instance, then act deterministically
    # (Write). Retrying the SAME failing call would be the anti-pattern —
    # a non-unique anchor fails identically every time.
    # See CONCEPTS.md#agentic-loop
    contents = mock_read(fs)
    # Suppose we wanted to change only the charge_card log line. The line
    # is unambiguous when we include its argument signature.
    target_line = 'log.info("charge_card", extra={"amount": amount_usd})'
    replacement = 'log.debug("charge_card", extra={"amount": amount_usd})'
    new_contents = contents.replace(target_line, replacement, 1)
    mock_write(fs, new_contents)
    print(f"  Wrote new contents ({len(new_contents)} bytes).")
    print("  Surrounding-context anchor used:")
    print(f"    old: {target_line}")
    print(f"    new: {replacement}")

    _sep("Step 3 — Successful Edit using a surrounding-context anchor")
    fs2 = _FS(ORIGINAL)
    # This time we use a uniquer anchor from the start.
    uniq_old = 'log.info("refund_charge", extra={"txn": txn_id})'
    uniq_new = 'log.debug("refund_charge", extra={"txn": txn_id})'
    mock_edit(fs2, uniq_old, uniq_new)
    print(f"  Edit OK — replaced {uniq_old!r}")
    print(f"          with         {uniq_new!r}")

    _sep("Takeaways")
    print(
        "  • Edit's uniqueness check is a feature — it prevents accidental\n"
        "    multi-site rewrites of a common substring.\n"
        "  • When Edit fails, two paths are available:\n"
        "      (a) expand the old_string with enough surrounding context to\n"
        "          make the match unique (Step 3 — best when one site needs\n"
        "          to change),\n"
        "      (b) Read the file, modify locally, Write the result (Step 2 —\n"
        "          best when several sites need correlated changes, or when\n"
        "          the surrounding context itself is also being rewritten).\n"
        "  • Never try to 'globally substitute' with Edit by guessing — the\n"
        "    uniqueness check exists to make that path impossible."
    )


if __name__ == "__main__":
    main()
