"""Offline simulator for `.claude/rules/*.md` glob activation.

Given a list of edited file paths (relative to the workspace root),
prints which topic rules would activate for each path.

Models the load-on-demand contract:
  - Every `.md` file in `<workspace>/.claude/rules/` has YAML frontmatter
    with a `paths:` list of glob patterns.
  - For each edited file, every rule whose patterns match the file path
    (gitignore-style globs: `**` crosses `/`, `*` does not) is loaded.
  - A rule with NO `paths:` would match nothing here — it would need to
    be `@import`ed from a CLAUDE.md instead.

What this teaches
-----------------
Path-scoped rules are the load-on-match half of the CLAUDE.md story: a
rule's body enters the context window ONLY when an edited path matches
its `paths:` globs. One rule file covers a convention wherever it appears
in the tree — no per-directory copies to drift apart. That is the exam-Q6
answer for conventions that follow a file TYPE (all `*.test.tsx`) rather
than a directory.

Concept map:
    path-scoped rules   → CONCEPTS.md#path-scoped-rules
    CLAUDE.md hierarchy → CONCEPTS.md#claudemd-and-the-configuration-hierarchy
    context budget      → CONCEPTS.md#context-window

Usage:
    python match_simulator.py src/api/users.ts src/components/Button.test.tsx
    python match_simulator.py terraform/main.tf src/api/users.ts
"""

from __future__ import annotations

import fnmatch
import re
import sys
from dataclasses import dataclass
from pathlib import Path


# ── CONCEPT: glob semantics (`**` vs `*`) ─────────────────────────────────
# `**` crosses `/` boundaries; a single `*` stops at them. So `*.test.tsx`
# only matches at the workspace ROOT — you need `**/*.test.tsx` for "any
# depth". Getting this wrong is the most common reason a rule that looks
# right never fires. (stdlib fnmatch's `*` crosses `/`, which is why the
# simulator implements its own matcher.) See CONCEPTS.md#path-scoped-rules
def _glob_to_regex(pattern: str) -> re.Pattern[str]:
    """Convert a gitignore-flavored glob to a regex. `**` matches across
    `/` boundaries; `*` matches anything except `/`."""
    i = 0
    out = ["^"]
    while i < len(pattern):
        c = pattern[i]
        if c == "*":
            if i + 1 < len(pattern) and pattern[i + 1] == "*":
                # `**` — zero or more path segments
                out.append(".*")
                i += 2
                # consume a trailing slash so `**/foo` matches `foo` too
                if i < len(pattern) and pattern[i] == "/":
                    i += 1
            else:
                out.append("[^/]*")
                i += 1
        elif c == "?":
            out.append("[^/]")
            i += 1
        elif c in ".+()|^$":
            out.append(re.escape(c))
            i += 1
        else:
            out.append(c)
            i += 1
    out.append("$")
    return re.compile("".join(out))


def glob_match(pattern: str, path: str) -> bool:
    return bool(_glob_to_regex(pattern).match(path))

ROOT = Path(__file__).resolve().parent / "fixture_workspace"
RULES_DIR = ROOT / ".claude" / "rules"


@dataclass(frozen=True)
class Rule:
    path: Path
    description: str
    patterns: tuple[str, ...]


# ── CONCEPT: `paths:` frontmatter is the load trigger ─────────────────────
# The YAML block at the top of each rule file declares WHEN the rule loads.
# No `paths:` = no trigger: such a rule would need an `@import` from a
# CLAUDE.md instead (always-loaded), or it never loads at all.
# See CONCEPTS.md#path-scoped-rules
def _parse_frontmatter(md: Path) -> dict:
    """Tiny YAML-ish parser. Only handles `paths:` list + `description:` scalar."""
    text = md.read_text()
    if not text.startswith("---"):
        return {}
    end = text.find("---", 3)
    if end == -1:
        return {}
    fm = text[3:end]
    out: dict = {}
    current_key = None
    for raw in fm.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if line.startswith("  - ") or line.startswith("- "):
            val = line.split("-", 1)[1].strip().strip('"').strip("'")
            if current_key:
                out.setdefault(current_key, []).append(val)
        elif ":" in line and not line.startswith(" "):
            k, _, v = line.partition(":")
            current_key = k.strip()
            v = v.strip()
            if v:
                out[current_key] = v.strip('"').strip("'")
            else:
                out[current_key] = []
    return out


def load_rules() -> list[Rule]:
    rules: list[Rule] = []
    if not RULES_DIR.is_dir():
        return rules
    for md in sorted(RULES_DIR.glob("*.md")):
        fm = _parse_frontmatter(md)
        patterns = fm.get("paths") or []
        if isinstance(patterns, str):
            patterns = [patterns]
        desc = fm.get("description") or "(no description)"
        rules.append(Rule(md, str(desc), tuple(patterns)))
    return rules


def matches(rule: Rule, edited_rel: str) -> list[str]:
    """Return the subset of rule.patterns that match the edited path.
    Uses gitignore-style `**` semantics, not stdlib fnmatch."""
    return [p for p in rule.patterns if glob_match(p, edited_rel)]


def diagnose(edited_paths: list[str]) -> None:
    # ── CONCEPT: load-on-match keeps the context lean ──────────────────────
    # Only rules whose globs match the edited path enter the context window;
    # the Terraform conventions never spend tokens on a React edit. This is
    # the context-budget argument for glob scoping over one big always-loaded
    # root CLAUDE.md. See CONCEPTS.md#context-window
    rules = load_rules()
    if not rules:
        print(f"No rules found in {RULES_DIR}")
        return

    print("Rules available:")
    for r in rules:
        print(f"  - {r.path.relative_to(ROOT)}  →  paths={list(r.patterns)}")
    print()

    for edited in edited_paths:
        norm = edited.lstrip("./")
        print(f"Edited: {norm}")
        active: list[tuple[Rule, list[str]]] = []
        for r in rules:
            hits = matches(r, norm)
            if hits:
                active.append((r, hits))
        if not active:
            print("  (no topic rules activate — only CLAUDE.md hierarchy applies)")
        else:
            for r, hits in active:
                print(
                    f"  + {r.path.relative_to(ROOT)}"
                    f"  ({r.description})"
                )
                for h in hits:
                    print(f"      matched glob: {h}")
        print()


def main() -> int:
    args = sys.argv[1:]
    if not args:
        # Default demo if no args
        args = [
            "src/api/users.ts",
            "src/components/Button.test.tsx",
            "terraform/main.tf",
            "src/lib/random.ts",
        ]
        print("(no args given — running default demo set)\n")
    diagnose(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
