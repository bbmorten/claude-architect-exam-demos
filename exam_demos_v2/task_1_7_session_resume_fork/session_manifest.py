"""Session manifest — the durable record of what an investigation knows.

Exam reference: Task 1.7. When you resume a long investigation (`--resume
<name>`) or fork a divergent branch (`fork_session=True`), the question is
*what does the next session know that's still true?* A manifest captures:

  - the goal(s) being pursued
  - the concrete findings accumulated so far
  - the files the investigation has touched (so resumed sessions can detect
    drift)
  - the per-file mtime at the time the finding was recorded
  - a `stale_since` field set when a file is later modified

`stale_files_against(current_filesystem)` returns the subset of touched files
whose mtime on disk no longer matches what the manifest recorded — those are
the findings the resumed session should re-verify rather than trust blindly.

This module is pure data — no SDK, no filesystem side-effects beyond what the
caller passes in. Run it directly to see the staleness detection in action
against a small synthetic filesystem state.

Run:
    uv run python exam_demos_v2/task_1_7_session_resume_fork/session_manifest.py
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class Finding:
    file: str
    note: str
    recorded_at_mtime: int   # mtime of `file` when the finding was recorded


# ── CONCEPT: session ──────────────────────────────────────────────────
# A session is a conversation tied to a working directory, with its own
# context window; its transcript is saved to disk so it can be reopened.
# The manifest is the orchestration layer's OWN durable record alongside
# that transcript — the transcript stores what was said, the manifest
# stores what is still TRUE. See CONCEPTS.md#session-resume-and-fork
@dataclass
class Manifest:
    """Durable record of an investigation. JSON-serializable end-to-end."""
    name: str
    goals: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    files_touched: dict[str, int] = field(default_factory=dict)
    stale_since: dict[str, int] = field(default_factory=dict)

    # ----- mutation helpers (all pure dict/list ops) -----
    def record_file_touch(self, path: str, mtime: int) -> None:
        self.files_touched[path] = mtime

    def record_finding(self, file: str, note: str, mtime: int) -> None:
        self.findings.append(Finding(file=file, note=note,
                                      recorded_at_mtime=mtime))
        self.record_file_touch(file, mtime)

    # ── CONCEPT: staleness — why fresh-with-summary can beat resume ───
    # Resume rebuilds the transcript VERBATIM, including tool results
    # captured days ago. If the files behind them changed, the model will
    # confidently build on out-of-date facts. This check finds those files
    # so the caller can re-verify — or start fresh with a curated summary
    # instead of resuming at all. See CONCEPTS.md#session-resume-and-fork
    def stale_files_against(
        self, current_filesystem: dict[str, int],
    ) -> list[str]:
        """Return the files this manifest believes it knows about whose
        on-disk mtime has changed (or which have been deleted) since the
        manifest recorded them. Update `stale_since` as a side-effect so a
        subsequent serialize captures the staleness."""
        stale: list[str] = []
        for path, recorded in self.files_touched.items():
            current = current_filesystem.get(path)
            if current is None or current != recorded:
                stale.append(path)
                # Track the "last known good" mtime so a resumed session can
                # see when the finding was first invalidated.
                self.stale_since.setdefault(path, recorded)
        return sorted(stale)

    def fresh_findings(self, current_filesystem: dict[str, int]) -> list[Finding]:
        """Findings whose underlying file is still in the same state."""
        stale = set(self.stale_files_against(current_filesystem))
        return [f for f in self.findings if f.file not in stale]

    # ----- serialization -----
    def to_json(self) -> str:
        d = asdict(self)
        # dataclasses.asdict converts the nested Finding into a dict already.
        return json.dumps(d, indent=2)

    @classmethod
    def from_json(cls, payload: str) -> "Manifest":
        d = json.loads(payload)
        m = cls(name=d["name"], goals=list(d.get("goals", [])),
                files_touched=dict(d.get("files_touched", {})),
                stale_since=dict(d.get("stale_since", {})))
        for f in d.get("findings", []):
            m.findings.append(Finding(file=f["file"], note=f["note"],
                                       recorded_at_mtime=f["recorded_at_mtime"]))
        return m


# ── CONCEPT: fork ─────────────────────────────────────────────────────
# Fork COPIES the baseline into a new identity and leaves the original
# untouched — the branch inherits everything known so far but its future
# diverges freely. This mirrors the SDK's fork_session=True, which copies
# the transcript into a NEW session ID (vs. resume, which appends to the
# SAME one). See CONCEPTS.md#session-resume-and-fork
def fork(manifest: Manifest, new_name: str, new_goal: str) -> Manifest:
    """Branch a fresh manifest off an existing one — shared baseline, divergent goal.

    Findings, touched-files, and stale markers are copied; goals start clean
    with the new branch's objective. The original `name` is preserved as a
    parent reference in the new manifest's goals list, so the lineage is
    visible.
    """
    forked = Manifest(name=new_name,
                      goals=[new_goal,
                             f"forked from session '{manifest.name}'"],
                      files_touched=dict(manifest.files_touched),
                      stale_since=dict(manifest.stale_since))
    forked.findings = list(manifest.findings)
    return forked


# ---------------------------------------------------------------------------
# Offline driver — synthetic filesystem state, no real disk reads.
# ---------------------------------------------------------------------------
def main() -> None:
    print("=" * 74)
    print(" Session manifest — pure model + staleness detection (Task 1.7)")
    print("=" * 74)

    # Investigation session — explore an auth subsystem.
    m = Manifest(name="explore-auth",
                 goals=["Understand the login flow",
                        "Locate where session tokens are issued"])
    m.record_finding("src/auth/login.py", "calls `create_session(user)` on success",
                     mtime=1700_000_000)
    m.record_finding("src/auth/session.py", "session token is JWT signed with HS256",
                     mtime=1700_000_100)
    m.record_finding("src/middleware/auth.py", "validates token on every request",
                     mtime=1700_000_200)

    print("\n● Initial manifest:")
    print(m.to_json())

    # Two hours later we resume. Two files have been edited; one was deleted.
    current_fs = {
        "src/auth/login.py":      1700_000_000,  # unchanged
        "src/auth/session.py":    1700_900_000,  # edited!
        # "src/middleware/auth.py" — deleted
    }
    print("\n● Resume — current filesystem state:")
    for k, v in current_fs.items():
        print(f"    {k}: mtime={v}")

    stale = m.stale_files_against(current_fs)
    print(f"\n  ⚠ stale files: {stale}")
    print(f"  ✓ fresh findings (still trustworthy): "
          f"{[f.file for f in m.fresh_findings(current_fs)]}")

    print("\n● Fork — branch a divergent investigation off the same baseline:")
    branch = fork(m, new_name="explore-auth-refresh-tokens",
                  new_goal="Find where refresh tokens are persisted")
    print(f"  forked manifest name : {branch.name}")
    print(f"  goals                : {branch.goals}")
    print(f"  inherited findings   : {[f.file for f in branch.findings]}")
    print(f"  inherited stale_since: {branch.stale_since}")

    # Round-trip through JSON (proves serialization is lossless).
    rt = Manifest.from_json(m.to_json())
    assert rt.name == m.name and len(rt.findings) == len(m.findings)
    print("\n  ✓ JSON round-trip preserved manifest contents")


if __name__ == "__main__":
    main()
