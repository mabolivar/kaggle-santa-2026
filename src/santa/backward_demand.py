"""Backward demand-set search (from report/bidirectional_pulse_analysis.md, idea 1).

Backward pulse over a *demand set* D (values that must be live at the cut):
repeatedly replace the largest demanded value v by operands, preferring
v = u*q + r / u*(q+1) - s where u is another demanded (or starting) value, so
big targets are built from each other. The resource is |D| <= cap (register
feasibility of the reversed program). When every demand is <= theta bits, the
forward side (cheapest-next from the starting values) builds the residual
demands; then the recorded backward steps are replayed forwards.

Prototype by the bidirectional-pulse analysis agent (scratch b6.py), wrapped as
a policy: several (theta, cap, jq) settings are tried within a time limit and
the shortest valid program is returned.
"""
from __future__ import annotations

import time

from .cheapest_next import tree_cost
from .io import Program, Puzzle
from .solver import Machine, Planner
from .verify import check_program

DEFAULT_CONFIGS = ((8, 38, 0), (8, 42, 0), (20, 30, 0), (8, 34, 0))


def emit_plan(m, node, keep):
    uses = {}
    seen = set()

    def count(n):
        if isinstance(n, int) or n[3] in seen:
            return
        seen.add(n[3])
        for c in (n[1], n[2]):
            cv = c if isinstance(c, int) else c[3]
            uses[cv] = uses.get(cv, 0) + 1
            count(c)

    count(node)
    pinned = {v for v in uses if v in m.where} | {v for v in keep if v in m.where}
    return m._emit(node, pinned, uses)


def bits(x): return x.bit_length()

def backward(p, theta_bits, cap, jq=0):
    starts = set(p.starting_values); limit = p.value_limit
    D = set(p.targets) - starts
    steps = []; maxD = len(D)
    def phi(x): return max(0, bits(x) - theta_bits)
    while True:
        big = [d for d in D if bits(d) > theta_bits]
        if not big: break
        v = max(big)
        pool = sorted(u for u in (D | starts) if u < v); ps = set(pool); best = None
        for a in pool:
            if a * 2 > v: break
            if (v - a) in ps: best = (1e9, [], [(v, "+", v - a, a)]); break
        if best is None:
            for a in pool:
                if a < 2 or a * a > v: continue
                if v % a == 0 and (v // a) in ps: best = (1e9, [], [(v, "*", v // a, a)]); break
        if best is None:
            room = cap - (len(D) - 1)          # v leaves D
            for u in pool:
                if u < 2: continue
                q, r = divmod(v, u); cands = []
                if r == 0: cands.append((1, [q], [(v, "*", u, q)]))
                elif q == 1: cands.append((1, [r], [(v, "+", u, r)]))
                else: cands.append((2, [q, r], [(q * u, "*", u, q), (v, "+", q * u, r)]))
                if r and (q + 1) * u <= limit:
                    cands.append((2, [q + 1, u - r], [((q + 1) * u, "*", u, q + 1), (v, "-", (q + 1) * u, u - r)]))
                for cost, new, tr in cands:
                    fresh = [x for x in set(new) if x not in ps]
                    held = [x for x in fresh if not (jq and phi(x) == 0)]   # jq: small operands are rebuilt just in time
                    if len(held) > room: continue                  # resource (register) infeasible
                    add = sum(phi(x) for x in fresh)
                    extra = sum(1 for x in fresh if phi(x) == 0)
                    sc = (phi(v) - add) / (cost + extra)
                    if best is None or sc > best[0]: best = (sc, new, tr)
        if best is None: best = (0, [], [(v, "PLAN", 0, 0)])    # completion fallback: forward planner builds v
        D.discard(v)
        for x in best[1]:
            if x not in starts and not (jq and phi(x) == 0 and x not in D): D.add(x)
        maxD = max(maxD, len(D)); steps.append(best[2])
    fwd = []
    for tr in reversed(steps): fwd.extend(tr)
    return D, fwd, maxD

def solve(p, theta_bits, cap, jq=0, budget=300, score_budget=100):
    r = backward(p, theta_bits, cap, jq)
    if r is None: return ("nofeas",)
    D, fwd, maxD = r
    m = Machine(p); limit = p.value_limit
    if max(p.starting_values) < 2 and limit >= 2:
        one = p.starting_values[0]; m.emit("+", one, one, set())
    nuse = {}
    for v, op, a, b in fwd:
        if op == "PLAN": continue
        nuse[a] = nuse.get(a, 0) + 1; nuse[b] = nuse.get(b, 0) + 1
    def keep(): return {x for x, c in nuse.items() if c > 0 and x in m.where}
    # forward side: cheapest-next over the residual demand, demands pinned once built
    todo = {d for d in D if d not in m.where}
    while todo:
        pr = Planner(m.values, limit, budget=score_budget, beam=3); bt = None
        for t in sorted(todo):
            node = pr.plan(t); c = tree_cost(node)
            if bt is None or c < bt[0]: bt = (c, t, node)
            if c <= 1: break
        c, t, node = bt
        if c > 2:
            n2 = Planner(m.values, limit, budget=budget, beam=3).plan(t)
            if tree_cost(n2) < c: node = n2
        emit_plan(m, node, keep() | (D - todo)); todo.discard(t)
        todo = {d for d in todo if d not in m.where}
    nf = len(m.program)
    nplan = 0
    for v, op, a, b in fwd:
        if op == "PLAN":
            if v not in m.where:
                nplan += 1; emit_plan(m, Planner(m.values, limit, budget=budget, beam=3).plan(v), keep())
            continue
        for x in (a, b):
            if x not in m.where:      # just-in-time small operand (or an evicted one)
                emit_plan(m, Planner(m.values, limit, budget=budget, beam=3).plan(x), keep() | {a, b})
        m.emit(op, a, b, keep()); nuse[a] -= 1; nuse[b] -= 1
    while m.remaining:                      # safety net (should not happen)
        t = min(m.remaining); m.emit_tree(Planner(m.values, limit, budget=budget, beam=3).plan(t))
    check_program(p, m.program)
    return m.program


def solve_one(p: Puzzle, theta_bits: int, cap: int, jq: int = 0) -> Program:
    return solve(p, theta_bits, cap, jq)


def solve_best(p: Puzzle, configs=DEFAULT_CONFIGS, time_limit: float = 8.0) -> Program:
    """Try each (theta, cap, jq) setting until the time limit; return the shortest."""
    t0 = time.time()
    best = None
    for th, cap, jq in configs:
        if best is not None and time.time() - t0 > time_limit:
            break
        try:
            prog = solve(p, th, cap, jq)
        except (AssertionError, RuntimeError, KeyError, ValueError, RecursionError):
            continue
        if best is None or len(prog) < len(best):
            best = prog
    if best is None:
        raise RuntimeError(f"{p.id}: no backward-demand configuration succeeded")
    return best
