# Task 2.4 — MCP Scope and Environment

> **Task statement.** A team wants to share an MCP server across every
> developer's Claude Code session, and one developer also wants a personal
> experimental MCP. Where does each config live? How are tokens passed in
> safely? When should the server expose a **resource** instead of a
> **tool**?

## Concepts in this demo

Read [CONCEPTS.md](../CONCEPTS.md) for the full primer. This demo uses:

- **[MCP (Model Context Protocol)](../CONCEPTS.md#mcp-model-context-protocol)**
  — an open standard for connecting an AI agent to external tools and data
  sources. An **MCP server** exposes capabilities the agent can use; tools
  from all configured servers are available simultaneously.
- **Project vs. user scope** — servers are configured in `.mcp.json`
  (project scope, shared via version control) or user config (personal
  scope). Team-shared servers belong in the project file; personal
  experiments stay in user scope. See
  [CONCEPTS.md](../CONCEPTS.md#mcp-model-context-protocol).
- **Env-var expansion** — `${GITHUB_TOKEN}`-style expansion in `.mcp.json`
  lets a team share a server config **without committing the secret**; each
  developer's shell supplies their own token at startup.
- **[MCP tools vs. MCP resources](../CONCEPTS.md#mcp-tools-vs-mcp-resources)**
  — a server can expose **tools** (*actions* the model invokes) and
  **resources** (*content catalogs* the model can read). A resource gives
  the agent visibility into available data **without** spending exploratory
  tool calls to discover it.
- **Tool naming** — MCP tool names follow the convention
  **`mcp__<server>__<tool>`** (e.g. `mcp__issue_catalog__issue_get`), so
  the server a tool came from is always unambiguous in `allowed_tools`
  lists and permission rules.

## Exam connection

- **Task 2.4** — *integrate MCP servers at the right scope, pass secrets
  safely, and choose tools vs. resources.*
- **Exam points tested:** project-vs-user scope ("the whole team needs it" →
  committed `.mcp.json`; "one developer's experiment" → user scope),
  `${ENV_VAR}` expansion for tokens, and choosing a **resource** (catalog)
  over a **tool** (action) when the goal is "let the agent see what's
  available."
- **Anti-patterns this demo argues against:** inlining a token in a
  committed `.mcp.json` (it ships to every contributor and lands in git
  history), and exposing the catalog as a tool the agent must call every
  turn just to remember what exists.

## What this demo teaches

- **Project scope** (`.mcp.json` at the repo root) is for servers the
  **whole team** needs — the org's shared GitHub MCP, the internal docs
  server, anything checked into version control alongside the source.
- **User scope** (`~/.claude.json`) is for **personal** servers — your
  experimental MCP, a hobby project, anything you don't want forced on
  everyone else who opens the repo.
- **Secrets never go inline.** Both scopes use `${ENV_VAR}` expansion so
  the same committed file works with every developer's personal token.
- **Resources vs. tools:**
  - A **resource** lists what's available (`resources/list`) and serves
    static read-only content (`resources/read`). Cacheable.
  - A **tool** runs a function (`tools/call`). Often has side effects;
    every call is fresh.
  - "Tell the agent what's available" → resource. "Fetch this URL on
    demand" → tool. See [tool_vs_resource.md](tool_vs_resource.md).

## Files

| File | What it shows |
|---|---|
| [mcp_json_examples/project.mcp.json](mcp_json_examples/project.mcp.json) | Committed-to-VCS project config. Includes the `${GITHUB_TOKEN}` env-var expansion pattern and three example servers (GitHub, an HTTP docs MCP, a local stdio server). |
| [mcp_json_examples/user.claude.json](mcp_json_examples/user.claude.json) | Personal user-level config. Two example servers — a personal-notes wrapper and an experimental RAG server — that **should not** be in the project file. |
| [tool_vs_resource.md](tool_vs_resource.md) | Decision matrix: tool vs. resource, with worked-example for an issue-triage scenario. |
| [resources_demo.py](resources_demo.py) | **Offline + live.** In-process MCP server that exposes both a `list_issues` catalog and an `issue_get` tool. Offline mode prints exactly what the server WOULD expose. Live mode (`--live`) runs the SDK end-to-end. |

## Run

```bash
# Offline — preview the catalog + tool without spinning up the SDK.
uv run python exam_demos_v2/task_2_4_mcp_scope_and_env/resources_demo.py

# Live — Claude triages issues by reading the catalog and pulling one body.
uv run python exam_demos_v2/task_2_4_mcp_scope_and_env/resources_demo.py --live
```

## Project vs. user scope

| | Project (`.mcp.json` at repo root) | User (`~/.claude.json`) |
|---|---|---|
| Audience | The whole team | Just you |
| Lives in version control? | **Yes** — committed | **No** — kept local |
| Best for | Shared GitHub/docs/internal MCPs | Experimental / personal MCPs |
| Tokens | `${ENV_VAR}` expansion only | `${ENV_VAR}` expansion only |
| Collisions | Wins inside the project | Falls back outside any project |

## Resource vs. tool — quick rules

| Situation | Pick |
|---|---|
| "Here are 20 issues, pick one" | resource (`issues`) |
| "Open this one issue's body" | tool (`issue_get(id)`) |
| "Run a SQL query I give you" | tool |
| "Here is the schema of every table" | resource |
| "Create a new ticket" | tool (with side effects — usually behind `can_use_tool`) |

## Anti-pattern contrast

- **Inlining a token** in `.mcp.json` instead of using `${GITHUB_TOKEN}` —
  the token ships to every contributor and lands in git history.
- **Putting an experimental server in the project file** — every teammate
  has to install / debug something only one person uses.
- **Exposing the catalog as a tool** (`list_issues()`) — the agent has to
  call it on every turn just to remember what's available, instead of the
  client caching the resource once.
- **Building a custom GitHub MCP** when the community one already exists —
  prefer community servers over custom rebuilds.
