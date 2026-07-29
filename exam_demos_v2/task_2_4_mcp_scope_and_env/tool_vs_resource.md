# MCP: Tool vs. Resource — Decision Matrix

> **Concept.** A **tool** is an *action* the model invokes; a **resource**
> is a *content catalog* the model can read — visibility into available
> data without spending exploratory tool calls. Full definitions:
> [CONCEPTS.md#mcp-tools-vs-mcp-resources](../CONCEPTS.md#mcp-tools-vs-mcp-resources).

MCP servers can expose two kinds of capabilities. They look superficially
similar but are reached by different protocol verbs and serve different
purposes:

| | **Tool** | **Resource** |
|---|---|---|
| **Verb** | `tools/call` | `resources/list` + `resources/read` |
| **Initiated by** | The model, mid-conversation. | The host / agent, typically up front. |
| **Mental model** | "Run this function for me." | "Here's what's available — pick what you need." |
| **Has side effects?** | Often (writes, payments, network calls). | No. Read-only by contract. |
| **Returns** | An arbitrary result the model interprets. | A fixed-shape document the model can read. |
| **Cached?** | No — every call is fresh. | Yes — clients are free to cache. |

## When to pick which

### Pick a **tool** when…
- The action has side effects (`create_issue`, `post_comment`).
- Each call's input is dynamic and unpredictable (a URL, a SQL query).
- The result should be computed on the fly from arguments
  (`verify_fact(claim, source_id)`).
- You want the model to make the *decision* to invoke it.

### Pick a **resource** when…
- You're telling the agent **what exists** so it can choose.
- The data is enumerable up front (issue list, doc index, file catalog).
- You want the client to cache it instead of re-fetching every turn.
- The thing you'd otherwise build is "list everything I have" + "fetch one
  of them" — that pair is exactly what `resources/list` and
  `resources/read` give you for free.

## Worked example — issue triage

A naive design would expose two tools:

```text
list_issues()        → [{id, title, ...}, ...]
get_issue(id)        → {body, comments, ...}
```

The agent calls `list_issues()` every turn just to *see what's available*,
burning context and tokens. A better design splits them:

```text
RESOURCE  mcp__issue_catalog__issues       — the catalog (auto-loaded)
TOOL      mcp__issue_catalog__issue_get    — fetch one full issue on demand
```

Now the agent sees the catalog **once**, picks the issue it cares about,
and only pulls the body when it actually needs to read it.

`resources_demo.py` in this folder shows the pattern in code: an in-process
MCP server with `issues` as a resource and `issue_get` as a tool.

## When in doubt

- "Tell the agent what's available" → **resource**.
- "Fetch this URL on demand" → **tool**.
- "Apply this change" / "make this call" → **tool** (and probably gated
  behind `can_use_tool`).
- "Here is a stable lookup table the agent can scan" → **resource**.

The same MCP server can (and often should) expose both. They aren't
alternatives — they're complementary.
