# Plan Mode vs. Direct Execution — Decision Rubric

A single decision tree, then the criteria behind each branch.

> **What plan mode is:** a mode in which the agent researches and
> *proposes* changes without editing your source files — it can read,
> search, and run exploration commands, then presents a plan for approval
> before touching anything ([CONCEPTS.md#plan-mode](../CONCEPTS.md#plan-mode)).
> The Explore branch below is [subagent](../CONCEPTS.md#subagent) context
> isolation doing the same job for read-only discovery: the noise stays in
> the subagent's own [context window](../CONCEPTS.md#context-window), and
> only a condensed report comes back.

## The tree

```
Does the task have a known, single-file, single-step fix?
│
├─ YES → Direct execution.
│
└─ NO ─► Does it touch >3 files OR cross architectural boundaries
         (service → service, package → package, app → infra)?
         │
         ├─ NO ──► Direct execution with a brief verification step at the end.
         │
         └─ YES ► Does it have multiple valid approaches whose tradeoffs
                  the human cares about (perf vs simplicity, sync vs async,
                  one big change vs incremental)?
                  │
                  ├─ NO ──► Direct execution. The model can decide.
                  │
                  └─ YES ► PLAN MODE. Get a written plan with options,
                           review with the human, THEN execute.

Independently — does the task need verbose READ-ONLY discovery
(grep through 40 files, follow call chains, list every consumer
of an API) before any decision is reasonable?

  YES → Spawn an Explore subagent for the discovery, get back a
        condensed report, THEN decide plan vs direct on the cleaned-up
        task. Don't pollute the main session with the discovery noise.
```

## Branch criteria

### Direct execution is right when …

- The task is **scoped to one or two files**.
- The **fix is obvious** (clear stack trace, single failing test).
- There is **one reasonable approach**, not many.
- The work is **idempotent or trivially reversible** (one commit, easy
  to revert).
- The user explicitly asked for "just fix it" / "go".

### Plan mode is right when …

- The task touches **many files** (rule of thumb: > 3, certainly > 10).
- It crosses **architectural boundaries** (split a monolith into
  services, swap an ORM, replace an auth provider, change deployment
  target).
- **Multiple valid approaches exist** and their tradeoffs matter to
  the human. Plan mode surfaces them so the human picks before code
  is written.
- The change is **load-bearing** for a long-running migration —
  getting the first step wrong cascades.
- The model would otherwise **discover the task is bigger than it
  looks** halfway through, after committing.

### The Explore subagent is right when …

- The decision requires **reading a lot of code** before a plan is
  even formable (e.g., "find every place that calls this deprecated
  function").
- The discovery is **read-only and parallelizable**.
- You want the main session's context to receive a **condensed report**
  (filenames + key facts), not the raw `grep` output.

This is orthogonal to plan vs direct — Explore runs first, then you
pick plan or direct based on what it surfaced.

### Combining plan + direct + Explore

Big migrations usually want all three in sequence:

1. **Explore** — "audit every callsite of the legacy API"
   → condensed inventory.
2. **Plan mode** — "given that inventory, plan the migration in
   reversible steps with checkpoints"
   → human reviews and approves.
3. **Direct execution** — each step from the plan, one at a time,
   with verification between each.

## Signals to watch for mid-task

If you started in **direct** mode but the model:

- starts asking lots of clarifying questions about approach,
- discovers the change requires touching 10+ files,
- finds two conflicting conventions in the codebase and can't pick,

…stop and switch to plan mode. Cheaper than committing the wrong
shape.

If you started in **plan** mode but the plan is now:

- a single line ("fix the typo"),
- obvious from the conversation,

…just execute. Plan mode is overhead — don't pay it for a one-liner.
