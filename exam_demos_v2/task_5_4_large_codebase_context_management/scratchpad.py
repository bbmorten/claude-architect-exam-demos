"""Persistent on-disk scratchpad for long codebase-exploration sessions.

Task 5.4: an agent exploring an unfamiliar codebase over many turns accumulates
findings that are too important to summarize away but too detailed to keep
verbatim in the prompt. The pattern: a small on-disk scratchpad the agent
appends to, organized by phase. The PROMPT carries a pointer ("see scratchpad
for phase-1 findings") and a brief index — the full content lives on disk and
is recalled by `recall(query)` only when needed.

Pure Python — no SDK imports. Run a deterministic worked example offline:

    uv run python exam_demos_v2/task_5_4_large_codebase_context_management/scratchpad.py
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


# ── CONCEPT: context window (state that outlives it) ─────────────────────
# The window is finite; a multi-hour exploration produces more findings than
# it can hold. The scratchpad moves those findings OUT of the conversation and
# onto disk — the prompt carries only the compact index(); details come back
# via recall(query) only when needed. See CONCEPTS.md#context-window
@dataclass
class Scratchpad:
    """A markdown-backed scratchpad scoped to one session.

    Files live under ./scratchpad/<session>.md so they persist across runs.
    """

    session: str
    root: Path = Path("scratchpad")

    @property
    def path(self) -> Path:
        return self.root / f"{self.session}.md"

    def _ensure(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            header = f"# Scratchpad — {self.session}\n\nCreated: {datetime.now(timezone.utc).isoformat()}\n\n"
            self.path.write_text(header, encoding="utf-8")

    def append(self, phase: str, finding: str) -> None:
        """Append a finding under a phase heading. Re-uses an existing phase
        heading if present (so multiple findings under the same phase cluster
        together)."""
        self._ensure()
        text = self.path.read_text(encoding="utf-8")
        marker = f"## {phase}"
        entry = f"- {finding}\n"
        if marker in text:
            # insert under existing heading (at end of that section)
            lines = text.splitlines(keepends=True)
            out: list[str] = []
            inserted = False
            for i, line in enumerate(lines):
                out.append(line)
                if line.rstrip() == marker:
                    # find end of this section
                    j = i + 1
                    while j < len(lines) and not lines[j].startswith("## "):
                        j += 1
                    # write everything up to j, then entry, then the rest
                    out.extend(lines[i + 1 : j])
                    out.append(entry)
                    out.extend(lines[j:])
                    inserted = True
                    break
            if inserted:
                self.path.write_text("".join(out), encoding="utf-8")
            else:
                self.path.write_text(text + f"\n{marker}\n{entry}", encoding="utf-8")
        else:
            self.path.write_text(text + f"\n{marker}\n{entry}", encoding="utf-8")

    # ── CONCEPT: compaction survival ──────────────────────────────────────
    # Compaction summarizes the conversation and loses precise detail. A file
    # on disk is immune: after /compact or a restart, recall(query) re-derives
    # exactly what the summary dropped. See CONCEPTS.md#compaction
    def recall(self, query: str) -> list[str]:
        """Substring search across the scratchpad — returns matching lines.
        A real implementation would use semantic search; substring is enough
        here to demonstrate the *pattern*."""
        if not self.path.exists():
            return []
        q = query.lower()
        return [
            line.rstrip()
            for line in self.path.read_text(encoding="utf-8").splitlines()
            if q in line.lower()
        ]

    # ── CONCEPT: pointer in the prompt, library on disk ───────────────────
    # index() is the only part that enters the context window — a few lines
    # of phase→count. The model spends tokens on a POINTER to the knowledge,
    # not the knowledge itself. See CONCEPTS.md#context-window
    def index(self) -> str:
        """Compact index of phase headings + count of findings per phase —
        suitable for inclusion in a prompt."""
        if not self.path.exists():
            return "(empty)"
        out: list[str] = []
        current: str | None = None
        count = 0
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if line.startswith("## "):
                if current is not None:
                    out.append(f"  {current}: {count} finding(s)")
                current = line[3:].strip()
                count = 0
            elif line.lstrip().startswith("- ") and current is not None:
                count += 1
        if current is not None:
            out.append(f"  {current}: {count} finding(s)")
        return "\n".join(out) if out else "(no phases yet)"

    def reset(self) -> None:
        if self.path.exists():
            self.path.unlink()


# ----------------------------------------------------------------------------
# Worked example: three-phase exploration of a fictional codebase
# ----------------------------------------------------------------------------
def main() -> None:
    pad = Scratchpad(session="worked-example", root=Path(__file__).parent / "scratchpad")
    pad.reset()

    print("=" * 70)
    print(" Scratchpad worked example — 3-phase exploration of a fictional repo")
    print("=" * 70)

    # Phase 1: orient
    print("\n--- PHASE 1: orient (entry points) ---")
    pad.append("phase_1_orient", "Entry point is cmd/server/main.go (cobra root command)")
    pad.append("phase_1_orient", "Config loaded from config/server.yaml via viper")
    pad.append("phase_1_orient", "HTTP routes registered in internal/api/router.go")
    print(pad.index())

    # Phase 2: trace a feature
    print("\n--- PHASE 2: trace the refund flow ---")
    pad.append("phase_2_refund_flow", "POST /v1/refund → internal/api/refund.go::Create")
    pad.append("phase_2_refund_flow", "Create() calls service.RefundService.Process (internal/service/refund.go:42)")
    pad.append("phase_2_refund_flow", "Process() wraps a DB transaction with repo.RefundRepo.Insert + ledger.Debit")
    pad.append("phase_2_refund_flow", "Validation lives in internal/validate/refund.go; amount > 0, currency in allowlist")
    print(pad.index())

    # Phase 3: pin down a bug
    print("\n--- PHASE 3: bug hunt — negative-amount slipping through ---")
    pad.append("phase_3_bug_hunt", "validate.Refund() returns nil for amount == 0 — boundary off by one")
    pad.append("phase_3_bug_hunt", "Found 1 test (refund_test.go::TestNegative) covering negative but NOT zero")
    pad.append("phase_3_bug_hunt", "ledger.Debit treats 0 as a no-op — silent acceptance compounds the bug")
    print(pad.index())

    print("\n--- recall('refund') across the whole session ---")
    for line in pad.recall("refund"):
        print(f"  {line}")

    print("\n--- recall('test') ---")
    for line in pad.recall("test"):
        print(f"  {line}")

    print(f"\nScratchpad persisted at: {pad.path}")
    print("Re-running this script will overwrite it (reset()). In a real session")
    print("the agent appends across many turns; the model only ever needs the")
    print("compact index() in the prompt, calling recall(query) on demand.")


if __name__ == "__main__":
    main()
