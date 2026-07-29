"""Offline simulator: which CLAUDE.md / rules files load for a given file path.

Models Claude Code's hierarchy walk:

  1. User-level config:  ~/.claude/CLAUDE.md          (always loaded)
  2. Project root:       <root>/CLAUDE.md             (always loaded)
  3. Walk down to file:  every CLAUDE.md in any
                         directory on the path from
                         <root> down to the edited file
                         is loaded, root-to-leaf
  4. Topic rules:        every <root>/.claude/rules/*.md whose
                         YAML `paths:` glob matches the edited file

The `@import` directive in a CLAUDE.md (`@.claude/rules/foo.md`) pulls in
that file unconditionally — independent of the `paths:` match.

What this teaches
-----------------
CLAUDE.md is not one file — it is a *concatenation*: every discovered file
loads, broadest scope first, most specific last. Nothing "overrides"
anything; a more specific file simply ADDS instructions. The reason for
the scoping machinery is the context window: an always-loaded rule costs
tokens in every session, so rules should load only where they apply.

Concept map:
    CLAUDE.md hierarchy → CONCEPTS.md#claudemd-and-the-configuration-hierarchy
    path-scoped rules   → CONCEPTS.md#path-scoped-rules
    context budget      → CONCEPTS.md#context-window

Usage:
    python diagnose.py packages/api/users.ts
    python diagnose.py packages/web/app/page.tsx
    python diagnose.py packages/api/users.test.ts
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path


def _glob_to_regex(pattern: str) -> re.Pattern[str]:
    """gitignore-flavored: `**` crosses `/`, `*` does not."""
    i = 0
    out = ["^"]
    while i < len(pattern):
        c = pattern[i]
        if c == "*":
            if i + 1 < len(pattern) and pattern[i + 1] == "*":
                out.append(".*")
                i += 2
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


def _glob_match(pattern: str, path: str) -> bool:
    return bool(_glob_to_regex(pattern).match(path))

ROOT = Path(__file__).resolve().parent / "fixture_workspace"


@dataclass
class LoadedFile:
    path: Path
    reason: str

    def render(self) -> str:
        rel = self.path.relative_to(ROOT) if self.path.is_relative_to(ROOT) else self.path
        return f"  - {rel}  ({self.reason})"


def _parse_frontmatter(md: Path) -> dict:
    """Tiny YAML-ish frontmatter parser. Only handles what we use:
    `paths:` as a YAML list of strings."""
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


# ── CONCEPT: @import (modular CLAUDE.md) ──────────────────────────────────
# A body line like `@.claude/rules/testing.md` pulls that file in
# UNCONDITIONALLY — the root file stays small, but the imported topic still
# loads every session. Contrast with `paths:` frontmatter (step 4 below),
# which loads a rule only for matching files. Use @import for "should
# ALWAYS load", a glob for "load only on match".
# See CONCEPTS.md#claudemd-and-the-configuration-hierarchy
def _imports(md: Path) -> list[Path]:
    """Find `@<relative-path>` import directives in the body."""
    out: list[Path] = []
    for line in md.read_text().splitlines():
        s = line.strip()
        if s.startswith("@") and not s.startswith("@import"):
            ref = s[1:].split()[0]
            target = (ROOT / ref).resolve()
            if target.exists():
                out.append(target)
    return out


def resolve(edited_rel: str) -> list[LoadedFile]:
    edited = (ROOT / edited_rel).resolve()
    loaded: list[LoadedFile] = []
    seen: set[Path] = set()

    def add(p: Path, reason: str) -> None:
        if p in seen or not p.exists():
            return
        seen.add(p)
        loaded.append(LoadedFile(p, reason))
        for imp in _imports(p):
            add(imp, f"@import from {p.relative_to(ROOT)}")

    # ── CONCEPT: user scope vs project scope ──────────────────────────────
    # ~/.claude/CLAUDE.md applies to every project on THIS machine only —
    # it is never shared via version control. That is the whole Q4-style
    # diagnosis: team rules placed here silently vanish for every teammate.
    # The fix is to move them into the checked-in project CLAUDE.md.
    # See CONCEPTS.md#claudemd-and-the-configuration-hierarchy
    # 1. user-level (simulated — we don't actually walk $HOME)
    loaded.append(LoadedFile(
        Path("~/.claude/CLAUDE.md").expanduser(),
        "user-level (simulated, not read here)",
    ))

    # ── CONCEPT: hierarchy = concatenation, broadest → most specific ─────
    # Claude Code loads ALL discovered CLAUDE.md files: project root first,
    # then each directory on the path down to the edited file. They are
    # concatenated, not overridden — packages/api/CLAUDE.md ADDS Fastify
    # rules on top of the root's pnpm rules; it does not replace them.
    # See CONCEPTS.md#claudemd-and-the-configuration-hierarchy
    # 2 + 3. project-root CLAUDE.md, then every directory CLAUDE.md
    # from the root down to the file's parent.
    parts = edited.relative_to(ROOT).parts[:-1]  # drop filename
    cursor = ROOT
    add(cursor / "CLAUDE.md", "project root")
    for part in parts:
        cursor = cursor / part
        add(cursor / "CLAUDE.md", f"directory: {cursor.relative_to(ROOT)}")

    # ── CONCEPT: path-scoped rules (load-on-match) ────────────────────────
    # A rule file with `paths:` globs in its frontmatter loads ONLY when the
    # edited file matches — the context window stays lean until the rule is
    # relevant. This is the right home for cross-cutting conventions (test
    # style, security checklists) that don't follow the directory tree.
    # See CONCEPTS.md#path-scoped-rules
    # 4. topic rules under .claude/rules/ with matching `paths:`
    rules_dir = ROOT / ".claude" / "rules"
    if rules_dir.is_dir():
        rel = str(edited.relative_to(ROOT))
        for rule in sorted(rules_dir.glob("*.md")):
            fm = _parse_frontmatter(rule)
            patterns = fm.get("paths") or []
            if isinstance(patterns, str):
                patterns = [patterns]
            for pat in patterns:
                if _glob_match(pat, rel):
                    add(rule, f"topic rule matches glob '{pat}'")
                    break

    return loaded


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    edited = sys.argv[1]
    print(f"\nEdited file: {edited}\n")
    print("Files Claude Code would load, in order:\n")
    for entry in resolve(edited):
        print(entry.render())
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
