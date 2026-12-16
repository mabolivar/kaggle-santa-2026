"""GRASP over target orders (report/bisect_order.md, GRASP section).

Construction (greedy randomized, Feo & Resende): v2's cheapest-next loop, but each
round every remaining target is priced from the current registers (Planner,
``score_budget``) and the next target is drawn uniformly from the restricted
candidate list RCL = {t : c(t) <= c_min + alpha * (c_max - c_min)}. With
``rank_tb`` the draw is replaced, half of the time, by the RCL member that comes
first in the bisection order (bisect_order.py). The chosen target is re-planned
at full budget when its price is > 2. alpha = 0 and no randomness reproduces v2.
Optionally (``vr``) each construction is planned with that many virtual
registers and squeezed into 48 (virtual_registers.solve_virtual).

Improvement: ``santa.value_lns.improve`` for ``lns_time`` seconds per start.
Multi-start until ``time_limit``; an elite pool of ``elite`` distinct programs is
relinked at the end (``santa.path_relinking.path_relink_pool``, Villegas et al.
2011 GRASP + evolutionary PR) with the reserved ``pr_frac`` of the time, and the
relinked best gets the rest as LNS. Start 0 is the deterministic construction.
"""
from __future__ import annotations

import random
import time

from .cheapest_next import tree_cost
from .io import Program, Puzzle
from .p5_pulse_order import root_machine
from .solver import Planner
from .verify import check_program


def bisect_rank(targets) -> dict:
    """Position of every target in the breadth-first rank-bisection order."""
    T = sorted(set(targets))
    order = [0, len(T) - 1] if len(T) > 1 else [0]
    q = [(0, len(T) - 1)]
    while q:
        i, j = q.pop(0)
        if j - i > 1:
            m = (i + j) // 2
            order.append(m)
            q += [(i, m), (m, j)]
    seen, pos = set(), {}
    for k in order:
        if T[k] not in seen:
            seen.add(T[k])
            pos[T[k]] = len(pos)
    return pos


def construct(puzzle: Puzzle, alpha: float = 0.2, rng: random.Random | None = None,
              rank_tb: bool = False, budget: int = 1000, score_budget: int = 300,
              beam: int = 3, learned: bool = False) -> Program:
    """learned=True: price/plan with learned_v2's FastPlanner + cost model
    (pair_oracle.py) instead of the plain Planner (alpha = 0 then = learned_v2)."""
    m = root_machine(puzzle)
    limit = puzzle.value_limit
    rank = bisect_rank(puzzle.targets) if rank_tb else None
    if learned:
        from .pair_oracle import DEFAULT_W, CostModel, FastPlanner, IncrementalP
        model, inc = CostModel(DEFAULT_W), IncrementalP(limit)

        def mk(S, b, P=None):
            return FastPlanner(S, limit, budget=b, beam=beam, P=P, model=model)
    else:
        def mk(S, b, P=None):
            return Planner(S, limit, budget=b, beam=beam)
    while m.remaining:
        S = m.values
        pricer = mk(S, score_budget, inc.update(S) if learned else None)
        prices = []
        for t in sorted(m.remaining):
            node = pricer.plan(t)
            prices.append((tree_cost(node), t, node))
        cmin = min(c for c, _, _ in prices)
        cmax = max(c for c, _, _ in prices)
        if rng is None:
            c, t, node = min(prices, key=lambda x: (x[0], x[1]))
        else:
            thr = cmin + alpha * (cmax - cmin)
            rcl = [x for x in prices if x[0] <= thr]
            if rank is not None and rng.random() < 0.5:
                c, t, node = min(rcl, key=lambda x: rank.get(x[1], 1 << 30))
            else:
                c, t, node = rng.choice(rcl)
        if c > 2:
            n2 = mk(S, budget, pricer.P).plan(t)
            if tree_cost(n2) < c:
                node = n2
        m.emit_tree(node)
    return m.program


def _construct(puzzle, alpha, rng, rank_tb, vr, **kw):
    if not vr:
        return construct(puzzle, alpha, rng, rank_tb, **kw)
    from .virtual_registers import solve_virtual
    return solve_virtual(puzzle, lambda q: construct(q, alpha, rng, rank_tb, **kw), (vr, 96))


def grasp(puzzle: Puzzle, time_limit: float = 30.0, alpha: float = 0.2, lns_time: float = 2.0,
          use_lns: bool = True, elite: int = 4, relink: bool = True, pr_frac: float = 0.15,
          rank_tb: bool = False, vr: int = 0, seed: int = 0, stats: dict | None = None,
          **kw) -> Program:
    """GRASP (+ value-set LNS, + elite path relinking). Returns a verified program."""
    from .value_lns import improve
    t0 = time.time()
    deadline = t0 + time_limit
    pr_deadline = deadline - (pr_frac * time_limit if (relink and elite > 1) else 0.0)
    rng = random.Random(seed)
    st = stats if stats is not None else {}
    st.setdefault("starts", [])
    pool: dict[tuple, Program] = {}
    best = None
    k = 0
    while k == 0 or time.time() < pr_deadline:
        prog = _construct(puzzle, alpha, None if k == 0 else rng, rank_tb, vr, **kw)
        c0 = len(prog)
        if use_lns:
            left = pr_deadline - time.time()
            if left > 0.2:
                prog = improve(puzzle, [prog], time_limit=min(lns_time, left), seed=seed + k)
        check_program(puzzle, prog)
        st["starts"].append((c0, len(prog)))
        pool[tuple(prog)] = prog
        if len(pool) > elite:
            del pool[max(pool, key=lambda x: len(x))]
        if best is None or len(prog) < len(best):
            best = prog
        k += 1
    if relink and elite > 1 and len(pool) > 1 and time.time() < deadline:
        from .path_relinking import path_relink_pool
        try:
            pr, info = path_relink_pool(puzzle, list(pool.values()),
                                        time_limit=max(0.1, (deadline - time.time()) * 0.5))
            check_program(puzzle, pr)
            st["pr"] = (len(best), len(pr))
            if len(pr) <= len(best):
                best = pr
        except Exception as e:  # noqa: BLE001
            st["pr_error"] = repr(e)[:200]
    if use_lns and time.time() < deadline - 0.2:
        best = improve(puzzle, [best] + list(pool.values()), time_limit=deadline - time.time(),
                       seed=seed + 999)
    check_program(puzzle, best)
    return best


def det_lns(puzzle: Puzzle, time_limit: float = 30.0, vr: int = 0, seed: int = 0, **kw) -> Program:
    """Control (i): one deterministic construction + LNS for the rest of the time."""
    from .value_lns import improve
    t0 = time.time()
    prog = _construct(puzzle, 0.0, None, False, vr, **kw)
    left = time_limit - (time.time() - t0)
    if left > 0.2:
        prog = improve(puzzle, [prog], time_limit=left, seed=seed)
    check_program(puzzle, prog)
    return prog
