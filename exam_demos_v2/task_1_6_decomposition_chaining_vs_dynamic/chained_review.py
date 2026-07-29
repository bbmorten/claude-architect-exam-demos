"""Chained two-pass review — per-file local pass + cross-file integration pass.

Exam reference: Task 1.6 / exam Q12. Prompt chaining beats single-shot review
because reviewing 8 files in one prompt suffers from "attention dilution":
issues in any one file get washed out by the surrounding 7 files of context.

Pattern:
    PASS 1 — for each file, an independent LLM call (or, here, a fake-LLM
             stub) finds local issues. Each call sees ONE file only.
    PASS 2 — an integration call receives the JSON findings from pass 1 and
             produces a cross-file synthesis (priority order, themes,
             duplicates, anything spanning multiple files).

The fake-LLM stub returns canned per-file findings so the chaining pattern is
visible even without an API key. With `ANTHROPIC_API_KEY` set you get the
real LLM doing pass 1; pass 2 is still deterministic for reproducibility (a
small synthesizer in Python).

Run offline:
    uv run python exam_demos_v2/task_1_6_decomposition_chaining_vs_dynamic/chained_review.py

Run with API:
    ANTHROPIC_API_KEY=... uv run python exam_demos_v2/task_1_6_decomposition_chaining_vs_dynamic/chained_review.py --live
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

# corpus_gen is imported directly to avoid a separate `corpus/` listing.
from corpus_gen import CORPUS, FILES, ground_truth, write_corpus


@dataclass(frozen=True)
class Finding:
    file: str
    severity: str   # "low" | "med" | "high"
    category: str   # "security" | "bug" | "style" | "perf"
    message: str


# ---------------------------------------------------------------------------
# Fake LLM — returns canned findings keyed by the seeded-bug label.
# This is what runs when no API key is set (the default for the demo).
# ---------------------------------------------------------------------------
_CANNED: dict[str, list[Finding]] = {
    "clean": [],
    "off_by_one": [Finding("", "high", "bug",
        "Pagination slice `items[start:end]` uses `end = page * size - 1`, "
        "which drops the last item on each page. Should be `page * size`.")],
    "sql_injection": [Finding("", "high", "security",
        "SQL query built via f-string interpolation: SQL injection risk. "
        "Use a parameterised query (`conn.execute(\"... WHERE name = ?\", "
        "(username,))`).")],
    "mutable_default": [Finding("", "med", "bug",
        "Mutable default argument `log=[]` is shared across calls; every "
        "invocation that omits `log` keeps appending to the same list. "
        "Use `log=None` and initialize inside the function.")],
}


def fake_review_one_file(filename: str, _content: str) -> list[Finding]:
    kind = ground_truth().get(filename, "clean")
    return [Finding(filename, f.severity, f.category, f.message)
            for f in _CANNED.get(kind, [])]


# ---------------------------------------------------------------------------
# Real LLM (only used when --live is passed AND ANTHROPIC_API_KEY is set).
# Lazy import — never loaded in the offline path.
# ---------------------------------------------------------------------------
def llm_review_one_file(filename: str, content: str) -> list[Finding]:
    from anthropic import Anthropic
    client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    resp = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1024,
        system=(
            "You are a code reviewer. Find SUBSTANTIVE bugs and security "
            "issues — not style. Output JSON ONLY: a list of "
            '{"severity":"low|med|high","category":"security|bug|style|perf",'
            '"message":"..."}.'
        ),
        messages=[{"role": "user", "content": (
            f"# {filename}\n```python\n{content}\n```\n\n"
            "List findings as JSON only."
        )}],
    )
    text = "\n".join(b.text for b in resp.content if b.type == "text").strip()
    text = text.removeprefix("```json").removeprefix("```").removesuffix("```")
    try:
        items = json.loads(text)
    except json.JSONDecodeError:
        return []
    return [Finding(filename, it["severity"], it["category"], it["message"])
            for it in items]


# ---------------------------------------------------------------------------
# Pass 1: per-file
# ---------------------------------------------------------------------------
# ── CONCEPT: prompt chaining (static decomposition) ───────────────────
# The task's shape is known up front — "one local pass per file, then one
# integration pass" — so we chain fixed steps instead of letting an
# orchestrator decide dynamically. Each pass-1 call's context contains ONE
# file, so the model's attention is undiluted and any file can be re-run
# alone. See CONCEPTS.md#context-window
def per_file_pass(live: bool) -> list[Finding]:
    review = llm_review_one_file if live else fake_review_one_file
    findings: list[Finding] = []
    for name, _kind, content in FILES:
        f = review(name, content)
        print(f"  pass-1 {name}: {len(f)} finding(s)")
        findings.extend(f)
    return findings


# ---------------------------------------------------------------------------
# Pass 2: cross-file integration (deterministic synthesizer — no LLM needed)
# ---------------------------------------------------------------------------
# ── CONCEPT: integration pass ─────────────────────────────────────────
# Pass 2 sees only the compact pass-1 FINDINGS, never the raw files — the
# per-file exploration stays out of its context, exactly like a subagent
# returning a summary to a coordinator. Its job is what no single-file view
# can do: rank, group, and spot cross-cutting themes. See CONCEPTS.md#subagent
def integration_pass(findings: list[Finding]) -> str:
    """Produce a cross-file synthesis ordered by severity, grouped by category."""
    by_sev = {"high": [], "med": [], "low": []}
    for f in findings:
        by_sev.setdefault(f.severity, []).append(f)

    by_cat: dict[str, list[Finding]] = {}
    for f in findings:
        by_cat.setdefault(f.category, []).append(f)

    lines = ["# Cross-file review synthesis (pass 2)\n",
             f"Total findings: {len(findings)}",
             f"  by severity : { {k: len(v) for k, v in by_sev.items()} }",
             f"  by category : { {k: len(v) for k, v in by_cat.items()} }",
             ""]

    for sev in ("high", "med", "low"):
        items = by_sev.get(sev, [])
        if not items:
            continue
        lines.append(f"## {sev.upper()} ({len(items)})")
        for f in items:
            lines.append(f"  - [{f.category}] {f.file}: {f.message}")
        lines.append("")

    # Cross-cutting theme detection — small but illustrates pass-2's job.
    if any(f.category == "security" for f in findings) and len(findings) > 1:
        lines.append("Cross-cutting theme: at least one security finding "
                     "exists; recommend a follow-up security-focused pass.")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------
def main() -> None:
    write_corpus()
    live = "--live" in sys.argv
    if live and not os.environ.get("ANTHROPIC_API_KEY"):
        print("--live requires ANTHROPIC_API_KEY; falling back to offline.")
        live = False

    print("=" * 74)
    print(f" Chained two-pass review on {CORPUS}/ "
          f"({'LIVE LLM' if live else 'offline fake LLM'})")
    print("=" * 74)
    print("\n──── pass 1: per-file (independent LLM call per file) ────")
    findings = per_file_pass(live=live)

    print("\n──── pass 2: cross-file integration synthesis ────")
    print(integration_pass(findings))


if __name__ == "__main__":
    main()
