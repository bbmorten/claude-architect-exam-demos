"""Multi-pass code review — answers the "attention dilution" question.

Compares two architectures against the same 50-file corpus (15 with seeded bugs):

  A) ONE-SHOT BIG PROMPT — concatenate every file into a single prompt and ask
     the model to list every bug it finds. Cheap in API calls but vulnerable
     to attention dilution: as the file count grows the model overlooks bugs.

  B) MULTI-PASS (RECOMMENDED) — one focused review call PER FILE (in parallel,
     bounded by a semaphore), then ONE cross-file integration call that
     consolidates the per-file findings into a final report. Each per-file
     pass sees only its one file, so attention is undiluted.

Both architectures see the same code. We score precision and recall for
"did the architecture flag a buggy file as buggy" against the generator's
ground-truth manifest. The multi-pass architecture is typically:

  * higher recall (catches more of the 15 seeded bugs)
  * comparable or higher precision (fewer hallucinated bugs on clean files)
  * higher cost in API calls but lower wall-clock time (per-file calls run
    in parallel)

Run:

    uv run python multi_pass_review/reviewer.py

Requires `ANTHROPIC_API_KEY` in the project `.env`.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path
from typing import Any

import anthropic
from anthropic import AsyncAnthropic
from dotenv import load_dotenv

from code_generator import generate

load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env")

PER_FILE_MODEL = "claude-sonnet-4-6"      # one focused review per file
INTEGRATION_MODEL = "claude-opus-4-7"     # cross-file synthesis
ONE_SHOT_MODEL = "claude-opus-4-7"        # the "all files in one prompt" baseline

CONCURRENCY = 10                          # cap parallel per-file requests

CORPUS_DIR = Path(__file__).parent / "corpus"


# ─── per-file pass ──────────────────────────────────────────────────────────

PER_FILE_SYSTEM = (
    "You are a careful Python code reviewer. You will be given ONE small Python "
    "file. Decide whether it contains an UNAMBIGUOUS, OBJECTIVE bug that you "
    "would call out in a real code review.\n\n"
    "DO flag things like: mutable default arguments, bare `except:`, resource "
    "leaks (open() without `with`), hardcoded secrets, SQL injection via "
    "string interpolation, `is` used to compare strings/integers, shadowing "
    "builtins like `list`/`dict` in parameter names, missing `await` on an "
    "async call, off-by-one errors with a clear correctness contract (e.g. a "
    "docstring that says one thing and the loop does another), `assert` for "
    "runtime validation in code that could be run with `-O`.\n\n"
    "DO NOT flag: style preferences, missing type hints, missing input "
    "validation that isn't explicitly required, hypothetical future risks, "
    "'this could be improved' thoughts, or anything you are not highly "
    "confident is a real defect. When in doubt, say has_issue=false. "
    "Most files in this corpus are intentionally clean.\n\n"
    "Reply with ONE JSON object and nothing else, exactly:\n"
    '  {"file": "<filename>", "has_issue": <true|false>, '
    '"issue_kind": "<short_tag_or_empty>", "summary": "<one_line_summary>"}'
)


async def _review_one(
    client: AsyncAnthropic,
    sem: asyncio.Semaphore,
    filename: str,
    source: str,
) -> dict[str, Any]:
    """Single focused review of one file. Returns a structured finding dict."""
    async with sem:
        prompt = (
            f"FILE: {filename}\n"
            "```python\n"
            f"{source}"
            "```\n\n"
            "Review this file. Reply with the JSON object only."
        )
        response = await client.messages.create(
            model=PER_FILE_MODEL,
            max_tokens=512,
            system=PER_FILE_SYSTEM,
            messages=[{"role": "user", "content": prompt}],
        )
        text = next((b.text for b in response.content if b.type == "text"), "")
        try:
            data = json.loads(text.strip().removeprefix("```json").removesuffix("```").strip())
        except json.JSONDecodeError:
            return {"file": filename, "has_issue": False, "issue_kind": "",
                    "summary": "(reviewer returned non-JSON; ignored)",
                    "parse_error": True, "raw": text[:200]}
        # Defensive defaults — model occasionally omits a field.
        return {
            "file": data.get("file", filename),
            "has_issue": bool(data.get("has_issue", False)),
            "issue_kind": data.get("issue_kind", ""),
            "summary": data.get("summary", ""),
        }


async def per_file_pass(client: AsyncAnthropic, manifest: list[dict]) -> list[dict]:
    sem = asyncio.Semaphore(CONCURRENCY)
    tasks = [
        _review_one(client, sem, m["file"], (CORPUS_DIR / m["file"]).read_text())
        for m in manifest
    ]
    return await asyncio.gather(*tasks)


# ─── cross-file integration pass ───────────────────────────────────────────

INTEGRATION_SYSTEM = (
    "You consolidate per-file code-review findings into a short cross-file "
    "report. Identify recurring patterns (e.g., the same anti-pattern appearing "
    "in multiple files), highest-priority issues, and any suspicious clusters. "
    "Be concise — under 250 words. Do not re-review the code, just synthesize "
    "the structured findings you are given."
)


async def integration_pass(client: AsyncAnthropic, findings: list[dict]) -> str:
    flagged = [f for f in findings if f["has_issue"]]
    payload = {
        "total_files_reviewed": len(findings),
        "files_flagged": len(flagged),
        "flagged_findings": flagged,
    }
    response = await client.messages.create(
        model=INTEGRATION_MODEL,
        max_tokens=2048,
        system=INTEGRATION_SYSTEM,
        messages=[{"role": "user", "content": json.dumps(payload, indent=2)}],
    )
    return next((b.text for b in response.content if b.type == "text"), "")


# ─── one-shot big-prompt baseline ──────────────────────────────────────────

ONE_SHOT_SYSTEM = (
    "You are a careful Python code reviewer. You will be given many small Python "
    "files concatenated into one prompt, each preceded by a `### FILE:` header. "
    "Identify every file that contains a real bug, security issue, or "
    "anti-pattern. Only flag what is actually problematic.\n\n"
    "Reply with ONE JSON object and nothing else, exactly:\n"
    '  {"findings": ['
    '{"file": "<filename>", "has_issue": true, "issue_kind": "<short_tag>", '
    '"summary": "<one_line_summary>"}, ...]}\n\n'
    "Include an entry ONLY for files that have an issue. Files you do not "
    "include are assumed clean."
)


async def one_shot_pass(client: AsyncAnthropic, manifest: list[dict]) -> list[dict]:
    body_parts = []
    for m in manifest:
        src = (CORPUS_DIR / m["file"]).read_text()
        body_parts.append(f"### FILE: {m['file']}\n```python\n{src}```\n")
    big_blob = "\n".join(body_parts)

    response = await client.messages.create(
        model=ONE_SHOT_MODEL,
        max_tokens=4096,
        system=ONE_SHOT_SYSTEM,
        messages=[{"role": "user", "content":
                   "Review these files and report every bug you find.\n\n" + big_blob}],
    )
    text = next((b.text for b in response.content if b.type == "text"), "")
    try:
        data = json.loads(text.strip().removeprefix("```json").removesuffix("```").strip())
        flagged = data.get("findings", [])
    except json.JSONDecodeError:
        print(f"  ⚠️  one-shot returned non-JSON; assuming zero findings.\n  raw: {text[:200]}")
        flagged = []

    # Normalize to the same per-file shape as the multi-pass output.
    flagged_files = {f["file"]: f for f in flagged}
    out = []
    for m in manifest:
        if m["file"] in flagged_files:
            entry = flagged_files[m["file"]]
            out.append({
                "file": m["file"],
                "has_issue": True,
                "issue_kind": entry.get("issue_kind", ""),
                "summary": entry.get("summary", ""),
            })
        else:
            out.append({"file": m["file"], "has_issue": False,
                        "issue_kind": "", "summary": ""})
    return out


# ─── scoring ───────────────────────────────────────────────────────────────

def score(findings: list[dict], manifest: list[dict]) -> dict[str, Any]:
    """Compute precision/recall on the binary 'is this file buggy?' decision."""
    truth = {m["file"]: m["is_buggy"] for m in manifest}
    tp = fp = fn = tn = 0
    misses: list[str] = []
    false_alarms: list[str] = []
    for f in findings:
        actual = truth[f["file"]]
        predicted = f["has_issue"]
        if actual and predicted:
            tp += 1
        elif actual and not predicted:
            fn += 1
            misses.append(f["file"])
        elif not actual and predicted:
            fp += 1
            false_alarms.append(f["file"])
        else:
            tn += 1
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    return {
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": precision, "recall": recall,
        "missed_bugs": misses,
        "false_alarms": false_alarms,
    }


def _print_report(label: str, result: dict, elapsed: float) -> None:
    print(f"\n  ── {label} ──")
    print(f"  elapsed:    {elapsed:5.1f}s")
    print(f"  TP / FP:    {result['tp']:>3} / {result['fp']:>3}")
    print(f"  FN / TN:    {result['fn']:>3} / {result['tn']:>3}")
    print(f"  precision:  {result['precision']:.2f}    recall: {result['recall']:.2f}")
    if result["missed_bugs"]:
        print(f"  missed:     {', '.join(result['missed_bugs'])}")
    if result["false_alarms"]:
        print(f"  false alarms: {', '.join(result['false_alarms'])}")


# ─── main ─────────────────────────────────────────────────────────────────

async def main() -> None:
    print("═" * 72)
    print("  Multi-pass code review demo — 50 files, 15 with seeded bugs")
    print("═" * 72)

    manifest = generate(CORPUS_DIR)
    print(f"\nGenerated corpus at {CORPUS_DIR}: "
          f"{len(manifest)} files, "
          f"{sum(1 for m in manifest if m['is_buggy'])} buggy.")

    client = AsyncAnthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    # Architecture A — one-shot big prompt
    print("\n[A] one-shot: all 50 files concatenated into a single prompt…")
    t0 = time.monotonic()
    one_shot_findings = await one_shot_pass(client, manifest)
    one_shot_elapsed = time.monotonic() - t0
    one_shot_result = score(one_shot_findings, manifest)

    # Architecture B — multi-pass (per-file local + cross-file integration)
    print(f"\n[B] multi-pass: {len(manifest)} per-file reviews "
          f"(concurrency={CONCURRENCY}) + 1 integration pass…")
    t0 = time.monotonic()
    per_file_findings = await per_file_pass(client, manifest)
    summary = await integration_pass(client, per_file_findings)
    multi_pass_elapsed = time.monotonic() - t0
    multi_pass_result = score(per_file_findings, manifest)

    # Report
    print("\n" + "═" * 72)
    print("  RESULTS  (ground truth: 15 buggy, 35 clean)")
    print("═" * 72)
    _print_report("[A] one-shot big prompt", one_shot_result, one_shot_elapsed)
    _print_report("[B] multi-pass (per-file + integration)",
                  multi_pass_result, multi_pass_elapsed)

    print("\n  ── integration-pass synthesis (from [B]) ──")
    for line in summary.splitlines():
        print(f"  {line}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except anthropic.APIError as exc:
        print(f"\nAPI error: {exc}")
        raise
