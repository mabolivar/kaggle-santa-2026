"""Policy P6: per-target pulse (report/pulse_strategies.md §3-§4 P6).

The v2 cheapest-next loop (same pricer, same budget-1000 replan), but when
the chosen target's beam plan costs c0 > 2 we look for a strictly cheaper
plan with a pulse-style depth-first branch and bound ([CSP13]):

* ``search(n, ub)`` returns a plan for n of additive cost < ub, or None.
* Bound pruning: a child whose lower bound already reaches its budget is cut.
  The lower bound is 0 (in S), 1 (in P), 2 (two_step works), else 3.
  Budgets <= 3 are settled directly by S / P / two_step, so "3" is only a
  bound inside our grammar (cost-3 shapes outside two_step are not tried).
* Best-promise child ordering: arc cost + cheap lower bounds of the children
  (Planner.h as tie-break).
* Wider arc set than the top-3 beam: for every a in S: a*q+r, a*(q+1)-s,
  a+d, a-d, n = x/a with x = n*a <= limit; plus halving, +1, squaring.
* Fail-memo ``fail[n] = largest ub proven infeasible`` (only written after a
  complete, un-truncated exploration), success-memo ``best[n]``; both reset
  every round because S changes. An on-path guard forbids n in its own
  subtree (tree_cost / emit_tree dedupe by value and would undercount).
* Node budget per target; outer loop ub = c0, then the cost found, ... until
  failure / budget. Only targets with 3 < c0 <= max_c0 are pulsed (measured
  gains are at c0 = 4..7; independent targets at c0 ~ 13 never improved).

Never worse: v2 (``cheapest_next.solve``) is computed first and returned
unless the P6 program is valid and strictly shorter. Internal deadline: see
``solve``. Results depend on wall clock (deadline cuts), so they vary with
CPU load.
"""
from __future__ import annotations

import math
import time

from .cheapest_next import solve as v2_solve
from .cheapest_next import tree_cost
from .io import Program, Puzzle
from .solver import Machine, Planner
from .verify import check_program


class _Abort(Exception):
    """Node budget or deadline exhausted inside the DFS."""


