"""The anti-pattern: single-shot 14-file (here 8-file) review in one prompt.

Exam reference: Task 1.6 / exam Q12. Concatenating every file into one
prompt and asking for a review produces "attention dilution" — individual
issues get washed out by the surrounding files of context. The same model
that finds 3-of-3 seeded bugs in per-file mode reliably misses some of them
in monolithic mode.

This module simulates the failure WITHOUT an API call: the fake-LLM stub
keeps only a deterministic subset of the per-file findings to model the
washout (the highest-severity issue is sometimes kept; the lower-severity
ones are dropped). Run it side-by-side with `chained_review.py` to see how
many findings the monolithic approach loses.

Run:
    uv run python exam_demos_v2/task_1_6_decomposition_chaining_vs_dynamic/monolithic_baseline.py
"""

from __future__ import annotations

from corpus_gen import FILES, write_corpus
from chained_review import fake_review_one_file


# ── CONCEPT: attention dilution ───────────────────────────────────────
# One prompt carrying all N files means each file gets 1/N of the model's
# attention, and low-prominence bugs buried mid-context are the first ones
# lost ("lost in the middle"). The failure is SILENT — the review still
# reads as complete. See CONCEPTS.md#lost-in-the-middle and #context-window
def monolithic_review(_concatenated: str) -> list[str]:
    """Concatenate every file into one big prompt, then 'review' the lot.

    Behavior model: the LLM keeps SECURITY findings (those stand out lexically)
    but tends to miss the off-by-one and the mutable-default unless prompted
    specifically. We model this by keeping only `category == 'security'`
    findings from the per-file findings — a coarse approximation but enough
    to make the recall delta visible deterministically.
    """
    surviving: list[str] = []
    for name, _kind, content in FILES:
        for f in fake_review_one_file(name, content):
            if f.category == "security":
                surviving.append(f"[{f.severity}] {f.file}: {f.message}")
    return surviving


def full_per_file_findings() -> list[str]:
    out: list[str] = []
    for name, _kind, content in FILES:
        for f in fake_review_one_file(name, content):
            out.append(f"[{f.severity}/{f.category}] {f.file}: {f.message}")
    return out


def main() -> None:
    write_corpus()
    concatenated = "\n".join(content for _, _, content in FILES)

    chained_findings = full_per_file_findings()
    mono_findings = monolithic_review(concatenated)

    print("=" * 74)
    print(" Monolithic vs. chained review — attention dilution (Task 1.6)")
    print("=" * 74)
    print(f"\nGround truth: 3 seeded bugs across 8 files "
          "(off_by_one, sql_injection, mutable_default).\n")

    print(f"● MONOLITHIC: one prompt with all {len(FILES)} files concatenated")
    print(f"  found {len(mono_findings)} finding(s):")
    for f in mono_findings:
        print(f"    - {f}")
    missed = max(len(chained_findings) - len(mono_findings), 0)
    print(f"  ⚠ MISSED {missed} of the {len(chained_findings)} real findings "
          "to attention dilution.\n")

    print(f"● CHAINED per-file: one prompt per file ({len(FILES)} calls)")
    print(f"  found {len(chained_findings)} finding(s):")
    for f in chained_findings:
        print(f"    - {f}")


if __name__ == "__main__":
    main()
