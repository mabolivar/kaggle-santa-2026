"""Backward demand search combined with the learned planner and the MITM oracle.

Experiment module (report/bidirectional_pulse_analysis.md ideas 1-3). It
re-implements `backward_demand.solve` with three switchable pieces:

(a) ``planner="learned"``: the forward side (residual demands), the PLAN
    fallbacks and the just-in-time operands are planned with
    `pair_oracle.FastPlanner` + the learned cost model instead of `Planner`.
(b) ``mitm=k``: values the replay has to plan from scratch (PLAN fallbacks,
    just-in-time operands, residual demands) are also priced by a
    `MitmOracle` (levels=k) over the live register values, and the oracle plan
    is used when it is cheaper. The oracle is rebuilt only when the live set
    has changed by more than ``mitm_stale`` values and the value needs > 2
    instructions by the Planner.
(c) `backward` takes a candidate-score weight ``xw`` for new small demands and
    ``solve`` can run a larger (theta, cap, xw) grid, ranked by a cheap
    "promise" (backward instructions + estimated residual cost), completing
    the most promising configurations first within a time limit.

`solve(puzzle, time_limit, ...)` returns the shortest verified program.
"""
from __future__ import annotations

import time

from .cheapest_next import tree_cost
from .io import Program, Puzzle
from .pair_oracle import DEFAULT_W, CostModel, FastPlanner
from .solver import Machine, Planner
from .verify import check_program

BASE_CONFIGS = ((8, 38, 0), (8, 42, 0), (20, 30, 0), (8, 34, 0))
_MODEL = CostModel(DEFAULT_W)


def _bits(x):
    return x.bit_length()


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


