# Multi-Pass Code Review — Attention Dilution

> **Question.** A developer wants to minimize 'attention dilution' in a multi-file code review. Which architecture is most effective?
>
> **Answer.** A **multi-pass review**: per-file local analysis passes followed by a cross-file integration pass. Splitting the task prevents the model from being overwhelmed by too many files at once, improving accuracy.

This demo runs that architecture against a synthetic corpus and compares it side-by-side with the naive "stuff every file into one prompt" baseline.

## What the demo does

1. **Generate** a 50-file synthetic Python corpus. 15 files are randomly seeded with realistic, locally-detectable bugs from 10 templates (mutable default arg, bare `except`, resource leak, hardcoded secret, SQL injection, `is` vs `==` on strings, builtin shadowing, missing `await`, off-by-one, `assert` for runtime validation). The other 35 are clean.
2. **Run architecture A — one-shot big prompt.** Concatenate all 50 files into one Opus call. Ask the model to list every bug it finds.
3. **Run architecture B — multi-pass (recommended).** For each file, run an independent focused Sonnet review in parallel (bounded by a semaphore at 10 concurrent). Then run one Opus integration pass over the per-file findings to produce a cross-file synthesis.
4. **Score** both against ground truth. Report precision, recall, missed bugs, and false alarms.

## Files

| File | What it does |
| --- | --- |
| [code_generator.py](code_generator.py) | Writes 50 files into `corpus/`, 15 with seeded bugs from 10 templates. Returns a manifest with ground truth. Deterministic via a fixed seed. |
| [reviewer.py](reviewer.py) | Runs **both** architectures against the same corpus and scores them against ground truth. Prints the integration-pass synthesis at the end. |

## Run

```bash
uv run python multi_pass_review/reviewer.py
```

`ANTHROPIC_API_KEY` is loaded from the project's `.env`.

## What the architecture actually looks like

```text
                                ┌────────────────────────────────┐
                                │ ground truth: 15 of 50 buggy   │
                                └────────────────────────────────┘

  Architecture A (baseline):       ┌─ one prompt with all 50 files ─┐
                                   │      → single Opus call         │  ← attention
                                   └────────────┬───────────────────┘    dilution
                                                ▼                        risk
                                       findings (one list)

  Architecture B (recommended):
                                   ┌─ file 1 ─┐  ┌─ file 2 ─┐  …  ┌─ file 50 ─┐
                                   │ Sonnet   │  │ Sonnet   │  …  │ Sonnet     │   per-file
                                   │ review   │  │ review   │  …  │ review     │   local pass
                                   └────┬─────┘  └────┬─────┘     └─────┬──────┘   (parallel)
                                        │             │                  │
                                        └─────┬───────┴─────────┬────────┘
                                              ▼                 ▼
                                   ┌────────────────────────────────┐
                                   │ structured findings            │
                                   └────────────────┬───────────────┘
                                                    ▼
                                   ┌────────────────────────────────┐
                                   │ Opus integration pass          │   cross-file
                                   │ (cluster patterns, prioritize) │   synthesis
                                   └────────────────────────────────┘
```

The two non-obvious load-bearing details:

1. **Per-file pass returns structured findings**, not prose. `{file, has_issue, issue_kind, summary}` — one JSON per file. The integration pass operates on this structured payload, not on the raw code, so it can't drift into re-reviewing the files itself.
2. **Concurrency is bounded** with `asyncio.Semaphore(CONCURRENCY)` so 50 simultaneous Sonnet requests don't hit the rate-limit ceiling.

## What we actually observed

A representative run on this 50-file corpus:

| Architecture | TP / FP | FN / TN | Precision | Recall | Elapsed |
| --- | --- | --- | --- | --- | --- |
| [A] one-shot, Opus 4.7 | 15 / 0 | 0 / 35 | 1.00 | 1.00 | ~9 s |
| [B] multi-pass, Sonnet 4.6 per-file + Opus 4.7 integration | 15 / 0 | 0 / 35 | 1.00 | 1.00 | ~25 s |

Both architectures got everything right at this scale. **This is honest reporting** — at 50 small files (~6 KB total) Opus 4.7 has more than enough attention to keep all 50 in working memory and find every bug, so the one-shot baseline is not a straw man here.

The attention-dilution problem the question describes is real, but it kicks in at much larger scales (hundreds or thousands of files, megabytes of code) and at lower model tiers. The multi-pass architecture is the **right design for any non-trivial corpus** because:

- **It scales.** Per-file calls fan out across files trivially; one-shot does not — eventually you blow the context window, and well before that the dilution effect makes the model overlook bugs in files that fall in "the middle" of the prompt.
- **Cost scales linearly, not quadratically.** Each per-file review pays for one file's tokens. Re-running one file (because the code changed) is one call, not 50.
- **The findings are structured.** You can incrementally update them, store them, diff them turn-over-turn, and feed them to downstream tooling. A blob of prose from one-shot is much harder to act on.
- **The integration pass becomes a different job.** Once findings are structured, the cross-file pass is a synthesis-and-prioritization task (~250-word summary) rather than a code-review task. It's faster, cheaper, and easier to constrain.

## What the integration pass produced

Verbatim from a representative run (clustering and prioritization across the 15 per-file findings):

```text
Recurring Patterns
  Off-by-one (`range(1, n)` for inclusive sum)    3 files
  Hardcoded API key                                3 files
  `assert` for runtime validation (withdrawals)   2 files
  SQL injection via string interpolation          2 files
  Bare `except:`                                  2 files
  Shadowing built-in `list`                       2 files
  Resource leak (unclosed file)                   1 file

Highest-Priority Issues
  1. SQL injection — directly exploitable
  2. Hardcoded secrets — rotate keys, audit VCS history
  3. `assert` guarding financial withdrawals — silently bypassed under `python -O`
```

That clustering ("3 files all have the same off-by-one — likely copy-paste") is the **value the integration pass adds over the per-file pass alone**. The per-file pass can't see across files; the integration pass can. Even when the per-file pass is perfect on its own corpus, the integration pass turns 15 disconnected findings into 7 actionable patterns.

## One real prompt-engineering lesson from building this

The first version of the per-file prompt produced 11 false positives on clean files — precision dropped to 0.58 even though recall was perfect. The Sonnet reviewer, given only one file with no context, **invented hypothetical issues** ("this URL doesn't sanitize `uid` for path traversal"). The integration pass then **hallucinated cluster patterns** on top of those false positives ("missing balance check on 4 files" — those files weren't even financial code).

The fix was to enumerate explicitly in the per-file system prompt: *here is what counts as a real defect; here is what does not; when in doubt, say `has_issue: false`*. The relevant section in [reviewer.py](reviewer.py) (`PER_FILE_SYSTEM`) is worth reading alongside this README.

This is the same lesson as the [agentic_loop_demo/](../agentic_loop_demo/) anti-pattern #5 ("structured errors, not silent suppression"), one layer up: **when the per-file pass over-flags, the integration pass amplifies the noise.** Garbage in, more garbage out. Tighten the per-file pass before relying on the integration pass.

## Related demos in this repo

- [`parallel_research_demo/`](../parallel_research_demo/) — same fan-out shape, different domain (independent research topics instead of files). Demonstrates both the Claude Agent SDK coordinator pattern and the explicit `asyncio.gather` pattern.
- [`agentic_loop_demo/`](../agentic_loop_demo/) — raw Anthropic SDK loop fundamentals (`stop_reason`, role alternation, structured error context). The reviewer here uses the same SDK shape.
