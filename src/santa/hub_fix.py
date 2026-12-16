"""Lever 2 (cheap variant): re-root an over-built prefix / hub and rebuild the rest.

v16 programs often build a large shared "hub" (a basis of small values and products) before
the first target. `value_lns` cannot remove it: every hub value has several users.

`construct(puzzle, base)` builds a new lineage greedily, cheapest target first, from the starts:
at each step every remaining target t is priced two ways,
  * planner: tree cost of `solver.Planner(avail).plan(t)` (mixed-radix search from the values
    built so far), and
  * base cone: number of values of t's cone in the base program that are not yet built,
and the cheapest (target, recipe) is appended. The first step is a short chain to the cheapest
target from the starts (the base cones all contain the hub), later steps reuse base values
where that is cheaper. The result is a valid program, usually longer than the base; `fix`
then repairs it with `value_lns.improve` and returns it (callers take min with the base).
"""
from __future__ import annotations

import time

from .cheapest_next import tree_cost
from .io import Program, Puzzle
from .path_relinking import closure, lift
from .solver import Machine, Planner
from .verify import check_program
from . import value_lns


def prefix_len(puzzle: Puzzle, program: Program) -> int:
    """Number of instructions before the first target is produced."""
    defs, pos = lift(puzzle, program)
    ts = [pos[t] for t in puzzle.targets if t in pos]
    return min(ts) if ts else 0


def construct(puzzle: Puzzle, base: Program, budget: int = 300, beam: int = 3,
              base_bias: float = 0.0) -> Program | None:
    """Greedy cheapest-next lineage mixing planner recipes and base-program cones.

    Runs on a register machine (LRU eviction, as in the other constructors), so only values
    still in a register count as available. base_bias is added to planner costs (> 0 favours
    base cones)."""
    L = puzzle.value_limit
    d16, _ = lift(puzzle, base)
    m = Machine(puzzle)
    while m.remaining:
        avail = m.values
        pl = Planner(avail, L, budget=budget, beam=beam)
        best = None
        for t in sorted(m.remaining):
            node = pl.plan(t)
            cp = tree_cost(node) + base_bias
            cb = closure(d16, [t], avail)
            cb_n = len(cb) if cb is not None else 1 << 30
            if best is None or cp < best[0]:
                best = (cp, t, "pl", node)
            if cb_n < best[0]:
                best = (cb_n, t, "base", cb)
        _, t, kind, obj = best
        if kind == "pl":
            m.emit_tree(obj)
        else:
            need = {}
            for v in obj:
                for x in d16[v][1:]:
                    need[x] = need.get(x, 0) + 1
            pinned = {x for x in need if x in m.where}
            for v in obj:
                op, a, b = d16[v]
                if a not in m.where or b not in m.where:
                    return None
                m.emit(op, a, b, pinned)
                for x in (a, b):
                    need[x] -= 1
                    if need[x] <= 0:
                        pinned.discard(x)
                if need.get(v, 0) > 0:
                    pinned.add(v)
    prog = m.program
    check_program(puzzle, prog)
    return prog


def fix(puzzle: Puzzle, base: Program, time_limit: float = 60.0, seed: int = 1,
        biases=(0.0,), stats: dict | None = None) -> Program:
    """Construct lineage(s), then value_lns on the shortest one, within time_limit in total."""
    t_end = time.time() + time_limit
    cands = []
    for b in biases:
        p = construct(puzzle, base, base_bias=b)
        if p is not None:
            cands.append(p)
    if stats is not None:
        stats["construct"] = [len(p) for p in cands]
        stats["construct_s"] = round(time_limit - (t_end - time.time()), 2)
    if not cands:
        return list(base)
    start = min(cands, key=len)
    left = t_end - time.time()
    out = value_lns.improve(puzzle, [start], time_limit=max(left, 0.1), seed=seed)
    return out


# --------------------------------------------------------------------------- #
# literal splice: short chain to one target, rest of the base program unchanged
# --------------------------------------------------------------------------- #
def private_cones(puzzle: Puzzle, program: Program):
    """(defs, pos, priv): priv[t] = #base values whose only downstream target is t (incl. t)."""
    starts = set(puzzle.starting_values)
    T = set(puzzle.targets) - starts
    defs, pos = lift(puzzle, program)
    order = closure(defs, sorted(T, key=lambda v: pos[v]), starts, pos)
    order.sort(key=lambda v: pos[v])
    users: dict = {}
    for v in order:
        for x in set(defs[v][1:]):
            users.setdefault(x, set()).add(v)
    down = {}
    for v in reversed(order):
        s = {v} if v in T else set()
        for c in users.get(v, ()):
            s |= down[c]
        down[v] = s
    priv: dict = {}
    for v in order:
        if len(down[v]) == 1:
            t = next(iter(down[v]))
            priv[t] = priv.get(t, 0) + 1
    return defs, pos, priv


def splice(puzzle: Puzzle, base: Program, budget: int = 3000, beam: int = 3):
    """Planner chain from the starts to the target with the best private_cone - chain, spliced in
    front of the base program; helpers freed by it are dropped. Returns (program, info) or None."""
    from .path_relinking import _tree_defs, realise
    starts = set(puzzle.starting_values)
    defs, pos, priv = private_cones(puzzle, base)
    pl = Planner(starts, puzzle.value_limit, budget=budget, beam=beam)
    best = None
    for t in sorted(set(puzzle.targets) - starts):
        node = pl.plan(t)
        g = priv.get(t, 0) - tree_cost(node)
        if best is None or g > best[0]:
            best = (g, t, node)
    g, t, node = best
    chain: dict = {}
    _tree_defs(node, chain)
    nd = dict(defs)
    nd.update(chain)            # chain values only depend on starts and each other: acyclic
    p2 = {v: (k - len(chain) - 1) for k, v in enumerate(sorted(chain, key=lambda v: v.bit_length()))}
    pos2 = dict(pos)
    pos2.update(p2)
    pos3 = {v: k for v, k in pos.items() if v not in chain}   # chain values just before first use
    prog = realise(puzzle, nd, [pos2, pos3])
    if prog is None:
        return None
    check_program(puzzle, prog)
    return prog, dict(t_bits=t.bit_length(), chain=tree_cost(node), priv=priv.get(t, 0), ceiling=g)


def fix_splice(puzzle: Puzzle, base: Program, time_limit: float = 60.0, seed: int = 1,
               stats: dict | None = None) -> Program:
    t_end = time.time() + time_limit
    r = splice(puzzle, base)
    if r is None:
        return list(base)
    prog, info = r
    if stats is not None:
        stats.update(info)
        stats["spliced"] = len(prog)
    return value_lns.improve(puzzle, [prog], time_limit=max(t_end - time.time(), 0.1), seed=seed)
