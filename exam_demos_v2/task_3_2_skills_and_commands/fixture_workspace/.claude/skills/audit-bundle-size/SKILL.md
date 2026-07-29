---
name: audit-bundle-size
# ── CONCEPT: description = the trigger ──
# Until the model decides to use a skill, it sees ONLY the name and this
# description — the body below stays out of context. So the description
# is written like a trigger query ("Use when …"); a vague one ("audits
# things") means a skill that never fires. See CONCEPTS.md#skill
description: |
  Audit the production JavaScript bundle for unexpected growth.
  Use when a PR touches anything imported into the web entry point,
  when CI reports a bundle-size regression, or when the user asks
  "what's making the bundle bigger?".
# ── CONCEPT: context: fork ──
# Run the skill in an ISOLATED context window: build noise and stats JSON
# stay in the fork; only the final summary returns to the parent. This is
# the skill-level equivalent of subagent context isolation.
# See CONCEPTS.md#skill and CONCEPTS.md#subagent
context: fork
argument-hint: "[--diff-against=<git-ref>]"
# ── CONCEPT: allowed-tools = the skill's blast radius ──
# A whitelist, not a suggestion: `Bash(pnpm build:*)` can run the build
# and nothing else — no arbitrary shell. A skill with no allowed-tools
# has full agent capability, defeating the safety win.
allowed-tools:
  - Bash(pnpm build:*)
  - Bash(node ./eval.py:*)
  - Read
  - Grep
  - Glob
---

# audit-bundle-size

<!-- ── CONCEPT: skill body loads on demand ──
Everything below this line enters context ONLY once the skill fires —
unlike CLAUDE.md, which is loaded every session. That is why a
multi-step, sometimes-relevant procedure belongs in a skill.
See CONCEPTS.md#skill -->

Run a focused bundle-size audit in an isolated context, then return a
concise report to the parent. Use `context: fork` because:

- the audit produces a lot of intermediate output (stats JSON, source
  maps, dependency graphs) the parent does NOT need to retain,
- only the **conclusions** ("which packages grew by how much, and why")
  are useful upstream.

## When to invoke

- A PR touches anything in `packages/web/` that is imported by
  `app/layout.tsx` or `app/page.tsx`.
- CI posts a bundle-size regression > 5 KB gzipped.
- The user asks an open-ended bundle question.

Do NOT invoke for unrelated PRs — the build is slow.

## Steps

1. Run `pnpm build:web --stats` to produce `dist/stats.json`.
2. Run `node ./eval.py --diff-against=<ref>` to compare with the base
   ref's stats (cached in `.bundle-stats/`).
3. Summarize the top 5 packages by size delta. For each:
   - name + size before / after / delta (KB gzipped)
   - the import chain that pulls it in (file path + line)
   - a one-line suggestion (dynamic import, lighter alternative, etc.)
4. Return ONLY the summary table + suggestions to the parent.

## Output

Return exactly this shape — nothing else — so the parent can paste it
into a PR comment without editing:

```
Bundle audit vs <base-ref>:

Total gzipped: <before> KB → <after> KB (Δ <delta>)

Top contributors:
| Package | Before | After | Δ    | Pulled in by |
|---------|--------|-------|------|--------------|
| <name>  | <kb>   | <kb>  | <kb> | <file:line>  |
...

Suggestions:
- <one-liner per actionable item>
```
