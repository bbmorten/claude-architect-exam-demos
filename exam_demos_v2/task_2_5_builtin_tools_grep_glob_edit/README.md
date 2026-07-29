# Task 2.5 — Built-in Tools: Grep, Glob, Edit (and the Read+Write fallback)

> **Task statement.** You're orienting in an unfamiliar codebase. When do
> you reach for **Glob** vs. **Grep**? And when **Edit** errors out
> because the anchor isn't unique, what's the recovery?

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[Tool](../CONCEPTS.md#tool)** — an action the model can take. `Grep`,
  `Glob`, `Read`, `Write`, `Edit`, and `Bash` are Claude Code's *built-in*
  tools; picking the right one per question is the whole skill here (Glob
  answers **path** questions, Grep answers **content** questions).
- **[Agentic loop](../CONCEPTS.md#agentic-loop)** — gather context → take
  action → verify → repeat. The exploration script is the *gather context*
  phase done incrementally: Glob to map, Read the entry point, Grep the
  symbol, Read the hits — each tool result informing the next step.
- **[`tool_use` / `tool_result`](../CONCEPTS.md#tool_use-and-tool_result-blocks)**
  — a failed tool call still returns a `tool_result`, flagged `is_error:
  true` with a message explaining what went wrong. Edit's "old_string is not
  unique" error is exactly that: the model reads it and *recovers* (expand
  the anchor, or fall back to Read+Write) instead of the task dying.
- **[Context window](../CONCEPTS.md#context-window)** — the model's finite
  working memory. Incremental exploration exists to protect it: a Grep
  `files_with_matches` summary costs a few lines, while reading every file
  "just in case" floods the window with content that never gets used.

## Exam connection

- **Task 2.5** — *select and apply the built-in tools appropriately.*
- **Exam points tested:** Glob for path questions vs. Grep for content
  questions; Read/Write vs. Edit; and the recovery when Edit refuses a
  non-unique anchor — expand the anchor with surrounding context, or
  Read the file and Write it back.
- **Anti-patterns this demo argues against:** retrying Edit with the same
  ambiguous anchor (it fails identically every time), and Grep-ing the
  whole repo to "map" it when a single Glob pattern answers the path
  question directly.

## What this demo teaches

- **Glob finds paths; Grep finds content.** Use Glob to map a repo or
  find by naming convention; use Grep to follow a symbol through the
  source. Reaching for Grep first when Glob would have answered is the
  most common waste pattern.
- **Trace from the entry point.** The exploration script in this folder
  shows the loop: Glob → Read entry → Grep symbol → Read the hits.
  Three tools, one well-defined path.
- **`Edit` refuses to operate on a non-unique anchor.** That's a feature
  — it prevents accidental multi-site rewrites. The recovery is either
  (a) expand the anchor with surrounding context so it becomes unique,
  or (b) `Read` the file, modify in memory, `Write` it back.

## Files

| File | What it shows |
|---|---|
| [fixture_repo/](fixture_repo/) | A tiny synthetic codebase (5 .py files) — `app.py` entry point, `services/{auth,billing,notifications}.py`, `utils/{logging,config}.py`. Plain text, committed. Realistic-looking imports + log calls. |
| [exploration_script.md](exploration_script.md) | A narrative walkthrough: every Bash / Glob / Grep invocation, what each finds, and a cheat sheet for which tool to reach for. |
| [edit_fallback.py](edit_fallback.py) | **Offline.** Simulates an `Edit` call that fails on a non-unique anchor (`log.info` appears 3 times), then shows two recoveries: (1) `Read` + `Write`, (2) re-issuing `Edit` with a uniquer surrounding-context anchor. **No API key needed.** |

## Run

```bash
# Offline — the Edit-fails → Read+Write recovery simulation.
uv run python exam_demos_v2/task_2_5_builtin_tools_grep_glob_edit/edit_fallback.py

# Hand-walk the exploration script:
cat exam_demos_v2/task_2_5_builtin_tools_grep_glob_edit/exploration_script.md
```

## Cheat sheet

| You need to know… | Reach for | Why |
|---|---|---|
| Does a file with this name exist? | **Glob** | Path question — Glob's whole job. |
| Which files mention this symbol? | **Grep** (`output_mode=files_with_matches`) | Content question, file-level summary. |
| What lines mention this symbol? | **Grep** (`output_mode=content -n`) | Content question, line-level. |
| The contents of one file I already know | **Read** | Direct lookup. |
| Change a single, unambiguous line | **Edit** | One-shot, no fallback needed. |
| Change something that appears multiple times | **Read** → **Write** | Edit will refuse — and should. |
| Anything involving pipes / `grep -c` / git | **Bash** | Escape hatch for ad-hoc shell work. |

## Anti-pattern contrast

- Using **Grep** to map the repo first — you get a wall of every line
  matching `def` instead of a clean path tree. Use Glob.
- Using **Glob** to find every callsite of a function — you have to read
  each candidate file. Use Grep.
- Retrying **Edit** with the same non-unique anchor — it will fail
  identically every time. The fix is to either expand the anchor or
  switch to Read+Write.
- Using **Edit** in a loop to do a "global substitution" — the uniqueness
  check exists precisely to make that path impossible.
