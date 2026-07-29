# Fundamentals Primer — CCAF Foundations

*A study companion for `exam_demos_v2`. Read this first, then read the code.*

This file defines the **fundamental concepts** the Claude Certified Architect
— Foundations exam is built on. Every demo in `exam_demos_v2/` assumes you
understand the terms here, and every demo README links back to the relevant
entries. If a demo shows you code about a *turn*, a *stop reason*, or a *tool
result*, this is where you learn what those words actually mean.

> **How to use this file.** Skim the "Reading map" below to find the concepts
> for the demo you're studying. Read the definition, read *why it matters for
> the exam*, then open the demo code — the code is annotated to point back at
> these entries.

**Sources.** Definitions are grounded in the official Claude Code documentation
(the docs *glossary*, *How Claude Code works*, and the *Agent SDK — agent loop*
page) and the Claude API reference. Where the exam guide's wording differs
slightly from the current product wording, both are noted.

---

## Reading map — which concepts each domain needs

| Domain | Core concepts to know first |
|---|---|
| **1 — Agentic Architecture** | [turn](#turn), [message](#message-user--assistant), [agentic loop](#agentic-loop), [stop_reason](#stop_reason), [tool_use / tool_result](#tool_use-and-tool_result-blocks), [subagent](#subagent), [Task tool](#the-task-tool-and-context-isolation), [hook](#hook), [session / resume / fork](#session-resume-and-fork) |
| **2 — Tool Design & MCP** | [tool](#tool), [tool description](#tool-description), [MCP](#mcp-model-context-protocol), [MCP resource](#mcp-tools-vs-mcp-resources), [isError](#structured-tool-errors-and-iserror), [tool_choice](#tool_choice) |
| **3 — Claude Code Config** | [CLAUDE.md hierarchy](#claudemd-and-the-configuration-hierarchy), [.claude/rules](#path-scoped-rules), [skill](#skill), [command](#command-slash-command), [plan mode](#plan-mode), [non-interactive mode](#non-interactive-mode) |
| **4 — Prompt Eng. & Output** | [few-shot](#few-shot-prompting), [structured output](#structured-output-tool-use--json-schema), [JSON schema](#structured-output-tool-use--json-schema), [tool_choice](#tool_choice), [Message Batches](#message-batches-api) |
| **5 — Context & Reliability** | [context window](#context-window), [lost in the middle](#lost-in-the-middle), [compaction](#compaction), [escalation / handoff](#escalation-and-handoff), [provenance](#provenance) |

---

## Domain 1 — Agentic Architecture & Orchestration

### Turn

**A turn is one complete response from Claude within a session.** It begins when
a message is sent to the model and ends when the model finishes responding —
*with any number of tool calls in between*.

In the Agent SDK's words: "A turn is one round trip inside the loop: Claude
produces output that includes tool calls, the harness executes those tools, and
the results feed back to Claude automatically. This happens without yielding
control back to your code. Turns continue until Claude produces output with no
tool calls, at which point the loop ends."

So a turn is **not** the same as a single API request. A four-turn session to
"fix the failing tests" might look like:

1. **Turn 1** — Claude calls `Bash` to run the tests (sees 3 failures).
2. **Turn 2** — Claude calls `Read` on the source + test files.
3. **Turn 3** — Claude calls `Edit` to fix, then `Bash` to re-run (all pass).
4. **Final turn** — Claude responds with text and *no tool calls*: "Fixed it."

Three turns used tools; the last was text-only.

**Why it matters for the exam.** Whenever a question talks about "the agent
decides what to do next," "parallel `Task` calls in a single turn," or "spawning
subagents in one assistant response," it is reasoning about what happens *inside
one turn*. Emitting several tool calls in **one** assistant turn is what makes
them run concurrently (see [Task tool](#the-task-tool-and-context-isolation)).

### Message (user / assistant)

The conversation is a list of **messages**, each with a `role`. Your requests
are `user` messages; the model's responses are `assistant` messages. The API is
**stateless** — you resend the full message history on every request; the model
does not remember anything you don't send.

A message's `content` is a list of **content blocks**. Text is a `text` block; a
request to call a tool is a `tool_use` block; the result you send back is a
`tool_result` block (inside a `user` message). This block structure is the
mechanical heart of the [agentic loop](#agentic-loop).

**Why it matters.** "Subagents do not inherit the parent's context" (exam Task
1.3) is a direct consequence: a subagent is a *separate* message list. If you
want it to know something, you must put that something into *its* prompt.

### Agentic loop

**The cycle Claude works through for every task: gather context → take action →
verify results → repeat until done.** Each tool use returns information that
informs the next step. The loop is powered by two things: a **model** that
reasons and **tools** that act.

The control-flow version (raw API), which Task 1.1 tests directly:

```text
send messages → inspect response.stop_reason
    ├─ "tool_use"  → run the tools, append tool_result blocks, loop again
    └─ "end_turn"  → done, return the text
```

The loop **terminates on `stop_reason`, not on a keyword in the text and not on
an iteration counter.** The iteration cap is a *safety valve* against a runaway
loop, never the primary exit.

**Why it matters.** Task 1.1's anti-patterns are: (a) parsing the assistant's
prose for "DONE", and (b) using a fixed iteration cap as the primary stop
condition. Both are wrong because the API already tells you when to stop via
`stop_reason`.

### `stop_reason`

Every API response carries a `stop_reason` explaining **why the model stopped
generating**. The values you must know:

| `stop_reason` | Meaning | What the loop should do |
|---|---|---|
| `end_turn` | Claude finished naturally | Return the text — task step complete |
| `tool_use` | Claude wants to call one or more tools | Execute them, append `tool_result`s, loop |
| `max_tokens` | Hit the `max_tokens` output cap | Surface it; raise the cap or stream — don't blindly loop |
| `pause_turn` | A long-running server tool paused | Re-send the conversation unchanged to resume |
| `refusal` | The model declined for safety reasons | Surface it; check `stop_details`. Do **not** retry the same prompt |
| `stop_sequence` | Hit a custom stop sequence | Return |

**Why it matters.** This table *is* Task 1.1. A correct loop switches on
`stop_reason` and handles each case; it never infers completion from the text.

### `tool_use` and `tool_result` blocks

When the model wants to act, its `assistant` message contains one or more
`tool_use` blocks — each with a unique `id`, a tool `name`, and an `input`
object. You:

1. Append the assistant message (with its `tool_use` blocks) to the history.
2. Execute each tool.
3. Send back a **`user`** message whose content is a list of `tool_result`
   blocks. Each `tool_result` carries the matching `tool_use_id` and the result.

**Failures use the same channel.** When a tool fails, you still return a
`tool_result` — with **`is_error: true`** and a message explaining what went
wrong. You never drop the block or throw the error away; that is how the model
*learns* the call failed and can recover.

**Parallel tool calls go in one message.** If the model emits several `tool_use`
blocks in one turn, execute them and return *all* their `tool_result` blocks in
a **single** `user` message. Splitting them across messages quietly teaches the
model to stop making parallel calls.

**Why it matters.** Tasks 1.1, 1.4, 2.2, and 5.3 all depend on this contract:
the `tool_use_id` must match, errors ride back as `is_error: true`, and a valid
*empty* result (a successful query with no matches) is different from a failure.

### Subagent

**A subagent is a specialized assistant that runs in its own context window,
with a custom system prompt, specific tool access, and independent
permissions.** It works on one delegated task and returns a **summary** to the
main conversation.

Two properties are load-bearing for the exam:

- **Context isolation.** A subagent starts with a *fresh* context window. It
  does **not** see the parent's conversation history. This is a feature: heavy,
  verbose exploration stays out of the main context. It is also a trap: the
  subagent only knows what its prompt tells it.
- **Tool restriction is the security boundary.** A subagent's `tools` list is
  what it is *allowed* to touch. A read-only investigator gets `Read`/`Grep`/
  `Glob` and literally cannot write files.

**Why it matters.** Task 1.2 (coordinator + subagents), 1.3 (context passing),
2.3 (scoped tools per agent), and 5.3 (error propagation) all turn on these two
properties. The Q7 "creative industries" trap is a *decomposition* failure: the
coordinator gave its subagents too narrow a slice of the topic.

### The `Task` tool and context isolation

Subagents are spawned via the built-in **`Task`** tool. Two facts the exam
tests:

- A coordinator's `allowedTools` **must include `"Task"`** or it cannot delegate
  at all.
- Emitting **multiple `Task` tool calls in a single assistant turn** dispatches
  those subagents **concurrently**. Spreading them across separate turns runs
  them one at a time. (This is the [turn](#turn) concept doing real work.)

**Why it matters.** Task 1.3's "parallel fan-out" and the coordinator patterns
in Task 1.2 depend on both facts.

### Hook

**A hook is a user-defined handler that runs automatically at a fixed point in
the lifecycle** — before a tool runs (`PreToolUse`), after a tool result comes
back (`PostToolUse`), at session start, at the end of a turn, and so on.

The defining property: **hooks are deterministic.** They fire at fixed lifecycle
points *regardless of what the model decides*. That is the whole point — you use
a hook when you need a **guarantee**, not a probability.

Two hook shapes appear on the exam:

- **`PostToolUse` normalization** — intercept a tool *result* and transform it
  (e.g. convert Unix timestamps and numeric status codes into a common format)
  *before the model sees it*.
- **Outgoing-call interception** — block or redirect a tool *call* that violates
  a policy (e.g. a refund over \$500 → route to human escalation).

**Why it matters.** Task 1.5 and Q1's "verification before refund" both hinge on
one idea: **when compliance must be guaranteed, use a deterministic hook or
prerequisite gate — not a prompt instruction.** A prompt is probabilistic; a
hook is not. (The Agent SDK's `can_use_tool` callback is the interception
mechanism the demos use.)

### Session, resume, and fork

A **session** is a conversation tied to a working directory, with its own
context window; its transcript is saved to disk. Two operations matter:

- **Resume** (`--resume <name>` / `--continue`) reopens an existing session
  under the **same** ID and appends new messages to it.
- **Fork** (`--fork-session` / `fork_session`) **copies** the history into a
  **new** session ID, leaving the original untouched — so you can explore
  divergent approaches from a shared baseline.

The subtle exam point: when prior tool results are **stale** (files changed
since they were captured), starting fresh with an injected **summary** is more
reliable than resuming with out-of-date results.

**Why it matters.** Task 1.7 tests resume vs. fork and the "fresh-with-summary
beats stale-resume" judgment call.

---

## Domain 2 — Tool Design & MCP Integration

### Tool

**A tool is an action the model can take** — read a file, run a command, call an
API. Without tools the model can only produce text; with tools it can *act*.
Each tool is defined by a `name`, a `description`, and an `input_schema` (JSON
Schema). Each tool use returns a result that feeds the next step of the
[agentic loop](#agentic-loop).

### Tool description

**The description is the primary mechanism the model uses to choose a tool.** It
is not documentation for humans — it is the selection signal for the model.
Minimal descriptions ("Retrieves customer information" / "Retrieves order
details") give the model nothing to disambiguate near-identical tools, so it
misroutes.

A good description states **what the tool does, its input formats, example
queries, edge cases, and — critically — *when to use it versus a similar tool*.**
On recent models, being prescriptive about the trigger condition ("Call this
when the user asks about an order by number") measurably improves selection.

**Why it matters.** Task 2.1 and Q2 are exactly this: the *first, highest-
leverage* fix for misrouting between similar tools is to **rewrite the
descriptions**, not to add a routing layer or consolidate the tools.

### MCP (Model Context Protocol)

**MCP is an open standard for connecting an AI agent to external tools and data
sources.** An **MCP server** exposes capabilities (GitHub, Jira, a database, a
Postgres admin surface) that the agent can use. Servers are configured in
`.mcp.json` (project scope, shared via version control) or user config (personal
scope). Tool names follow the convention **`mcp__<server>__<tool>`**.

Environment-variable expansion in `.mcp.json` (e.g. `${GITHUB_TOKEN}`) lets a
team share a server config **without committing the secret**.

**Why it matters.** Task 2.4 tests project-vs-user scope, env-var expansion, and
"tools from all configured servers are available simultaneously."

### MCP tools vs. MCP resources

An MCP server can expose two different things:

- **Tools** — *actions* the model invokes (query the DB, create an issue).
- **Resources** — *content catalogs* the model can read (an issue catalog, a
  docs hierarchy, a schema). A resource gives the agent visibility into
  available data **without** spending exploratory tool calls to discover it.

**Why it matters.** Task 2.4 asks you to choose resources (catalogs) over tools
(actions) when the goal is "let the agent see what's available."

### Structured tool errors and `isError`

MCP tools report failure with an **`isError`** flag (the API-level equivalent is
`is_error: true` on a `tool_result`). But a boolean isn't enough for good
recovery. A well-designed error returns **structured metadata**:

- `errorCategory` ∈ *transient* (timeout, unavailable) / *validation* (bad
  input) / *business* (policy violation) / *permission* (access denied).
- `isRetryable` — whether retrying could possibly help.
- a human-readable `description`, an optional `retryAfterMs`, and a
  `remediation` hint.

Two distinctions the exam stresses:

- **Retryable vs. non-retryable.** Structured metadata prevents wasted retries
  (retrying a *validation* error never helps).
- **Access failure vs. valid empty result.** "The query succeeded and found
  nothing" is a **success**, not an error. Conflating them makes the agent
  retry or escalate when there was nothing wrong.

**Why it matters.** Task 2.2 (and its cross-cutting use in 5.3) is this error
contract. A generic "Operation failed" strips the agent of the information it
needs to recover well.

### `tool_choice`

`tool_choice` controls **whether and which** tool the model may call on a
request:

| Value | Behavior |
|---|---|
| `{"type": "auto"}` | *(default)* Model decides whether to use a tool or answer in text |
| `{"type": "any"}` | Model **must** call some tool (its choice which) |
| `{"type": "tool", "name": "..."}` | Model **must** call this specific named tool |
| `{"type": "none"}` | Model may not call any tool |

**Why it matters.** Task 2.3 and 4.3 use these: `"any"` guarantees a tool call
(so you get structured output rather than prose); forced `{"type":"tool"}` runs
a specific extraction *first*, before enrichment steps.

---

## Domain 3 — Claude Code Configuration & Workflows

### CLAUDE.md and the configuration hierarchy

**CLAUDE.md is a markdown file of persistent instructions**, loaded at the start
of every session (as a user message after the system prompt). It holds project
conventions, architecture notes, and "always do X" rules. There are three
scopes, and **all discovered files are concatenated** (broadest → most specific)
rather than overriding each other:

- **User** — `~/.claude/CLAUDE.md`. Applies only to *you*; **not** shared with
  teammates via version control.
- **Project** — `./CLAUDE.md` or `./.claude/CLAUDE.md`. Checked in, shared.
- **Directory** — a `CLAUDE.md` in a subdirectory; loads for files under it.

`@import` pulls in external files to keep CLAUDE.md modular.

**Why it matters.** Q4-style diagnosis (Task 3.1): "a new teammate doesn't see
the team rules" → because the rules are in *user* scope, which isn't shared.
The fix is to move them to *project* scope.

### Path-scoped rules

**`.claude/rules/*.md`** files load alongside CLAUDE.md, and can carry YAML
frontmatter with a **`paths:` glob** (e.g. `paths: ["**/*.test.tsx"]`). A
path-scoped rule loads **only when the model touches a matching file** — keeping
context lean until the rule is relevant.

**Why it matters.** Q6 (Task 3.3): for a convention that applies to files
*spread across the codebase by type* (all test files), a glob-scoped rule beats
per-directory CLAUDE.md files, which are bound to a single directory.

### Skill

**A skill is a `SKILL.md` file — instructions, knowledge, or a workflow — that
the agent loads on demand** when relevant (or that you invoke with `/name`).
Unlike CLAUDE.md (always loaded), a skill's *body* only enters context when it's
used. Frontmatter options the exam names:

- **`context: fork`** — run the skill in an **isolated subagent context**, so
  its verbose output doesn't pollute the main conversation.
- **`allowed-tools`** — restrict what the skill may do.
- **`argument-hint`** — prompt for required parameters.

Skills are the recommended successor to custom slash commands.

**Why it matters.** Task 3.2 contrasts skills (on-demand, task-specific) with
CLAUDE.md (always-loaded, universal), and tests `context: fork` for isolating
verbose analysis.

### Command (slash command)

A **command** is a reusable instruction invoked by typing `/name`. Project-scoped
commands live in **`.claude/commands/`** (shared via version control); personal
ones in `~/.claude/commands/`.

**Why it matters.** Q4: a team `/review` command that "every developer gets when
they clone the repo" belongs in the project's `.claude/commands/` — not user
scope, not CLAUDE.md, not a made-up config key.

### Plan mode

**Plan mode is a mode in which the agent researches and *proposes* changes
without editing your source files.** It can read, search, and run exploration
commands, then presents a plan for approval before touching anything.

**Why it matters.** Q5 (Task 3.4): a monolith→microservices restructure — large
scale, architectural decisions, multiple valid approaches — is the textbook case
for plan mode. A single-file, well-scoped change is the case for direct
execution.

### Non-interactive mode

**`-p` (or `--print`) runs Claude Code on a single prompt and exits, without a
conversational session.** This is how you run it in CI/scripts. Pair it with
`--output-format json` and `--json-schema` to get machine-parseable structured
output (e.g. inline PR comments).

**Why it matters.** Q10 (Task 3.6): a CI job that "hangs waiting for interactive
input" is fixed with `-p`. The distractors (a `CLAUDE_HEADLESS` env var, a
`--batch` flag) don't exist.

---

## Domain 4 — Prompt Engineering & Structured Output

### Few-shot prompting

**Few-shot prompting means giving the model a handful (typically 2–4) of
concrete input→output examples** instead of relying on prose instructions alone.
Examples communicate format and judgment more reliably than description, and —
crucially — showing the *reasoning for an ambiguous case* teaches the model to
generalize to novel patterns rather than memorizing your specific cases.

**Why it matters.** Task 4.2: when detailed instructions still produce
inconsistent output, few-shot examples are the highest-leverage fix. They also
reduce hallucination on varied document formats.

### Structured output (tool use + JSON schema)

The most reliable way to get schema-valid structured output is **tool use with a
JSON schema** (either `strict: true` on a tool, or `output_config.format` with a
`json_schema`). This **eliminates JSON *syntax* errors** — the output is
guaranteed parseable.

The distinction the exam hammers: **a schema eliminates syntax errors but not
*semantic* errors.** The JSON will parse, but line items might not sum to the
total, or a value might land in the wrong field. Schema design also matters:

- **Nullable / optional fields** let the model say "not present" instead of
  **fabricating** a value to satisfy a required field.
- An **enum with an `"other"` + detail** field keeps categories extensible.

**Why it matters.** Task 4.3 (schema design) and 4.4 (validation catches the
*semantic* errors the schema can't). This is the "syntax vs. semantics" split.

### Message Batches API

**The Message Batches API processes many requests asynchronously at 50% of
standard cost, with up to a 24-hour processing window and no latency SLA** (most
finish within an hour). Key facts:

- Each request carries a **`custom_id`**; results come back in **any order**, so
  you **key results by `custom_id`, never by position**.
- **No multi-turn tool calling** within a batch request — it can't execute a
  tool mid-request and continue.
- **Appropriate** for latency-tolerant bulk work (overnight reports, nightly
  test generation). **Inappropriate** for blocking, interactive flows (a
  pre-merge check a developer waits on).
- On failure, resubmit **only** the failed requests (identified by `custom_id`),
  with fixes (e.g. chunk an oversized document).

**Why it matters.** Q11 (Task 4.5): match the API to the workload's latency
needs — batch for overnight, synchronous for blocking pre-merge checks.

---

## Domain 5 — Context Management & Reliability

### Context window

**The context window is the model's working memory for a session** — it holds
the conversation history, file contents, tool outputs, CLAUDE.md, loaded skills,
and system instructions. It is finite. As you work it fills up, and eventually
older content must be summarized or cleared.

A key insight for reliability: **tool outputs consume context disproportionately
to their relevance** (a 40-field order record when only 5 fields matter).
Trimming verbose tool outputs to the relevant fields is a primary lever.

**Why it matters.** Task 5.1 and 5.4 are about spending this finite budget well:
trim tool outputs, keep a persistent "case facts" block, delegate verbose
exploration to subagents whose context is separate.

### Lost in the middle

**Models reliably use information at the *beginning* and *end* of a long input,
but may overlook content buried in the *middle*.** So *position* matters:
put the key findings and case facts at the top (or bottom), not buried in a long
middle section.

**Why it matters.** Task 5.1: ordering aggregated inputs so critical information
sits where the model actually attends to it.

### Compaction

**Compaction is automatic summarization of the conversation when the context
window approaches its limit.** Older tool outputs are cleared first, then the
conversation is summarized. The risk: naive summarization **loses precise
numerics, dates, and stated expectations**. Mitigations: keep transactional
facts in a persistent block that survives summarization, and put durable rules
in CLAUDE.md (which reloads from disk after compaction).

**Why it matters.** Task 5.1's "progressive-summarization risk" and 5.4's
`/compact` guidance.

### Escalation and handoff

**Escalation is handing a case to a human when the agent shouldn't decide
alone.** The exam's calibration points:

- **Escalate** on an explicit customer request for a human, a policy gap
  (the policy is silent on the case), or an inability to make progress.
- **Do not** escalate based on sentiment or a self-reported confidence score —
  both are unreliable proxies for actual case complexity.
- On **multiple matches**, ask for a disambiguating identifier — don't guess.

A **handoff** carries a **tight structured payload** — customer ID, root cause,
the financial values involved, recommended action — **not** the raw chat
transcript, because the human lacks the conversation context and needs the
decision-relevant facts.

**Why it matters.** Task 1.4 (handoff payload), 5.2 (escalation calibration,
Q3's 55%→80% first-contact resolution).

### Provenance

**Provenance is the mapping from each claim back to its source** — the URL /
document, the relevant excerpt, and the **date**. In multi-source synthesis,
attribution is lost during summarization unless each claim carries its source
with it. Two rules:

- On **conflicting** statistics from credible sources, **annotate the conflict
  with both values and both sources** — don't silently pick one.
- Include **publication/collection dates** so a *temporal* difference (2023 data
  vs. 2024 data) isn't misread as a *contradiction*.

**Why it matters.** Task 5.6 (provenance + conflict), and 5.3's coverage
annotations (marking which parts of a synthesis are well-supported vs. gaps).

---

## The five recurring anti-patterns (exam-wide)

Almost every "which change is *most* effective" question rewards the same
instinct — **use the deterministic / proportionate / root-cause fix**, not the
elaborate one:

1. **Prompt instruction where a guarantee is needed.** For compliance (verify
   before refund, block refunds > \$500), use a [hook](#hook) or prerequisite
   gate, not "please always…". (Q1)
2. **Text-sniffing or iteration caps to end a loop.** Use
   [`stop_reason`](#stop_reason). (Task 1.1)
3. **Over-engineering the first fix.** A routing classifier or a self-reported
   confidence score when rewriting a [tool description](#tool-description) or
   adding [explicit criteria](#few-shot-prompting) would fix the root cause.
   (Q2, Q3)
4. **Generic errors that hide context.** A structured
   [`isError`](#structured-tool-errors-and-iserror) with a category and
   retryability beats "Operation failed." (Q8, Task 2.2)
5. **Batch for blocking work / real-time for overnight work.** Match the
   [API](#message-batches-api) to the latency need. (Q11)
