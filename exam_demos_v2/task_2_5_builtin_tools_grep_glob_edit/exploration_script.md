# Codebase Exploration — Grep vs. Glob vs. Read (walkthrough)

This walkthrough uses the `fixture_repo/` in this folder as a stand-in for
a real codebase. The point is to teach **which built-in tool to reach for**
when you're orienting in an unfamiliar repo.

> Run these from the demo folder:
>
> ```bash
> cd exam_demos_v2/task_2_5_builtin_tools_grep_glob_edit
> ```

## TL;DR — the rule

- **Glob** finds **paths**. *"Where is the test file for billing?"*
- **Grep** finds **contents**. *"Who calls `charge_card`?"*
- **Read** opens **one file** by path you already know.
- **Bash** is the **escape hatch** when you need pipes / counts / git.

> **Concept.** Each step below is one iteration of the
> [agentic loop](../CONCEPTS.md#agentic-loop)'s *gather context* phase: a
> [tool](../CONCEPTS.md#tool) call whose result informs the next call.
> Exploring incrementally — summaries first, full files only when needed —
> is what keeps the [context window](../CONCEPTS.md#context-window) lean.

Reach for Glob *before* Grep when you know the file naming convention —
it's cheaper and answers the question directly. Reach for Grep when you
need a function or symbol that could live anywhere.

## Step 1 — Map the repo with Glob

You don't know the layout yet. Glob is the right first move:

```bash
# Every Python file under the fixture.
ls -1 fixture_repo/**/*.py 2>/dev/null
```

Expected output (in real Claude Code: the Glob tool returns this):

```
fixture_repo/app.py
fixture_repo/services/auth.py
fixture_repo/services/billing.py
fixture_repo/services/notifications.py
fixture_repo/utils/config.py
fixture_repo/utils/logging.py
```

That single pattern is enough to see the shape of the project. **You did
not need Grep.** Glob is the right tool when the answer is a list of paths.

## Step 2 — Find the entry point

```bash
grep -ln "handle_purchase" fixture_repo
```

Real Claude Code would run the Grep tool with `pattern="handle_purchase"`,
`output_mode="files_with_matches"`. Either way, the answer is a single
file: `fixture_repo/app.py`. That's our root.

## Step 3 — Trace from the entry point

Open `app.py` (the `Read` tool). The interesting line is:

```python
from services.billing import charge_card
```

To trace what else uses `charge_card`, we want **content**, so Grep:

```bash
grep -rn "charge_card" fixture_repo
```

You'll see:
- `app.py:11`  — the import.
- `app.py:25`  — the call site inside `handle_purchase`.
- `services/billing.py:12` — the definition.

That's the call graph for `charge_card` in three results.

## Step 4 — Find every place that logs

A common follow-on: *"What's the logging convention here?"* Use Grep with
a multiline pattern (or just a substring):

```bash
grep -rn "get_logger(__name__)" fixture_repo
```

Five hits — every module wires `log = get_logger(__name__)`. You now know
the convention without reading every file.

## Step 5 — When Glob is wrong

If you want to find every function in the repo, `glob '**/*.py'` and then
reading each file is wasteful. Grep with a pattern (`^def `) is the right
tool — content, not paths:

```bash
grep -rn "^def " fixture_repo
```

## Step 6 — When Grep is wrong

If you want all test files for a service, the answer is a *path pattern*:

```bash
ls -1 fixture_repo/**/test_*.py 2>/dev/null
# or, in Claude Code:  glob "**/test_*.py"
```

Grep would force the LLM to scan every file's content for `def test_` —
slower and noisier.

## The Edit / Read+Write distinction

`Edit` requires the old-string anchor to be **unique** in the file. When
the anchor isn't unique, Edit fails — the recovery is `Read` (to see the
full text and decide which match you wanted) + `Write` (to rewrite the
file deterministically). See [edit_fallback.py](edit_fallback.py) for a
worked simulation.

## Cheat sheet

| You need to know… | Tool |
|---|---|
| Does a file with this name exist? | **Glob** |
| Which files mention this symbol? | **Grep** (`output_mode=files_with_matches`) |
| What lines mention this symbol? | **Grep** (`output_mode=content -n`) |
| The contents of one file I already know | **Read** |
| Change a single, unambiguous line | **Edit** |
| Change something that appears multiple times | **Read** → **Write** |
| Anything involving pipes, `grep -c`, `find -newer`, git | **Bash** |