class PulsePlanner(Planner):
    """Planner with a bounded DFS ``search(n, ub)`` on top of the beam."""

    def __init__(self, S, limit, node_budget=20000, deadline=None, width=0, **kw):
        super().__init__(S, limit, **kw)
        self.node_budget = node_budget
        self.nodes = 0
        self.deadline = deadline
        self.fail: dict[int, int] = {}     # n -> largest ub proven infeasible
        self.best: dict[int, tuple] = {}   # n -> (cost, node), any found plan
        self._lb: dict[int, int] = {}
        self._two: dict[int, object] = {}
        self.path: set[int] = set()
        self.width = width
        self._arc_cache: dict[int, list] = {}

    # ---- bounds -------------------------------------------------------- #
    def two(self, n):
        r = self._two.get(n, 0)
        if r == 0:
            r = self._two[n] = self.two_step(n)
        return r

    def lb_cheap(self, n) -> int:
        if n in self.S:
            return 0
        if n in self.P:
            return 1
        return 2

    def lb(self, n) -> int:
        v = self._lb.get(n)
        if v is None:
            if n in self.S:
                v = 0
            elif n in self.P:
                v = 1
            elif self.two(n) is not None:
                v = 2
            else:
                v = 3
            self._lb[n] = v
        return v

    # ---- small budgets settled directly ------------------------------- #
    def _direct(self, n, ub):
        if n in self.S:
            return (0, n) if ub > 0 else None
        if ub <= 1:
            return None
        if n in self.P:
            return 1, self.P[n]
        if ub <= 2:
            return None
        node = self.two(n)
        if node is not None:
            return 2, node
        return None

    # ---- arcs ---------------------------------------------------------- #
    def _arcs(self, n):
        """Best-promise-first list of (promise, tiebreak, kind, a, arg).

        promise = arc cost + cheap lower bounds of the children (admissible);
        tiebreak = total bit length of the non-free children (a proxy for
        Planner.h that avoids log calls). Cached per n; capped at `width`.
        """
        arcs = self._arc_cache.get(n)
        if arcs is not None:
            return arcs
        S, P, limit = self.S, self.P, self.limit

        def lbc(x):
            return 0 if x in S else (1 if x in P else 2)

        def tb(x):
            return 0 if (x in S or x in P) else x.bit_length()

        out = []
        app = out.append
        for a in self.Sl:
            if a < n:
                d = n - a
                app((1 + lbc(d), tb(d), "add", a, d))
                if a >= 2:
                    q, r = divmod(n, a)
                    if q >= 2:
                        if r == 0:
                            app((1 + lbc(q), tb(q), "mul", a, (q, 0)))
                        else:
                            app((2 + lbc(q) + lbc(r), tb(q) + tb(r), "mul", a, (q, r)))
                            if a * (q + 1) <= limit:
                                s = a - r
                                app((2 + lbc(q + 1) + lbc(s), tb(q + 1) + tb(s),
                                     "mulsub", a, (q + 1, s)))
            elif a > n:
                d = a - n
                app((1 + lbc(d), tb(d), "sub", a, d))
            if a >= 2 and n * a <= limit:
                x = n * a
                app((1 + lbc(x), tb(x), "div", a, x))
        if n % 2 == 0 and n >= 2:
            app((1 + lbc(n // 2), tb(n // 2), "dbl", None, n // 2))
        if n > 1:
            app((1 + lbc(n - 1) + lbc(1), tb(n - 1), "inc", None, n - 1))
        r = math.isqrt(n)
        if r > 1 and r * r == n:
            app((1 + lbc(r), tb(r), "sq", None, r))
        out.sort(key=lambda c: (c[0], c[1]))
        if self.width and len(out) > self.width:
            out = out[: self.width]
        self._arc_cache[n] = out
        return out

    # ---- DFS ----------------------------------------------------------- #
    def search(self, n, ub):
        """Plan for n with additive cost < ub, or None (cheapest found)."""
        if ub <= 3 or n in self.S or n in self.P:
            return self._direct(n, ub)
        if n in self.path:
            return None
        if self.fail.get(n, 0) >= ub:
            return None
        if self.lb(n) >= ub:
            return None
        known = self.best.get(n)
        if known is not None and (known[0] <= self.lb(n) or self.fail.get(n, 0) >= known[0]):
            return known if known[0] < ub else None
        if self.lb(n) == 2:  # two_step plan is optimal (lb 2 is exact)
            res = (2, self.two(n))
            self.best[n] = res
            return res if 2 < ub else None
        self.nodes += 1
        if self.nodes > self.node_budget:
            raise _Abort()
        if self.deadline is not None and (self.nodes & 127) == 0 and time.time() > self.deadline:
            raise _Abort()

        inc = known if (known is not None and known[0] < ub) else None
        bound = inc[0] if inc else ub          # we want cost < bound
        self.path.add(n)
        try:
            for promise, _, kind, a, arg in self._arcs(n):
                if promise >= bound:
                    break                       # sorted: no better child
                res = self._expand(n, kind, a, arg, bound)
                if res is not None and res[0] < bound:
                    inc, bound = res, res[0]
                    if bound <= 3:              # lb(n) == 3 here: optimal
                        break
        finally:
            self.path.discard(n)
        if inc is None:
            self.fail[n] = max(self.fail.get(n, 0), ub)
            return None
        if known is None or inc[0] < known[0]:
            self.best[n] = inc
        # completed exploration below `bound`: nothing cheaper than inc
        self.fail[n] = max(self.fail.get(n, 0), inc[0])
        return inc

    def _one(self, m):
        if 1 in self.S:
            return 0, 1
        if 1 in self.P:
            return 1, self.P[1]
        return None

    def _expand(self, n, kind, a, arg, bound):
        lb = self.lb
        if kind in ("add", "sub", "div", "dbl", "sq"):
            c = self.search(arg, bound - 1)
            if c is None:
                return None
            sub = c[1]
            node = {
                "add": ("+", a, sub, n),
                "sub": ("-", a, sub, n),
                "div": ("/", sub, a, n),
                "dbl": ("+", sub, sub, n),
                "sq": ("*", sub, sub, n),
            }[kind]
            return c[0] + 1, node
        if kind == "inc":
            o = self._one(n)
            if o is None or o[0] + 2 >= bound:
                return None
            c = self.search(arg, bound - 1 - o[0])
            if c is None:
                return None
            return c[0] + o[0] + 1, ("+", c[1], o[1], n)
        if kind == "mul":
            q, r = arg
            if r == 0:
                c = self.search(q, bound - 1)
                if c is None:
                    return None
                return c[0] + 1, ("*", c[1], a, n)
            lr = lb(r)
            if 2 + lb(q) + lr >= bound:
                return None
            cq = self.search(q, bound - 2 - lr)
            if cq is None:
                return None
            cr = self.search(r, bound - 2 - cq[0])
            if cr is None:
                return None
            return cq[0] + cr[0] + 2, ("+", ("*", cq[1], a, a * q), cr[1], n)
        # mulsub: n = a*q - s
        q, s = arg
        ls = lb(s)
        if 2 + lb(q) + ls >= bound:
            return None
        cq = self.search(q, bound - 2 - ls)
        if cq is None:
            return None
        cs = self.search(s, bound - 2 - cq[0])
        if cs is None:
            return None
        return cq[0] + cs[0] + 2, ("-", ("*", cq[1], a, a * q), cs[1], n)

    def improve(self, t, c0):
        """Strictly cheaper plan than c0 for t (by tree_cost), or None."""
        best = None
        ub = c0
        try:
            while ub > 3:
                r = self.search(t, ub)
                if r is None:
                    break
                if _has_cycle(r[1]):  # memo plan reused under its own ancestor
                    break
                tc = tree_cost(r[1])
                if tc < (tree_cost(best) if best is not None else c0):
                    best = r[1]
                ub = min(r[0], tc)
        except _Abort:
            pass
        return best


def _has_cycle(node, path=None) -> bool:
    """True if a value occurs inside its own subtree (breaks tree_cost/emit)."""
    if isinstance(node, int):
        return False
    path = set() if path is None else path
    v = node[3]
    if v in path:
        return True
    path.add(v)
    try:
        return _has_cycle(node[1], path) or _has_cycle(node[2], path)
    finally:
        path.discard(v)


def check_node(node, S, limit):
    """Validate an expression node: values consistent, in range, leaves in S."""
    if isinstance(node, int):
        if node not in S:
            raise AssertionError(f"leaf {node} not in S")
        return node
    op, l, r, v = node
    a, b = check_node(l, S, limit), check_node(r, S, limit)
    if op == "+":
        w = a + b
    elif op == "-":
        w = a - b
    elif op == "*":
        w = a * b
    else:
        if a % b:
            raise AssertionError("inexact division")
        w = a // b
    if w != v or not (0 < w <= limit):
        raise AssertionError(f"bad node {node[:3]} -> {w} vs {v}")
    return w


def _p6_program(puzzle, budget, score_budget, beam, node_budget, width, max_c0, soft, hard, stats):
    m = Machine(puzzle)
    if max(puzzle.starting_values) < 2 and puzzle.value_limit >= 2:
        one = puzzle.starting_values[0]
        m.emit("+", one, one, set())
    limit = puzzle.value_limit
    while m.remaining:
        now = time.time()
        if now > hard:
            return None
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
                best_node, best_c = node, tree_cost(node)
            if 3 < best_c <= max_c0 and time.time() < soft:
                pp = PulsePlanner(S, limit, node_budget=node_budget, deadline=soft, width=width)
                better = pp.improve(best_t, best_c)
                stats["nodes"] += pp.nodes
                if better is not None and tree_cost(better) < best_c:
                    check_node(better, S, limit)
                    stats["gain"] += best_c - tree_cost(better)
                    stats.setdefault("gains", []).append((best_c, tree_cost(better)))
                    best_node = better
        before = len(m.program)
        m.emit_tree(best_node)
        if len(m.program) - before > tree_cost(best_node):
            stats["overrun"] = stats.get("overrun", 0) + 1
    return m.program


def solve(puzzle: Puzzle, time_limit: float = 3.0, node_budget: int = 1000, width: int = 0,
          max_c0: int = 8, budget: int = 1000, score_budget: int = 300, beam: int = 3,
          compare_v2: bool = True, stats: dict | None = None) -> Program:
    """P6 per-target pulse. Returns min(v2, P6) when compare_v2 is set.

    ``time_limit`` is a soft wall-clock target for the whole call. Pulsing
    stops once the time left looks just enough for the rest of the v2-style
    loop (estimated from the v2 run, or 40% of time_limit without it); the
    loop then finishes without pulsing. Past 3 * time_limit the P6 pass is
    abandoned and v2 is returned (keep 3 * time_limit + v2 below the SIGALRM
    timeout of scripts/solve.py, default 20 s).
    """
    t0 = time.time()
    st = stats if stats is not None else {}
    st.setdefault("nodes", 0)
    st.setdefault("gain", 0)
    base = None
    if compare_v2:
        base = v2_solve(puzzle, budget=budget, score_budget=score_budget, beam=beam)
        est = time.time() - t0
    else:
        est = 0.4 * time_limit
    soft = t0 + time_limit - est
    if base is not None and time.time() >= soft:  # no pulse time left: P6 == v2
        st["used"] = "v2"
        return base
    hard = t0 + 3 * time_limit
    try:
        prog = _p6_program(puzzle, budget, score_budget, beam, node_budget, width, max_c0,
                           soft, hard, st)
        if prog is not None:
            check_program(puzzle, prog)
    except (AssertionError, RuntimeError, ValueError, KeyError, ZeroDivisionError) as e:
        # never worse than v2. Deliberately NOT `Exception`: scripts/solve.py's
        # SIGALRM _Timeout subclasses Exception and must propagate.
        st["error"] = f"{type(e).__name__}: {e}"[:200]
        prog = None
    if prog is None:
        if base is None:
            base = v2_solve(puzzle, budget=budget, score_budget=score_budget, beam=beam)
        st["used"] = "v2"
        return base
    if base is not None and len(base) <= len(prog):
        st["used"] = "v2"
        return base
    st["used"] = "p6"
    return prog
