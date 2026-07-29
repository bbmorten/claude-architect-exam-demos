# Claude Code in CI/CD

*(Task 3.6 — exam Q10)* A self-contained demo of running Claude
Code as a non-interactive PR reviewer in GitHub Actions. Covers the
`-p` flag (the Q10 "the workflow hangs" trap), `--output-format json`,
`--json-schema` enforcement, and session-context isolation (the
"don't let the generator review itself" trap).

The core teaching: a CI reviewer is **a separate session from the
generator**, **always non-interactive**, and **its output is structured
JSON the next step can parse without LLM intervention**. Anything that
violates those three rules either hangs the workflow or produces
findings the bot can't act on.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Non-interactive mode (`-p` / `--print`)](../CONCEPTS.md#non-interactive-mode)** —
  runs Claude Code on a single prompt and exits, without a conversational
  session. This is how you run it in CI/scripts; without it the CLI waits
  on stdin and the job hangs until the workflow timeout.
- **[Structured output (JSON schema)](../CONCEPTS.md#structured-output-tool-use--json-schema)** —
  `--output-format json` + `--json-schema` make the output machine-
  parseable and shape-enforced. Remember the split: a schema eliminates
  *syntax* errors (the JSON always parses), not *semantic* ones — which is
  why `post_comments.py` still validates values.
- **[Session, resume, and fork](../CONCEPTS.md#session-resume-and-fork)** —
  a session is a conversation with its own context window, saved to disk.
  The reviewer must run in a **fresh** session (`--no-resume`): resuming
  the generator's session would carry its rationale into the review.
- **[Message Batches API](../CONCEPTS.md#message-batches-api)** — the
  right lane for latency-tolerant *bulk* review (nightly, >20 files) at
  50% cost; `-p` stays the per-PR fast path a developer waits on.

## Exam connection

- **Task 3.6** — *integrate Claude Code into CI/CD pipelines.*
- **Maps to sample question Q10** — a CI job that "hangs waiting for
  interactive input" is fixed with `-p`. The distractors (a
  `CLAUDE_HEADLESS` env var, a `--batch` flag) don't exist.
- **Anti-pattern this demo argues against:** letting the session that
  generated the code also review it (self-review confirmation bias), and
  grep/sed-parsing prose output instead of demanding schema-enforced
  JSON.

## Files

| File | What it shows |
|---|---|
| [.github/workflows/claude-review.yml](.github/workflows/claude-review.yml) | A realistic Actions workflow. Diffs the PR, invokes `claude -p ... --output-format json --json-schema ./schema.json`, pipes the JSON to `post_comments.py`. Uses `--no-resume` so the reviewer never inherits state from the generator's session. |
| [schema.json](schema.json) | JSON schema for inline PR comment findings: `file`, `line`, `severity` ∈ {blocker/major/nit}, `issue`, optional `suggested_fix`, `detected_pattern`, `confidence`. |
| [post_comments.py](post_comments.py) | Offline driver. Reads findings JSON, validates against the schema shape, formats each as an inline PR comment, and **prints the `gh api` calls** that would post them. With `--execute` it would actually call them; default mode is dry-run so no GH token is needed. **Pure Python — no API key.** |
| [findings.json](findings.json) | Sample input matching the schema — what Claude would produce when reviewing a PR with one blocker, two majors, and a nit. |

## Run

```bash
# Default: read findings.json, dry-run print the gh calls
uv run python exam_demos_v2/task_3_6_claude_code_in_ci/post_comments.py

# Custom file + PR + SHA
uv run python exam_demos_v2/task_3_6_claude_code_in_ci/post_comments.py \
    --findings exam_demos_v2/task_3_6_claude_code_in_ci/findings.json \
    --pr 42 --sha abc1234

# From stdin (the pattern used in the workflow)
cat exam_demos_v2/task_3_6_claude_code_in_ci/findings.json | \
    uv run python exam_demos_v2/task_3_6_claude_code_in_ci/post_comments.py
```

## The four flags that make CI reviewer behave

| Flag | What it does | What breaks without it |
|---|---|---|
| `-p` (or `--print`) | Non-interactive: run the prompt, print the answer, exit. | **Q10 hang.** Without `-p`, Claude Code waits for stdin. The workflow times out at 15 minutes. |
| `--output-format json` | Emit machine-readable output instead of human-readable text. | `post_comments.py` would have to parse prose. Brittle, lossy. |
| `--json-schema ./schema.json` | Reject any output that doesn't match the schema. The CLI returns non-zero if Claude tries to emit a free-form blob. | Findings drift over time — `severity` becomes a string the next step doesn't recognize, `line` shows up as a string instead of an int, optional fields rot. |
| `--no-resume` | Force a fresh session, ignore any cached session file. | **Self-review: the reviewer inherits the generator's reasoning.** Code that was just generated gets reviewed by an instance with sunk-cost reasoning attached. |

## Session-context isolation — the self-review trap

A code generator that just wrote a function holds **its rationale** in
context: "I picked this approach because X, ruled out Y because Z".
If the SAME session then reviews the function, that rationale acts as
a thumb on the scale — issues that contradict the prior reasoning get
discounted, issues that match get amplified.

The fix is structural: the CI reviewer is a **fresh process** with no
session state. `--no-resume` is the flag. In the workflow above, the
reviewer doesn't even see the prompt that produced the code — it sees
only the diff and the CLAUDE.md checklist.

This is the same principle as `multi_pass_review/` (Task 4.6) — an
independent reviewer is structurally more honest than self-review.

## The schema is part of the contract

`schema.json` documents what a finding looks like — and `--json-schema`
makes the CLI enforce it. That matters because:

- **The next step** (`post_comments.py`) can assume `line` is an int,
  `severity` is one of three known values, and `file` is non-empty.
  No defensive parsing.
- **Findings stay greppable over time.** A year later, when someone
  adds a `false_positive_review` lane that filters by `detected_pattern`,
  every prior finding has that field if it was set.
- **Schema changes are visible.** Adding a new severity is a schema PR,
  not a silent change in prose.

## Incremental review across pushes

For long-running PRs, the workflow can attach **prior findings as
context** to subsequent runs:

```bash
# Pseudocode: pass yesterday's findings.json as additional context
claude -p "Review the diff against the checklist. Skip findings already
           addressed (see prior_findings.json). Re-flag findings whose
           file/line is unchanged." \
       --append-prior prior_findings.json \
       --output-format json --json-schema schema.json
```

That keeps the reviewer from re-flagging the same nit ten times across
ten pushes — without giving the reviewer a multi-turn conversation
window.

## Anti-pattern contrast

| Anti-pattern | What goes wrong |
|---|---|
| No `-p` flag | Q10: workflow hangs at stdin. Times out after 15 min. The failure mode looks like an infrastructure problem; it's a flag problem. |
| Reviewer uses the same session as the generator | Confirmation bias. The reviewer rationalizes choices the generator made. |
| `--output-format text`, then `grep`/`sed` to extract findings | Brittle. Any phrasing change in the model output breaks the pipeline. Use `json` + schema. |
| Posting findings inline as one giant PR comment | Reviewers can't reply per finding, can't resolve them piecewise, can't filter by severity. Use inline comments with `gh api .../pulls/{n}/comments`. |
| Passing PR title / body directly in `run:` blocks | Workflow injection vector. Always go through `env:` vars (the workflow does). |
| Storing the schema inline in the workflow YAML | Schema drift between repos. Keep it next to the prompt as a checked-in file. |
| Pre-merge bulk reviews under `claude -p ...` for 100 files | Each invocation is a fresh model call; bulk runs blow the budget. Use the Batch API (Task 4.5) for >20 files; keep `-p` for the per-PR fast path. |
