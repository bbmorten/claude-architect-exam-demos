# Claude Certified Architect — Foundations: Task Demos (v2, teaching edition)

One self-contained **teaching** demo per task statement in the CCAF Foundations
exam guide — **30 demos across 5 domains**. This is the study-oriented v2 of
the original `exam_demos/` set: the same working code, re-annotated so a
student learns the **fundamental concepts** by reading it.

> **Start here → [CONCEPTS.md](CONCEPTS.md).** It's the fundamentals primer:
> what a *turn* is, `stop_reason`, tool results, subagents, hooks, MCP, sessions,
> `tool_choice`, JSON-schema output, Message Batches, context windows, and more —
> each with "why it matters for the exam." Every demo links back into it.

## What v2 adds over v1

The v1 demos assume you already know the vocabulary. v2 does not. Each demo now
teaches the fundamentals it exercises, three ways:

1. **[CONCEPTS.md](CONCEPTS.md)** — a single authoritative primer (grounded in
   the Claude Code docs + Claude API reference) that defines every core term the
   exam is built on, with a per-domain reading map.
2. **In-code concept annotations** — wherever the code first touches a
   fundamental, a greppable `# ── CONCEPT: <name> ──` block explains *the
   concept* (not just the line) and links to the primer. There are ~150 of them.
   Find them with: `grep -rn "── CONCEPT:" exam_demos_v2/`.
3. **Two new README sections per demo** — **"Concepts in this demo"** (a short
   glossary of the fundamentals it uses) and **"Exam connection"** (task ID,
   the sample question it maps to, and the anti-pattern it argues against).

Everything else is unchanged from v1: same pure-core / offline-driver / live-demo
structure, same working code, same behavior. The offline drivers still run with
**no `ANTHROPIC_API_KEY`** and no network.

## How to study a demo

1. Read the demo's `README.md` — the **Concepts in this demo** section tells you
   which fundamentals to learn first.
2. Read those entries in [CONCEPTS.md](CONCEPTS.md).
3. Read the code top-to-bottom, following the `── CONCEPT:` annotations.
4. Run the offline driver and watch the pattern behave.
5. Read the **Exam connection** section to lock in the exam framing.

```bash
# from the repository root
uv run python exam_demos_v2/<task-folder>/<driver>.py
```

See [PLAN.md](PLAN.md) for how v2 was built and the design template every demo
follows.

---

## Domain 1 — Agentic Architecture & Orchestration (27%)

| Task | Scenario | Demo | Offline driver |
|---|---|---|---|
| **1.1** Agentic loop lifecycle | Customer Support — returns + refunds | [task_1_1_agentic_loop_lifecycle/](task_1_1_agentic_loop_lifecycle/) | `tools.py`, `anti_patterns.py` |
| **1.2** Coordinator + subagents | Multi-Agent Research — "creative industries" (the Q7 narrow-decomposition trap) | [task_1_2_coordinator_subagent_research/](task_1_2_coordinator_subagent_research/) | `offline_topology.py` |
| **1.3** Subagent context & parallel fan-out | Multi-Agent Research — preserving citations through prompts; parallel `Task` calls in one turn | [task_1_3_subagent_context_passing/](task_1_3_subagent_context_passing/) | `context_passing.py` |
| **1.4** Prereq gate + structured handoff | Customer Support — `process_refund` blocked until `get_customer` verified (exam Q1) | [task_1_4_prereq_gate_handoff/](task_1_4_prereq_gate_handoff/) | `prereq_gate.py` |
| **1.5** Hooks: normalize + intercept | Customer Support — heterogeneous tool formats; `> $500` compliance gate | [task_1_5_hooks_normalize_intercept/](task_1_5_hooks_normalize_intercept/) | `normalize_hook.py`, `compliance_hook.py` |
| **1.6** Chaining vs. dynamic decomposition | CI/CD code review — 14-file PR attention dilution (exam Q12) | [task_1_6_decomposition_chaining_vs_dynamic/](task_1_6_decomposition_chaining_vs_dynamic/) | `chained_review.py`, `monolithic_baseline.py` |
| **1.7** Session resume + fork | Developer Productivity — named sessions, divergent branches | [task_1_7_session_resume_fork/](task_1_7_session_resume_fork/) | `session_manifest.py` |

