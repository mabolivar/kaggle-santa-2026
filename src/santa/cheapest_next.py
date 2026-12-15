"""Policy v2: cheapest-next target ordering.

v1 always builds the *smallest* remaining target next. Here, every round we
price every remaining target from the current register contents and build the
cheapest one first (ties -> smaller target). Building a cheap target first
adds a new value to the register file, which often makes other targets cheap
(e.g. multiples / near neighbours of it), like growing a spanning tree.

Pricing uses one shared, small-budget Planner per round (memo shared across
targets); the chosen target is then re-planned with the full budget and the
shorter of the two plans is emitted.
"""
from __future__ import annotations

from .io import Program, Puzzle
from .solver import Machine, Planner


def tree_cost(node) -> int:
    """Instructions needed to emit `node` (shared sub-expressions counted once)."""
    seen: set[int] = set()

    def rec(n) -> int:
        if isinstance(n, int) or n[3] in seen:
            return 0
        seen.add(n[3])
        return 1 + rec(n[1]) + rec(n[2])

    return rec(node)


def solve(puzzle: Puzzle, budget: int = 1000, score_budget: int = 300, beam: int = 3) -> Program:
    m = Machine(puzzle)
    if max(puzzle.starting_values) < 2 and puzzle.value_limit >= 2:
        one = puzzle.starting_values[0]
        m.emit("+", one, one, set())

    limit = puzzle.value_limit
    while m.remaining:
        S = m.values
        pricer = Planner(S, limit, budget=score_budget, beam=beam)
        best_t, best_node, best_c = None, None, None
        for t in sorted(m.remaining):
            node = pricer.plan(t)
            c = tree_cost(node)
            if best_c is None or c < best_c:
                best_t, best_node, best_c = t, node, c
                if c <= 1:
                    break
        if best_c > 2:
            node = Planner(S, limit, budget=budget, beam=beam).plan(best_t)
            if tree_cost(node) < best_c:
                best_node = node
        m.emit_tree(best_node)
    return m.program
