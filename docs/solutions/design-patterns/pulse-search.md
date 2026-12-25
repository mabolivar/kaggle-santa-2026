---
title: "How to design and validate a Pulse search"
date: 2026-12-17
category: design-patterns
module: Search and optimization
problem_type: design_pattern
component: search
severity: high
applies_when:
  - "Designing a constrained search with a finite or implicit state graph"
  - "Adding a bound, dominance rule, completion oracle or bidirectional join"
  - "Using an exact subproblem inside a heuristic solver"
tags: [pulse, branch-and-bound, resource-constrained-shortest-path, dominance, exact-search]
---

# How to design and validate a Pulse search

## When to use this pattern

Use Pulse when partial solutions admit cheap bounds or completions and the search graph is too large to construct upfront. Start by deciding which prefix information changes the legal continuations. A cheaper prefix can use too much of a resource to reach the goal.

## Agent workflow

Invoke `$pulse-search` from the repository or read the [skill instructions](../../../.agents/skills/pulse-search/SKILL.md). Try this request.

> Use $pulse-search to audit my dominance rule. Find a counterexample or prove it safe, then design a tiny exhaustive test.

The [full playbook](../../../.agents/skills/pulse-search/references/playbook.md) includes the model template, pseudocode, oracle design, bidirectional joins, worked examples and validation checklist. Copy the complete `.agents/skills/pulse-search/` directory to reuse the skill in another project.

## Lessons from Santa

- Preserve the distinction between feasibility in a relaxation and execution in the [physical verifier](../../../src/santa/verify.py). See the [project vocabulary](../../../CONCEPTS.md).
- Check whether the generator covers every obligation before tuning selection. Confirm that savings survive allocation and local search.
- Keep interrupted proofs separate from certified failures. Report the exact scope of a decision and the strongest simpler control.
