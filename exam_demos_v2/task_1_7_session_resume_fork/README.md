# Session Resume + Fork — Investigation Continuity

*(Task 1.7)* When a long-running investigation spans work sessions (or you
want to pursue divergent strategies from a shared baseline), the SDK gives
you two primitives:

- `ClaudeAgentOptions(resume="<session-id>")` — rebuild the prior transcript
  so the model has its own reasoning available without you re-pasting it.
- `ClaudeAgentOptions(resume=..., fork_session=True)` — branch off the
  baseline without touching the parent session.

The orchestration layer's job is to decide whether to trust prior findings
on resume. A small **manifest** persisted alongside the session captures
goals + findings + files-touched + per-file mtime so the resumed session
can detect *staleness* before reusing prior conclusions.

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Session](../CONCEPTS.md#session-resume-and-fork)** — a conversation
  tied to a working directory, with its own context window; its transcript
  is saved to disk. A stable `session_id` is what makes it reopenable.
- **[Resume](../CONCEPTS.md#session-resume-and-fork)** — reopens an
  existing session under the **same** ID and appends new messages. The SDK
  rebuilds the prior transcript verbatim, so the model has its own earlier
  reasoning without you re-pasting it.
- **[Fork](../CONCEPTS.md#session-resume-and-fork)** —
  `resume=... , fork_session=True` **copies** the history into a **new**
  session ID, leaving the original untouched — divergent strategies each
  get their own branch and cannot contaminate each other.
- **Fresh-with-summary beats stale-resume** (see
  [Session, resume, and fork](../CONCEPTS.md#session-resume-and-fork)) —
  when prior tool results are *stale* (files changed since they were
  captured), starting a fresh session with an injected curated summary is
  more reliable than resuming with out-of-date results. The manifest's
  staleness check is how the orchestration layer makes that call.

## Exam connection

- **Task 1.7** — *manage session state, resumption, and forking.*
- **Anti-patterns this demo argues against:** (a) blindly trusting a resumed
  transcript whose underlying files have changed — the model can't know a
  cached tool result went stale; (b) pursuing two divergent strategies in
  one resumed session instead of forking a branch per strategy.

## Files

| File | What it shows |
|---|---|
| [session_manifest.py](session_manifest.py) | **Pure data model.** `Manifest` (goals, findings, files_touched, stale_since), `stale_files_against(current_fs)`, `fork(manifest, new_name, new_goal)` for the branch operation, plus JSON round-trip. Runs offline. |
| [resume_demo.py](resume_demo.py) | **Live SDK.** `session_id=...` then resume via `resume=...`. Before continuing, runs the manifest's staleness check against the current filesystem. |
| [fork_demo.py](fork_demo.py) | **Live SDK.** A baseline session, then two `fork_session=True` branches pursuing divergent strategies in parallel. |

## Run

```bash
# Offline — manifest data model + staleness detection.
uv run python exam_demos_v2/task_1_7_session_resume_fork/session_manifest.py

# Live — resume a named session (needs ANTHROPIC_API_KEY).
uv run python exam_demos_v2/task_1_7_session_resume_fork/resume_demo.py

# Live — fork two divergent strategies off a baseline.
uv run python exam_demos_v2/task_1_7_session_resume_fork/fork_demo.py
```

## The decision: resume vs. fresh-with-summary

Resuming is cheap when prior tool results are still **valid**. It becomes a
liability when those results are **stale** — the resumed session will treat
the cached transcript as authoritative even when the file on disk has
changed underneath it. The manifest's `stale_files_against(current_fs)` is
the gate:

| Stale set | What to do |
|---|---|
| empty | Resume — trust the prior findings. |
| small / well-scoped | Resume but tell the model which findings to re-verify. |
| large / cross-cutting | Start fresh; pass only a curated 1-paragraph summary. The cost of re-establishing context beats the cost of the model trusting stale findings. |

## The fork pattern

Fork when you have a high-context baseline (the investigation has already
discovered the relevant files / conventions / constraints) and want to
explore divergent strategies WITHOUT them contaminating each other. Both
branches start from the same point but evolve independently — neither branch
can pollute the other's transcript.

`fork_demo.py` does this with two strategies (polling vs event-driven) for
restructuring a Postgres connection pool. The manifest layer mirrors this
with `fork(manifest, ...)`, which copies findings into the branch without
binding the two going forward.

## Anti-pattern contrast

**Trusting a resumed session blindly.** Two days later you `--resume
explore-auth`, ask for a follow-up, and the model confidently builds on a
finding that referenced `src/auth/session.py` — but a teammate rewrote that
file yesterday. The agent doesn't know, because the SDK rebuilds the
transcript verbatim. The manifest's staleness check is the safeguard.

**Resuming when you should have forked.** Pursuing two strategies in the same
session means the agent's reasoning about strategy B is contaminated by its
reasoning about strategy A. Each strategy needs its own branch from the
baseline; `fork_session=True` gives you that.