# --------------------------------------------------------------------------- #
# backward demand search
# --------------------------------------------------------------------------- #
def _reduce(v, D, starts, limit, cap, jq, xw, phi):
    """Best (score, new demands, forward steps) reduction of demand v."""
    pool = sorted(u for u in (D | starts) if u < v)
    ps = set(pool)
    for a in pool:
        if a * 2 > v:
            break
        if (v - a) in ps:
            return (1e9, [], [(v, "+", v - a, a)])
    for a in pool:
        if a < 2 or a * a > v:
            continue
        if v % a == 0 and (v // a) in ps:
            return (1e9, [], [(v, "*", v // a, a)])
    best = None
    room = cap - (len(D) - 1)
    for u in pool:
        if u < 2:
            continue
        q, r = divmod(v, u)
        cands = []
        if r == 0:
            cands.append((1, [q], [(v, "*", u, q)]))
        elif q == 1:
            cands.append((1, [r], [(v, "+", u, r)]))
        else:
            cands.append((2, [q, r], [(q * u, "*", u, q), (v, "+", q * u, r)]))
        if r and (q + 1) * u <= limit:
            cands.append((2, [q + 1, u - r],
                          [((q + 1) * u, "*", u, q + 1), (v, "-", (q + 1) * u, u - r)]))
        for cost, new, tr in cands:
            fresh = [x for x in set(new) if x not in ps]
            held = [x for x in fresh if not (jq and phi(x) == 0)]
            if len(held) > room:
                continue
            add = sum(phi(x) for x in fresh)
            extra = sum(1 for x in fresh if phi(x) == 0)
            sc = (phi(v) - add) / (cost + xw * extra)
            if best is None or sc > best[0]:
                best = (sc, new, tr)
    return best


def backward(p, theta_bits, cap, jq=0, xw=1.0, look=1):
    """Greedy backward demand search. look > 1: among the `look` largest demands
    above theta, reduce the one whose best reduction scores highest (a "best
    promise" choice); look = 1 is the original largest-first rule."""
    starts = set(p.starting_values)
    limit = p.value_limit
    D = set(p.targets) - starts
    steps = []
    maxD = len(D)

    def phi(x):
        return max(0, _bits(x) - theta_bits)

    while True:
        big = sorted((d for d in D if _bits(d) > theta_bits), reverse=True)
        if not big:
            break
        best, v = None, None
        for w in big[:look]:
            r = _reduce(w, D, starts, limit, cap, jq, xw, phi)
            if r is not None and (best is None or r[0] > best[0]):
                best, v = r, w
            if best is not None and best[0] >= 1e9:
                break
        if best is None:
            v = big[0]
            best = (0, [], [(v, "PLAN", 0, 0)])
        D.discard(v)
        for x in best[1]:
            if x not in starts and not (jq and phi(x) == 0 and x not in D):
                D.add(x)
        maxD = max(maxD, len(D))
        steps.append(best[2])
    fwd = []
    for tr in reversed(steps):
        fwd.extend(tr)
    return D, fwd, maxD


def promise(p, D, fwd):
    """Cheap estimate of the final length: replay instructions + residual estimate."""
    n = sum(1 for s in fwd if s[1] != "PLAN")
    nplan = sum(1 for s in fwd if s[1] == "PLAN")
    starts = set(p.starting_values)
    lb = max(3.0, max(_bits(s) for s in starts))
    res = sum(1 + _bits(d) / lb for d in D if d not in starts)
    return n + res + 6 * nplan


# --------------------------------------------------------------------------- #
# completion
# --------------------------------------------------------------------------- #
class _Ctx:
    def __init__(self, p, planner, mitm, mitm_stale, mitm_min, stats, depth=1, deadline=None):
        self.depth = depth
        self.deadline = deadline
        self.p = p
        self.L = p.value_limit
        self.learned = planner == "learned"
        self.mitm = mitm
        self.stale = mitm_stale
        self.mitm_min = mitm_min
        self.stats = stats
        self.oracle = None
        self.opool = None
        self._pc, self._pc_owner = {}, None

    def planner(self, S, budget):
        if self.learned:
            return FastPlanner(S, self.L, budget=budget, beam=3, model=_MODEL)
        return Planner(S, self.L, budget=budget, beam=3)

    def plan(self, m, t, budget):
        S = m.values
        node = self.planner(S, budget).plan(t)
        c = tree_cost(node)
        if (self.mitm and c > 2 and self.L > 1 << 20 and len(S) >= self.mitm_min
                and (self.deadline is None or time.perf_counter() < self.deadline)):
            tq = time.perf_counter()
            o = self._oracle(S)
            r = None
            if o is not None:
                try:
                    r = o.plan(t, c)
                except ValueError:
                    r = None
            self.stats["mitm_s"] = self.stats.get("mitm_s", 0) + time.perf_counter() - tq
            if r is not None and r[0] < c and _leaves(r[1]) <= S:
                self.stats["mitm_gain"] = self.stats.get("mitm_gain", 0) + c - r[0]
                return r[1]
        return node

    def oracle_price(self, S, t, bound):
        """Cached oracle plan (cost, node) for t cheaper than bound, leaves live; else None."""
        if not self.mitm or bound <= 2 or self.L <= 1 << 20 or len(S) < self.mitm_min:
            return None
        if self.deadline is not None and time.perf_counter() > self.deadline:
            return None
        tq = time.perf_counter()
        o = self._oracle(S)
        if o is not self._pc_owner:
            self._pc, self._pc_owner = {}, o
        if t not in self._pc:
            try:
                self._pc[t] = o.plan(t, bound)
            except ValueError:
                self._pc[t] = None
        self.stats["mitm_s"] = self.stats.get("mitm_s", 0) + time.perf_counter() - tq
        r = self._pc[t]
        if r is not None and r[0] < bound and _leaves(r[1]) <= S:
            return r
        return None

    def _oracle(self, S):
        from .mitm_oracle import MitmOracle
        if self.opool is not None and len(S - self.opool) <= self.stale and len(self.opool - S) <= self.stale:
            return self.oracle
        pool = set(S)
        t0 = time.perf_counter()
        self.oracle = MitmOracle(pool, self.L, levels=self.mitm, depth=self.depth)
        self.opool = pool
        self.stats["builds"] = self.stats.get("builds", 0) + 1
        self.stats["build_s"] = self.stats.get("build_s", 0) + time.perf_counter() - t0
        return self.oracle


def _leaves(node, acc=None):
    if acc is None:
        acc = set()
    if isinstance(node, int):
        acc.add(node)
    else:
        _leaves(node[1], acc)
        _leaves(node[2], acc)
    return acc


def complete(p, D, fwd, planner="std", mitm=0, budget=300, score_budget=100,
             mitm_stale=4, mitm_min=20, mitm_price=False, mitm_depth=1, deadline=None, stats=None):
    if stats is None:
        stats = {}
    ctx = _Ctx(p, planner, mitm, mitm_stale, mitm_min, stats, mitm_depth, deadline)
    m = Machine(p)
    limit = p.value_limit
    if max(p.starting_values) < 2 and limit >= 2:
        one = p.starting_values[0]
        m.emit("+", one, one, set())
    nuse = {}
    for v, op, a, b in fwd:
        if op == "PLAN":
            continue
        nuse[a] = nuse.get(a, 0) + 1
        nuse[b] = nuse.get(b, 0) + 1

    def keep():
        return {x for x, c in nuse.items() if c > 0 and x in m.where}

    todo = {d for d in D if d not in m.where}
    while todo:
        S = m.values
        pr = ctx.planner(S, score_budget)
        bt = None
        pc = []
        for t in sorted(todo):
            node = pr.plan(t)
            c = tree_cost(node)
            pc.append((c, t, node))
            if bt is None or c < bt[0]:
                bt = (c, t, node)
            if c <= 1:
                break
        src = "planner"
        if mitm_price and bt[0] > 2:            # price every target with the oracle too
            for c, t, node in pc:
                r = ctx.oracle_price(S, t, c)
                if r is not None and r[0] < bt[0]:
                    bt, src = (r[0], t, r[1]), "oracle"
        c, t, node = bt
        if c > 2 and src == "planner":
            n2 = ctx.plan(m, t, budget)
            if tree_cost(n2) < c:
                node = n2
        emit_plan(m, node, keep() | (D - todo))
        todo.discard(t)
        todo = {d for d in todo if d not in m.where}
    stats["n_fwd"] = len(m.program)
    for v, op, a, b in fwd:
        if op == "PLAN":
            if v not in m.where:
                n0 = len(m.program)
                emit_plan(m, ctx.plan(m, v, budget), keep())
                stats["n_plan"] = stats.get("n_plan", 0) + len(m.program) - n0
            continue
        for x in (a, b):
            if x not in m.where:
                n0 = len(m.program)
                emit_plan(m, ctx.plan(m, x, budget), keep() | {a, b})
                stats["n_jit"] = stats.get("n_jit", 0) + len(m.program) - n0
        m.emit(op, a, b, keep())
        nuse[a] -= 1
        nuse[b] -= 1
    while m.remaining:
        t = min(m.remaining)
        m.emit_tree(ctx.planner(m.values, budget).plan(t))
    check_program(p, m.program)
    return m.program


# --------------------------------------------------------------------------- #
# policy
# --------------------------------------------------------------------------- #
def grid(thetas=(6, 8, 10, 12, 16, 20, 24, 32), caps=(30, 34, 38, 42, 44), xws=(1.0, 0.5), looks=(1,)):
    return [(th, cap, 0, xw, lk) for lk in looks for xw in xws for th in thetas for cap in caps]


BASE = [(th, cap, jq, 1.0, 1) for th, cap, jq in BASE_CONFIGS]
# (c) chosen greedily (set cover of per-puzzle minima) from a 180-config grid
# theta {4,6,8} x cap {34..44} x xw {.25,.5,1} x look {2,3,5,8} on 12 practice
# puzzles practice[1::4][::4][:12] (disjoint from the practice[::4] evaluation set).
SEARCH_CONFIGS = [(4, 40, 0, 0.25, 5), (4, 42, 0, 0.5, 5), (4, 44, 0, 0.5, 2), (6, 40, 0, 0.5, 8),
                  (6, 40, 0, 0.5, 2), (4, 34, 0, 0.25, 3), (4, 38, 0, 1.0, 5), (6, 38, 0, 1.0, 2),
                  (8, 38, 0, 0.25, 8)] + BASE
MITM_CONFIGS = [(32, 38, 0, 1.0, 1), (40, 38, 0, 1.0, 1)]


def solve(puzzle: Puzzle, time_limit: float = 8.0, configs=None, planner: str = "std",
          mitm: int = 0, mitm_configs=None, search: bool = False, top: int | None = None,
          both_planners: bool = False, stats: dict | None = None, **kw) -> Program:
    """Shortest verified program over the configurations.

    configs: cheap (Planner-only) configurations (theta, cap, jq, xw, look),
      default the 4 base ones, or `grid()` if search=True. With search=True and
      `top`, only the `top` configurations with the best promise are completed.
    mitm: if > 0, after the cheap configurations run `mitm_configs` (default
      theta 32 and 40, cap 38) with MitmOracle(levels=mitm) pricing of every
      forward target, until time_limit (oracle use stops at the deadline and
      the completion falls back to the planner).
    both_planners: complete each cheap configuration with Planner and the learned planner.
    """
    t0 = time.perf_counter()
    deadline = t0 + time_limit
    if stats is None:
        stats = {}
    if configs is None:
        configs = grid() if search else BASE
    configs = [tuple(c) + (1.0, 1)[len(c) - 3:] if len(c) < 5 else tuple(c) for c in configs]
    jobs = []
    seen = set()

    def add(cfgs, oracle):
        cands = []
        for cfg in cfgs:
            th, cap, jq, xw, lk = cfg
            try:
                D, fwd, _ = backward(puzzle, th, cap, jq, xw, lk)
            except (AssertionError, RuntimeError, KeyError, ValueError, RecursionError):
                continue
            key = (frozenset(D), tuple(fwd), oracle)
            if key in seen:          # identical backward result: identical completion
                continue
            seen.add(key)
            cands.append((promise(puzzle, D, fwd) if (search and not oracle) else len(cands), cfg, D, fwd, oracle))
        cands.sort(key=lambda c: c[0])
        if top is not None and not oracle:
            cands = cands[:top]
        jobs.extend(cands)

    add(configs, False)
    if mitm:
        add(mitm_configs or MITM_CONFIGS, True)
    best = None
    for _, cfg, D, fwd, oracle in jobs:
        if best is not None and time.perf_counter() > deadline:
            break
        pls = ("std", "learned") if (both_planners and not oracle) else (planner,)
        for pl in pls:
            st = {}
            okw = dict(kw)
            if oracle:
                okw.setdefault("mitm_price", True)
                okw.setdefault("mitm_stale", 6)
                okw.update(mitm=mitm, deadline=deadline)
            try:
                prog = complete(puzzle, D, fwd, planner=pl, stats=st, **okw)
            except (AssertionError, RuntimeError, KeyError, ValueError, RecursionError):
                continue
            stats["n_done"] = stats.get("n_done", 0) + 1
            for k in ("builds", "build_s", "mitm_s"):
                if k in st:
                    stats["tot_" + k] = stats.get("tot_" + k, 0) + st[k]
            if best is None or len(prog) < len(best):
                best = prog
                for k in ("n_fwd", "n_plan", "n_jit", "mitm_gain", "builds", "build_s", "mitm_s"):
                    stats.pop(k, None)
                stats["cfg"] = cfg + (pl, oracle)
                stats.update(st)
    if best is None:
        raise RuntimeError(f"{puzzle.id}: no backward-demand configuration succeeded")
    stats["time"] = time.perf_counter() - t0
    return best