## Domain 2 — Tool Design & MCP Integration (18%)

| Task | Scenario | Demo | Offline driver |
|---|---|---|---|
| **2.1** Tool description disambiguation | Customer Support — `get_customer` vs. `lookup_order` (exam Q2) | [task_2_1_tool_description_disambiguation/](task_2_1_tool_description_disambiguation/) | `eval.py` |
| **2.2** Structured error responses | Order fulfillment — four categories, four recovery strategies | [task_2_2_structured_errors/](task_2_2_structured_errors/) → [../structured_errors_demo/](../structured_errors_demo/) | `../structured_errors_demo/recovery.py` |
| **2.3** Tool distribution + `tool_choice` | Multi-Agent Research — scoped `verify_fact` for synthesis (exam Q9) | [task_2_3_tool_distribution_and_choice/](task_2_3_tool_distribution_and_choice/) | `tool_inventory.py`, `tool_choice_modes.py` |
| **2.4** MCP server scope + resources | Developer Productivity — `.mcp.json` env-var expansion, resources vs. tools | [task_2_4_mcp_scope_and_env/](task_2_4_mcp_scope_and_env/) | `resources_demo.py` (offline mode) |
| **2.5** Built-in tools: Grep / Glob / Edit | Developer Productivity — incremental exploration; Edit→Read+Write fallback | [task_2_5_builtin_tools_grep_glob_edit/](task_2_5_builtin_tools_grep_glob_edit/) | `edit_fallback.py` |

## Domain 3 — Claude Code Configuration & Workflows (20%)

| Task | Scenario | Demo | Offline driver |
|---|---|---|---|
| **3.1** CLAUDE.md hierarchy | Code Generation — diagnosing user-vs-project-vs-directory scope | [task_3_1_claude_md_hierarchy/](task_3_1_claude_md_hierarchy/) | `diagnose.py <path>` |
| **3.2** Skills + slash commands | Code Generation — `/review` + `context: fork` skill | [task_3_2_skills_and_commands/](task_3_2_skills_and_commands/) | _(config walk-through, no driver)_ |
| **3.3** Path-specific rules | Code Generation — test conventions across the codebase (exam Q6) | [task_3_3_path_specific_rules/](task_3_3_path_specific_rules/) | `match_simulator.py` |
| **3.4** Plan mode vs. direct | Code Generation — monolith→microservices (exam Q5) | [task_3_4_plan_mode_vs_direct/](task_3_4_plan_mode_vs_direct/) | _(rubric + scenarios)_ |
| **3.5** Iterative refinement | Code Generation — examples / test-driven / interview / batch | [task_3_5_iterative_refinement/](task_3_5_iterative_refinement/) | `eval_harness.py` |
| **3.6** Claude Code in CI | CI/CD — `-p`, `--output-format json`, `--json-schema` (exam Q10) | [task_3_6_claude_code_in_ci/](task_3_6_claude_code_in_ci/) | `post_comments.py` |

## Domain 4 — Prompt Engineering & Structured Output (20%)

| Task | Scenario | Demo | Offline driver |
|---|---|---|---|
| **4.1** Explicit criteria vs. vague | CI/CD review — reducing false positives | [task_4_1_explicit_criteria_vs_vague/](task_4_1_explicit_criteria_vs_vague/) | `eval.py` |
| **4.2** Few-shot prompting | Structured Extraction — varied document formats | [task_4_2_few_shot_examples/](task_4_2_few_shot_examples/) | `eval.py` |
| **4.3** Tool use + JSON schemas | Structured Extraction — invoices; nullable, enum + "other" | [task_4_3_tool_use_structured_output/](task_4_3_tool_use_structured_output/) | `offline_schema_demo.py` |
| **4.4** Validation + retry loop | Structured Extraction — line items sum, semantic validators | [task_4_4_validation_retry_loop/](task_4_4_validation_retry_loop/) | `offline_demo.py` |
| **4.5** Message Batches strategy | Structured Extraction — overnight bulk (exam Q11) | [task_4_5_batch_api_strategy/](task_4_5_batch_api_strategy/) | `handle_failures.py`, `sla_calculator.py` |
| **4.6** Multi-instance + multi-pass review | CI/CD — independent reviewer; per-file + integration (exam Q12) | [task_4_6_multi_instance_multi_pass_review/](task_4_6_multi_instance_multi_pass_review/) → [../multi_pass_review/](../multi_pass_review/) | `OFFLINE=1 independent_reviewer.py` |

