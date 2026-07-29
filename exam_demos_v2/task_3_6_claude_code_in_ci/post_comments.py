"""Format Claude's structured findings as inline PR comments.

Reads findings from a JSON file (or stdin), validates the shape against
the local schema, formats each finding as the `gh pr review` /
`gh api` call that would post it, and prints those commands.

In CI this script would shell out and actually post. In the offline
demo it prints the commands so you can SEE the round trip without
needing a GitHub token.

What this teaches
-----------------
The model runs exactly once in this pipeline — under `claude -p` in the
workflow. Everything downstream (this script) is ordinary deterministic
code, and that only works because the model's output is schema-enforced
JSON, not prose. The schema guarantees the JSON *parses* (syntax); this
script still checks the *values* (semantics) — that split is the exam's
recurring "syntax vs. semantics" point.

Concept map:
    non-interactive mode → CONCEPTS.md#non-interactive-mode
    structured output    → CONCEPTS.md#structured-output-tool-use--json-schema
    session isolation    → CONCEPTS.md#session-resume-and-fork

Usage:
    # default — read ./findings.json and PRINT the gh calls
    python post_comments.py

    # explicit file
    python post_comments.py --findings findings.json --pr 42 --sha abc123

    # from stdin
    python post_comments.py < findings.json

    # actually execute (off by default — needs GH_TOKEN + a real PR)
    python post_comments.py --execute --pr 42 --sha abc123
"""

from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
SCHEMA_PATH = HERE / "schema.json"
DEFAULT_FINDINGS = HERE / "findings.json"


SEVERITY_PREFIX = {
    "blocker": "[BLOCKER]",
    "major": "[MAJOR]",
    "nit": "[nit]",
}


# ── CONCEPT: schema eliminates syntax errors, not semantic ones ────────────
# `--json-schema` already guaranteed this payload PARSES and has the right
# shape. We still validate here because a schema can't promise the VALUES
# are sane (a line number that isn't in the diff, say) — and because a
# pipeline step should never trust its input shape blindly.
# See CONCEPTS.md#structured-output-tool-use--json-schema
def _validate_shape(payload: Any) -> list[dict]:
    """Lightweight validation against the schema's required fields.
    We don't pull in jsonschema as a dep — this is a teaching demo."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be a JSON object")
    findings = payload.get("findings")
    if not isinstance(findings, list):
        raise ValueError("payload.findings must be a list")
    out: list[dict] = []
    for i, f in enumerate(findings):
        if not isinstance(f, dict):
            raise ValueError(f"findings[{i}] must be an object")
        for key in ("file", "line", "severity", "issue"):
            if key not in f:
                raise ValueError(f"findings[{i}] missing required field '{key}'")
        if f["severity"] not in {"blocker", "major", "nit"}:
            raise ValueError(
                f"findings[{i}].severity must be one of blocker/major/nit"
            )
        if not isinstance(f["line"], int) or f["line"] < 1:
            raise ValueError(f"findings[{i}].line must be a positive integer")
        out.append(f)
    return out


def _format_comment_body(f: dict) -> str:
    """Inline PR-comment body for a single finding."""
    sev = SEVERITY_PREFIX.get(f["severity"], f["severity"])
    parts = [f"{sev} {f['issue']}"]
    if f.get("suggested_fix"):
        parts.append("")
        parts.append("**Suggested fix:**")
        parts.append("")
        parts.append("```")
        parts.append(str(f["suggested_fix"]))
        parts.append("```")
    if f.get("detected_pattern"):
        parts.append("")
        parts.append(f"_pattern: `{f['detected_pattern']}`_")
    return "\n".join(parts)


# ── CONCEPT: enums make downstream logic deterministic ─────────────────────
# Because `severity` is a schema-enforced enum (blocker/major/nit), plain
# Python can compute the verdict — no second model call, no prose parsing.
# This is the payoff of structured output: the next step is just code.
def _compute_verdict(findings: list[dict]) -> str:
    sevs = {f["severity"] for f in findings}
    if "blocker" in sevs:
        return "REQUEST_CHANGES"
    if "major" in sevs:
        return "COMMENT"
    return "APPROVE"


def build_calls(findings: list[dict], pr: str, sha: str) -> list[list[str]]:
    """Build the `gh api` calls that post each finding as an inline PR
    review comment. Returns a list of argv lists."""
    calls: list[list[str]] = []
    # Each finding -> POST /repos/{owner}/{repo}/pulls/{pr}/comments
    # We use `gh api` so the demo doesn't require knowing the owner/repo.
    # In CI you'd derive those from $GITHUB_REPOSITORY.
    for f in findings:
        body = _format_comment_body(f)
        calls.append([
            "gh", "api",
            "--method", "POST",
            f"/repos/$OWNER_REPO/pulls/{pr}/comments",
            "-f", f"body={body}",
            "-f", f"commit_id={sha}",
            "-f", f"path={f['file']}",
            "-F", f"line={f['line']}",
            "-f", "side=RIGHT",
        ])
    # Plus the overall review event
    verdict = _compute_verdict(findings)
    calls.append([
        "gh", "pr", "review", pr,
        f"--{verdict.lower().replace('_', '-')}",
        "--body", f"Claude review complete. Verdict: {verdict}.",
    ])
    return calls


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--findings", type=Path, default=None,
                    help=f"Path to findings JSON (default: {DEFAULT_FINDINGS})")
    ap.add_argument("--pr", default="PR_NUMBER",
                    help="PR number for the gh call (default: placeholder)")
    ap.add_argument("--sha", default="HEAD_SHA",
                    help="Commit SHA for the inline comment (default: placeholder)")
    # ── CONCEPT: dry-run by default ─────────────────────────────────────────
    # The offline path prints the gh calls instead of making them — the demo
    # runs with no GitHub token and no API key, and you can inspect exactly
    # what WOULD hit the PR before flipping --execute. Same instinct as
    # plan-before-apply: mutations are opt-in, visibility is free.
    ap.add_argument("--execute", action="store_true",
                    help="Actually run the gh calls. Off by default.")
    args = ap.parse_args()

    if args.findings:
        payload = json.loads(args.findings.read_text())
    elif not sys.stdin.isatty():
        data = sys.stdin.read()
        payload = json.loads(data) if data.strip() else json.loads(DEFAULT_FINDINGS.read_text())
    else:
        payload = json.loads(DEFAULT_FINDINGS.read_text())

    findings = _validate_shape(payload)
    print(f"\nValidated {len(findings)} findings against schema.\n")

    calls = build_calls(findings, args.pr, args.sha)
    print(f"Verdict: {_compute_verdict(findings)}\n")
    print("Calls that would be made:\n")
    for c in calls:
        print("  " + " ".join(shlex.quote(p) for p in c))
        print()

    if args.execute:
        print("\nExecuting (one shot per call) ...\n")
        for c in calls:
            subprocess.run(c, check=False)

    return 0


if __name__ == "__main__":
    sys.exit(main())
