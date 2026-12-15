"""Baseline solver v1: greedy target ordering + recursive mixed-radix builder.

Idea
----
At any time the 48 registers hold a set S of values (starting values, targets
already built, useful intermediates). For the next target t we look for a cheap
expression tree whose leaves are values in S:

* 0 steps: t already in S (covered for free).
* 1 step : t = a (op) b with a, b in S.
* 2 steps: t = x (op) c with c in S and x a one-step value.
* otherwise a recursive search over decompositions:
    t = a*q + r      (Horner step with an existing value a as the radix)
    t = a*(q+1) - s  (same, overshoot then subtract)
    t = a + d        (offset from a nearby existing value)
    t = a - d
  ranked by a cheap heuristic, exploring the top-K branches under a budget.

Register allocation is LRU with pinning, so expression leaves are never evicted
while the expression is being emitted.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .io import Instruction, Program, Puzzle

# Expression node: a leaf is an int value already in S; an inner node is
# (op, left, right, value).


# --------------------------------------------------------------------------- #
# Machine: register file + program emission
# --------------------------------------------------------------------------- #
@dataclass
class Machine:
    puzzle: Puzzle
    regs: list = field(default_factory=list)
    where: dict = field(default_factory=dict)  # value -> register
    last_use: list = field(default_factory=list)
    program: list = field(default_factory=list)
    remaining: set = field(default_factory=set)
    clock: int = 0

    def __post_init__(self):
        n = self.puzzle.registers
        self.regs = [None] * n
        self.last_use = [-1] * n
        for k, v in enumerate(self.puzzle.starting_values):
            self.regs[k] = v
            self.where.setdefault(v, k)
        self.remaining = set(self.puzzle.targets) - set(self.puzzle.starting_values)

    @property
    def values(self) -> set:
        return set(self.where)

    def _touch(self, r):
        self.clock += 1
        self.last_use[r] = self.clock

    def _free_register(self, pinned: set) -> int:
        for r, v in enumerate(self.regs):
            if v is None:
                return r
        best, best_t = None, None
        for r, v in enumerate(self.regs):
            if v in pinned:
                continue
            if best is None or self.last_use[r] < best_t:
                best, best_t = r, self.last_use[r]
        if best is None:
            raise RuntimeError("all registers pinned")
        return best

    def emit(self, op: str, a: int, b: int, pinned: set) -> int:
        ra, rb = self.where[a], self.where[b]
        if op == "+":
            v = a + b
        elif op == "-":
            v = a - b
        elif op == "*":
            v = a * b
        else:
            assert a % b == 0
            v = a // b
        assert 0 < v <= self.puzzle.value_limit, (op, a, b, v)
        if v in self.where:  # already present: nothing to do
            self._touch(self.where[v])
            return v
        d = self._free_register(pinned | {a, b})
        old = self.regs[d]
        if old is not None and self.where.get(old) == d:
            del self.where[old]
            # value may still live in another register
            for r2, v2 in enumerate(self.regs):
                if v2 == old and r2 != d:
                    self.where[old] = r2
                    break
        self.regs[d] = v
        self.where[v] = d
        self._touch(ra)
        self._touch(rb)
        self._touch(d)
        self.program.append((op, ra, rb, d))
        self.remaining.discard(v)
        return v

    def emit_tree(self, node) -> int:
        """Emit an expression DAG. Values stay pinned only while still needed."""
        uses: dict[int, int] = {}
        seen: set[int] = set()

        def count(n):
            if isinstance(n, int) or n[3] in seen:
                return
            seen.add(n[3])
            for child in (n[1], n[2]):
                cv = child if isinstance(child, int) else child[3]
                uses[cv] = uses.get(cv, 0) + 1
                count(child)

        count(node)
        pinned = {v for v in uses if v in self.where}  # leaves
        return self._emit(node, pinned, uses)

    def _emit(self, node, pinned: set, uses: dict) -> int:
        if isinstance(node, int):
            assert node in self.where, node
            return node
        op, left, right, value = node
        if value in self.where:  # shared sub-expression already computed
            return value
        a = self._emit(left, pinned, uses)
        pinned.add(a)
        b = self._emit(right, pinned, uses)
        pinned.add(b)
        v = self.emit(op, a, b, pinned)
        for c in (a, b):
            uses[c] -= 1
            if uses[c] <= 0:
                pinned.discard(c)
        if uses.get(v, 0) > 0:
            pinned.add(v)
        return v


# --------------------------------------------------------------------------- #
# Planner
# --------------------------------------------------------------------------- #
class Planner:
    def __init__(self, S: set, limit: int, budget: int = 3000, beam: int = 3):
        self.S = S
        self.Sl = sorted(S)
        self.limit = limit
        self.budget = budget
        self.beam = beam
        self.memo: dict[int, tuple[int, object]] = {}
        # all one-step values: value -> node
        P: dict[int, tuple] = {}
        Sl = self.Sl
        for i, a in enumerate(Sl):
            for b in Sl[i:]:
                for op, v in (("+", a + b), ("*", a * b)):
                    if v <= limit and v not in S and v not in P:
                        P[v] = (op, b, a, v)
                if b > a:
                    v = b - a
                    if v not in S and v not in P:
                        P[v] = ("-", b, a, v)
                    if b % a == 0:
                        v = b // a
                        if v not in S and v not in P:
                            P[v] = ("/", b, a, v)
                elif a == b and 1 not in S and 1 not in P:
                    P[1] = ("/", a, a, 1)
        self.P = P
        self.logbase = math.log2(max(3, max(S)))

    def h(self, m: int) -> float:
        if m in self.S:
            return 0.0
        if m in self.P:
            return 1.0
        return 1.5 + 2.0 * math.log2(m + 1) / self.logbase

    def two_step(self, t: int):
        P, S, limit = self.P, self.S, self.limit
        for c in self.Sl:
            x = t - c
            if x > 0 and x in P:
                return ("+", P[x], c, t)
            x = t + c
            if x <= limit and x in P:
                return ("-", P[x], c, t)
            x = c - t
            if x > 0 and x in P:
                return ("-", c, P[x], t)
            if t % c == 0:
                x = t // c
                if x in P:
                    return ("*", P[x], c, t)
            x = t * c
            if x <= limit and x in P:
                return ("/", P[x], c, t)
            if c % t == 0:
                x = c // t
                if x in P:
                    return ("/", c, P[x], t)
        # x op x  (doubling / squaring of a one-step value)
        if t % 2 == 0 and t // 2 in P:
            x = P[t // 2]
            return ("+", x, x, t)
        r = math.isqrt(t)
        if r * r == t and r in P:
            x = P[r]
            return ("*", x, x, t)
        return None

    def plan(self, t: int):
        if t in self.S:
            return t
        if t in self.P:
            return self.P[t]
        node = self.two_step(t)
        if node is not None:
            return node
        return self._search(t)[1]

    def _search(self, n: int, depth: int = 0):
        if n in self.S:
            return 0, n
        if n in self.P:
            return 1, self.P[n]
        if n in self.memo:
            return self.memo[n]
        if depth > 200:
            raise RecursionError("search depth cap")
        self.budget -= 1
        cands = []
        h = self.h
        limit = self.limit
        for a in self.Sl:
            if a < n:
                d = n - a
                if d <= n // 2 or d in self.S or d in self.P:
                    cands.append((1 + h(d), "add", a, d))
                if a >= 2:
                    q, r = divmod(n, a)
                    if q >= 2:
                        cands.append((h(q) + 1 + (0 if r == 0 else 1 + h(r)), "mul", a, (q, r)))
                        if r and a * (q + 1) <= limit:
                            s = a - r
                            cands.append((h(q + 1) + 2 + h(s), "mulsub", a, (q + 1, s)))
            elif a > n:
                d = a - n
                if d <= n // 2 or d in self.S or d in self.P:
                    cands.append((1 + h(d), "sub", a, d))
        # always-available fallbacks: halving / +1 (guarantee termination)
        if n % 2 == 0:
            cands.append((h(n // 2) + 1, "dbl", None, n // 2))
        elif n > 1:
            one = 0 if 1 in self.S else 1
            cands.append((h(n - 1) + 1 + one, "inc", None, n - 1))
        cands.sort(key=lambda c: c[0])
        k = self.beam if self.budget > 0 else 1
        best = None
        for _, kind, a, arg in cands[:k]:
            if kind == "dbl":
                c, sub = self._search(arg, depth + 1)
                cost, node = c + 1, ("+", sub, sub, n)
            elif kind == "inc":
                c, sub = self._search(arg, depth + 1)
                c1, n1 = self._search(1, depth + 1)
                cost, node = c + c1 + 1, ("+", sub, n1, n)
            elif kind == "add":
                c, sub = self._search(arg, depth + 1)
                cost, node = c + 1, ("+", a, sub, n)
            elif kind == "sub":
                c, sub = self._search(arg, depth + 1)
                cost, node = c + 1, ("-", a, sub, n)
            elif kind == "mul":
                q, r = arg
                cq, nq = self._search(q, depth + 1)
                prod = ("*", nq, a, a * q) if r else ("*", nq, a, n)
                if r:
                    cr, nr = self._search(r, depth + 1)
                    cost, node = cq + cr + 2, ("+", prod, nr, n)
                else:
                    cost, node = cq + 1, prod
            else:  # mulsub
                q, s = arg
                cq, nq = self._search(q, depth + 1)
                cs, ns = self._search(s, depth + 1)
                cost, node = cq + cs + 2, ("-", ("*", nq, a, a * q), ns, n)
            if best is None or cost < best[0]:
                best = (cost, node)
        self.memo[n] = best
        return best


# --------------------------------------------------------------------------- #
# Driver
# --------------------------------------------------------------------------- #
def solve(puzzle: Puzzle, budget: int = 3000, beam: int = 3) -> Program:
    m = Machine(puzzle)
    if max(puzzle.starting_values) < 2 and puzzle.value_limit >= 2:  # only 1s: make a 2 so radix steps exist
        one = puzzle.starting_values[0]
        m.emit("+", one, one, set())

    order = sorted(m.remaining)
    while m.remaining:
        S = m.values
        planner = Planner(S, puzzle.value_limit, budget=budget, beam=beam)
        # cheapest-first: take any target reachable in one step
        quick = [t for t in order if t in m.remaining and t in planner.P]
        if quick:
            for t in quick:
                if t in m.remaining:
                    node = Planner(m.values, puzzle.value_limit, budget=budget, beam=beam).plan(t)
                    m.emit_tree(node)
            continue
        t = next(t for t in order if t in m.remaining)
        node = planner.plan(t)
        m.emit_tree(node)
    return m.program