## Domain 5 — Context Management & Reliability (15%)

| Task | Scenario | Demo | Offline driver |
|---|---|---|---|
| **5.1** Context preservation | Customer Support — case-facts block, trim tool outputs, position effects | [task_5_1_context_preservation/](task_5_1_context_preservation/) | `case_facts.py`, `trim_tool_output.py` |
| **5.2** Escalation calibration | Customer Support — 55%→80% FCR (exam Q3) | [task_5_2_escalation_calibration/](task_5_2_escalation_calibration/) | `escalation_policy.py` |
| **5.3** Multi-agent error propagation | Multi-Agent Research — search timeout (exam Q8); coverage annotations | [task_5_3_error_propagation_multiagent/](task_5_3_error_propagation_multiagent/) | `propagation.py`, `synthesis_coverage.py` |
| **5.4** Large-codebase context | Developer Productivity — scratchpads, manifests, Explore delegation | [task_5_4_large_codebase_context_management/](task_5_4_large_codebase_context_management/) | `scratchpad.py`, `manifest.py`, `delegation_pattern.py` |
| **5.5** Human review + confidence | Structured Extraction — segmented accuracy, stratified sampling | [task_5_5_human_review_confidence/](task_5_5_human_review_confidence/) | `confidence_eval.py`, `stratified_sampler.py`, `routing.py` |
| **5.6** Provenance + conflict synthesis | Multi-Agent Research — claim-source mapping, temporal vs. conflict | [task_5_6_provenance_and_conflict/](task_5_6_provenance_and_conflict/) | `synthesizer.py`, `report_render.py` |

---

## Mapping to the six exam scenarios

| Scenario | Tasks demonstrating it |
|---|---|
| **1. Customer Support Resolution** | 1.1, 1.4, 1.5, 2.1, 5.1, 5.2 |
| **2. Code Generation with Claude Code** | 3.1, 3.2, 3.3, 3.4, 3.5 |
| **3. Multi-Agent Research** | 1.2, 1.3, 2.3, 5.3, 5.6 |
| **4. Developer Productivity** | 1.7, 2.4, 2.5, 5.4 |
| **5. CI/CD with Claude Code** | 1.6, 3.6, 4.1, 4.6 |
| **6. Structured Data Extraction** | 4.2, 4.3, 4.4, 4.5, 5.5 |
| **(cross-cutting)** | 2.2 — the error contract used across all agentic scenarios |

## The five recurring anti-patterns

Most "which change is *most* effective" exam questions reward the same instinct
— the deterministic / proportionate / root-cause fix. They're collected at the
end of [CONCEPTS.md](CONCEPTS.md#the-five-recurring-anti-patterns-exam-wide):
prompt-instruction-where-a-guarantee-is-needed, text-sniffing/iteration-caps to
end a loop, over-engineering the first fix, generic errors that hide context,
and batch-vs-real-time mismatch.

## Running a demo

Every offline driver runs from the repo root with no API key:

```bash
# from the repository root
uv run python exam_demos_v2/task_<D>_<T>_<slug>/<driver>.py
```

Every live demo additionally needs `ANTHROPIC_API_KEY` in `.env` and the global
`@anthropic-ai/claude-code` CLI (see the [repository README](../README.md) for setup).
Live-demo model strings are unchanged from v1 (Sonnet / Opus) — v2 changed the
teaching, not the runtime.
