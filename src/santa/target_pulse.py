"""Target-first (reverse) Pulse over demand sets (research brief 2026-12-16-2315).

Exact model (unlimited retention). S = starts, D = outstanding demands (values absent from S).
A reverse arc picks a possible last write v in D and a legal recipe v = a op b; its
predecessor needs D' = (D - {v}) | ({a, b} - S). Each arc costs one instruction; D empty is the
base case; with b writes left |D| > b is impossible.

exact_search(starts, goals, limit, cap, **switches) -> (writes | None, recipes, stats)

Switches (each isolated so it can be benchmarked on/off):
  order        expand children with fewer demands first
  join=j       one forward prefix of <= j writes covering the whole demand set closes the
               branch; decided by the exact U2 oracle (min writes = |D| + helpers), so a hit
               carries a witness. Never unions different prefix labels.
  bound        with left <= j, a certified miss of the join oracle cuts (budget-indexed bound)
  elementary   reject a demand set already on the active reverse path (path-dependent)
  rollback     D0 -> D1 -> D2 with D0 <= D2: skip the detour (path-dependent)
  memo         cache failures per demand set; only *clean* failures are cached: a subtree that
               saw any path-dependent cut is incomplete and never recorded
  dominance    (needs memo) subset index over the same clean failures: a completely excluded
               (D, b) rejects (E, r) whenever D <= E and r <= b. The converse is unsafe ({2},
               limit 10: {1,4} needs 2 writes, each singleton 1). Pass `index=SubsetIndex(...)`
               to inspect or reuse it; it is bound to (starts, limit).
Recipes: every legal recipe of v over 1..limit (tiny limits only; complete).
"""
from __future__ import annotations

import time
from collections import Counter
from functools import lru_cache

from .helper_pulse import decide
from .pulse_types import FEASIBLE, INFEASIBLE, Limits, Query, Recipe


def all_recipes(v: int, limit: int):
    """Every legal recipe producing v with operands in 1..limit (complete; O(limit))."""
    out = []
    for a in range(1, v // 2 + 1):          # a + b = v, a <= b
        out.append(Recipe("+", a, v - a, v))
    for b in range(1, limit - v + 1):       # a - b = v
        out.append(Recipe("-", v + b, b, v))
    d = 1
    while d * d <= v:                       # a * b = v, a <= b
        if v % d == 0:
            out.append(Recipe("*", d, v // d, v))
        d += 1
    for b in range(1, limit // v + 1):      # a / b = v
        out.append(Recipe("/", v * b, b, v))
    return out


class SubsetIndex:
    """Unconditional exclusions (D, b): no program from `starts` under `limit` produces every
    value of D within b writes. Superset queries only. Bucketed by min(D): every stored D <= E has
    its minimum in E, so a lookup scans only the buckets of E's elements."""

    def __init__(self, starts, limit):
        self.key = (frozenset(starts), limit)
        self.best = {}        # D -> largest excluded budget
        self.buckets = {}     # min(D) -> list of D
        self.checks = 0

    def add(self, D, b):
        if not D:
            raise ValueError("the empty demand set is never excluded")
        old = self.best.get(D)
        if old is None:
            self.buckets.setdefault(min(D), []).append(D)
        if old is None or b > old:
            self.best[D] = b

    def dominated(self, E, r):
        """Some stored D <= E with budget >= r (E itself included)."""
        best = self.best
        if best.get(E, -1) >= r:
            return E
        for x in E:
            for D in self.buckets.get(x, ()):
                self.checks += 1
                if best[D] >= r and D <= E:
                    return D
        return None

    def __len__(self):
        return len(self.best)


class _Found(Exception):
    def __init__(self, recipes):
        self.recipes = recipes


def exact_search(starts, goals, limit, cap, *, order=False, join=0, bound=False,
                 elementary=False, rollback=False, memo=True, limits: Limits | None = None,
                 dominance=False, index: SubsetIndex | None = None):
    S = frozenset(starts)
    if dominance and not memo:
        raise ValueError("dominance stores the clean failures that memo records")
    if index is not None:
        if index.key != (S, limit):
            raise ValueError("SubsetIndex bound to other starts or limit")
        dominance = True
    elif dominance:
        index = SubsetIndex(S, limit)
    clock = time.perf_counter
    need0 = frozenset(goals) - S
    stats = Counter()
    limits = limits or Limits()
    recipes = lru_cache(maxsize=None)(lambda v: tuple(all_recipes(v, limit)))
    join_cache: dict = {}

    def join_cost(D, left):
        """Exact relaxed min writes to cover D from S if <= min(join, left), else None; also
        returns whether the miss is certified (complete decision)."""
        j = min(join, left)
        k = j - len(D)
        if k < 0:
            return None, True
        key = (D, k)
        if key in join_cache:
            return join_cache[key]
        q = Query(S, D, D, limit)
        d = decide(q, k, limits)
        if d.status == FEASIBLE:
            res = (d.recipes, True)
        else:
            res = (None, d.status == INFEASIBLE)
        join_cache[key] = res
        return res

    excluded: dict = {}

    def exclude(D, left):
        excluded[D] = max(excluded.get(D, -1), left)
        if dominance:
            index.add(D, left)

    def visit(D, left, path, parent):
        """Returns clean flag; raises _Found on success."""
        stats["calls"] += 1
        limits.tick()
        if not D:
            raise _Found(())
        if len(D) > left:
            return True
        if elementary and D in path:
            stats["elementary_cuts"] += 1
            return False
        if memo and excluded.get(D, -1) >= left:
            stats["memo_hits"] += 1
            return True
        if dominance:
            t = clock()
            hit = index.dominated(D, left)
            stats["lookup_ns"] += int((clock() - t) * 1e9)
            stats["lookups"] += 1
            if hit is not None:
                stats["dominance_hits"] += 1
                return True
        if join:
            recs, certified = join_cost(D, left)
            if recs is not None:
                stats["joins"] += 1
                raise _Found(tuple(recs))
            if bound and left <= join and certified:
                stats["prefix_cuts"] += 1
                if memo:
                    exclude(D, left)
                return True
        stats["expanded"] += 1
        clean = True
        children = []
        for v in sorted(D):
            for r in recipes(v):
                prev = (D - {v}) | (frozenset((r.left, r.right)) - S)
                if rollback and parent is not None and parent <= prev:
                    stats["rollback"] += 1
                    clean = False
                    continue
                children.append((len(prev), r.result, r, prev))
        if order:
            children.sort(key=lambda c: c[0])
        npath = path | {D} if elementary else path
        for _, _, r, prev in children:
            try:
                c = visit(prev, left - 1, npath, D)
            except _Found as f:
                raise _Found(f.recipes + (r,))
            clean = clean and c
        if memo and clean:
            exclude(D, left)
        return clean

    for budget in range(len(need0), cap + 1):
        try:
            visit(need0, budget, frozenset(), None)
        except _Found as f:
            if dominance:
                stats["index_size"] = len(index)
                stats["index_checks"] = index.checks
            return budget, _dedup(f.recipes), stats
    if dominance:
        stats["index_size"] = len(index)
        stats["index_checks"] = index.checks
    return None, (), stats


def _dedup(recipes):
    out, seen = [], set()
    for r in recipes:
        if r.result not in seen:
            seen.add(r.result)
            out.append(r)
    return tuple(out)


# =========================================================================== #
# Large-instance target-first constructor (heuristic recipe generator, exact pieces kept)
# =========================================================================== #
import heapq  # noqa: E402
import random  # noqa: E402
import time  # noqa: E402

from .verify import check_program  # noqa: E402


def _bits(x):
    return x.bit_length()


class Gen:
    """Shared reverse recipe generator (the controls' family: v = a op b over the pool,
    v = u*q, u + r, u*q + r, u*(q+1) - s with u from demands or starts). Heuristic: it
    restricts predecessors; misses prove nothing. Score = phi progress per instruction."""

    def __init__(self, p, theta, cap, xw=0.5, K=3):
        self.S = frozenset(p.starting_values)
        self.limit = p.value_limit
        self.theta = theta
        self.cap = cap
        self.xw = xw
        self.K = K
        self.calls = 0

    def phi(self, x):
        return max(0, _bits(x) - self.theta)

    def cands(self, v, D):
        """Top-K (score, cost, fresh_new, macro_steps) reductions of demand v."""
        self.calls += 1
        S, limit, phi = self.S, self.limit, self.phi
        pool = sorted(u for u in (D | S) if u < v)
        ps = set(pool)
        out = []
        for a in pool:                                   # direct joins: no new demand
            if a * 2 > v:
                break
            if (v - a) in ps:
                out.append((1e9, 1, (), ((v, "+", v - a, a),)))
                break
        for a in pool:
            if a < 2 or a * a > v:
                continue
            if v % a == 0 and (v // a) in ps:
                out.append((1e9, 1, (), ((v, "*", v // a, a),)))
                break
        if out:
            return out[:1]
        room = self.cap - (len(D) - 1)
        for u in pool:
            if u < 2:
                continue
            q, r = divmod(v, u)
            opts = []
            if r == 0:
                opts.append((1, (q,), ((v, "*", u, q),)))
            elif q == 1:
                opts.append((1, (r,), ((v, "+", u, r),)))
            else:
                opts.append((2, (q, r), ((q * u, "*", u, q), (v, "+", q * u, r))))
            if r and (q + 1) * u <= limit:
                opts.append((2, (q + 1, u - r), (((q + 1) * u, "*", u, q + 1),
                                                 (v, "-", (q + 1) * u, u - r))))
            for cost, new, steps in opts:
                fresh = tuple(sorted({x for x in new if x not in ps}))
                if len(fresh) > room:
                    continue
                add = sum(phi(x) for x in fresh)
                small = sum(1 for x in fresh if phi(x) == 0)
                sc = (phi(v) - add) / (cost + self.xw * small)
                out.append((sc, cost, fresh, steps))
        out.sort(key=lambda c: -c[0])
        return out[: self.K]


class Node:
    __slots__ = ("D", "g", "steps", "depth")

    def __init__(self, D, g, steps, depth):
        self.D, self.g, self.steps, self.depth = D, g, steps, depth


def _children(gen, node, look):
    big = sorted((d for d in node.D if _bits(d) > gen.theta), reverse=True)[:look]
    out = []
    for v in big:
        for sc, cost, fresh, steps in gen.cands(v, node.D):
            D2 = (node.D - {v}) | (frozenset(fresh) - gen.S)
            out.append((sc, Node(D2, node.g + cost, (node.steps, steps), node.depth + 1)))
    out.sort(key=lambda c: -c[0])
    return out


def _terminal(gen, node):
    return all(_bits(d) <= gen.theta for d in node.D)


def _fwd(steps):
    """Linked macro list (root-side first) -> forward order step list."""
    macros = []
    while steps:
        steps, m = steps
        macros.append(m)
    out = []
    for m in macros:                 # deepest reduction first in forward order
        out.extend(m)
    return out


class Constructor:
    """Anytime target-first search. Every candidate is completed with bd_mitm.complete (the
    controls' routine) or, with `join`, by an exact U2 prefix covering all residual demands,
    then replayed with check_program."""

    def __init__(self, p, theta=4, cap=40, xw=0.5, K=3, look=2, join=0, join_seconds=0.05,
                 deadline=None, stats=None, join_total=0):
        self.p = p
        self.gen = Gen(p, theta, cap, xw, K)
        self.look = look
        self.join = join                # extra-helper budget: prefix has <= |R| + join writes
        self.join_total = join_total    # total-write budget: prefix has <= join_total writes
        self.join_seconds = join_seconds
        self.deadline = deadline or float("inf")
        self.best = None
        self.stats = stats if stats is not None else Counter()
        self.rate = None
        self.t0 = time.monotonic()
        self.first_feasible = None
        self.best_found = None

    def out_of_time(self):
        return time.monotonic() > self.deadline

    def h(self, D):
        return sum(self.gen.phi(d) for d in D) / (self.rate or 4.0)

    # ---------------------------------------------------------------- completion
    def complete(self, node):
        from .bd_mitm import complete as bd_complete
        fwd = _fwd(node.steps)
        R = {d for d in node.D if d not in self.gen.S}
        prog = None
        if (self.join or self.join_total) and R:
            prog = self._join(R, fwd)
        if prog is None:
            self.stats["completions"] += 1
            try:
                prog = bd_complete(self.p, set(R), fwd)
            except Exception:  # noqa: BLE001
                self.stats["complete_fail"] += 1
                return None
        check_program(self.p, prog)
        if self.best is None or len(prog) < len(self.best):
            self.best = [tuple(i) for i in prog]
            self.stats["improvements"] += 1
            self.best_found = round(time.monotonic() - self.t0, 3)
            if self.first_feasible is None:
                self.first_feasible = round(time.monotonic() - self.t0, 3)
        return len(prog)

    def join_helpers(self, R):
        """Paid-helper allowance k passed to U2 for residual set R, or None to skip.
        join_total=r: k = r - |R| (the |R| residual writes are mandatory), skipped when negative.
        join=j (extra-helper budget): k = j, i.e. up to |R| + j prefix writes."""
        if self.join_total:
            k = self.join_total - len(R)
            return k if k >= 0 else None
        return self.join

    def _join(self, R, fwd):
        """Start-pool join (not a live two-frontier join): one forward prefix from the starts
        covering every residual demand, decided exactly by U2 with join_helpers(R) paid helpers.
        Replaces the planner completion when it succeeds."""
        from .bd_mitm import complete as bd_complete
        R = frozenset(R)
        k = self.join_helpers(R)
        if k is None:
            self.stats["join_skipped_negative"] += 1
            return None
        q = Query(self.gen.S, R, R, self.p.value_limit)
        lim = Limits(deadline=min(self.deadline, time.monotonic() + self.join_seconds))
        d = decide(q, k, lim)
        self.stats["join_queries"] += 1
        if d.status != FEASIBLE:
            self.stats["join_miss_certified" if d.status == INFEASIBLE else "join_unknown"] += 1
            return None
        self.stats["join_hits"] += 1
        pre = [(r.result, r.op, r.left, r.right) for r in d.recipes]
        try:
            return bd_complete(self.p, set(), pre + fwd)
        except Exception:  # noqa: BLE001
            self.stats["join_complete_fail"] += 1
            return None

    # ---------------------------------------------------------------- rollouts
    def rollout(self, node, rng=None, eps=0.0):
        """Greedy (optionally randomised) descent to a terminal node, then complete."""
        n = node
        while not _terminal(self.gen, n):
            ch = _children(self.gen, n, self.look)
            if not ch:
                self.stats["dead_ends"] += 1
                return None, n
            if rng is not None and eps and rng.random() < eps and len(ch) > 1:
                n = rng.choice(ch[:3])[1]
            else:
                n = ch[0][1]
        L = self.complete(n)
        return L, n

    def root(self):
        D = frozenset(self.p.targets) - self.gen.S
        return Node(D, 0, None, 0)

    def calibrate(self):
        """First greedy rollout: incumbent and puzzle-adaptive phi-per-instruction rate."""
        r = self.root()
        L, term = self.rollout(r)
        tot = sum(self.gen.phi(d) for d in r.D)
        if term is not None and term.g:
            self.rate = max(1.0, (tot - sum(self.gen.phi(d) for d in term.D)) / term.g)
        return L


def tf_construct(p, mode="pulse", seconds=2.0, seed=1, theta=4, cap=40, look=2, K=3, width=6,
                 pause=2, join=0, early=True, alpha=1.0, stats=None, join_total=0, cuts=True,
                 reopen=False):
    """Target-first program from starts and targets only. Modes:
    greedy   repeated randomised greedy rollouts (restarts)
    beam     layer beam on f = g + h(D), width `width`; terminals completed
    dfs      Pulse DFS: children best-first, prune g + alpha*h >= U, early completion of each
             first child chain (rollout) updates U
    queue    Pulse with pauses: dive `pause` macro reductions (one reduction may emit two
             writes), park frontier in a heap on g + alpha*h, resume the best; `early`
             completes each resumed node by rollout
    promise  best-first (queue with pause=1)
    Queue switches: cuts=False uses g + alpha*h only to order the heap (no incumbent cut at
    insertion or pop); reopen=True keeps the best g per demand set D and re-inserts a cheaper
    arrival (stale heap entries are skipped) instead of first-seen D. Both stay heuristic.
    Returns a verified program (never None unless even the first rollout failed)."""
    st = stats if stats is not None else Counter()
    deadline = time.monotonic() + seconds
    c = Constructor(p, theta=theta, cap=cap, look=look, K=K, join=join, deadline=deadline, stats=st,
                    join_total=join_total)
    rng = random.Random(seed)
    c.calibrate()
    U = lambda: len(c.best) if c.best else float("inf")  # noqa: E731
    if mode == "greedy":
        while not c.out_of_time():
            c.rollout(c.root(), rng, eps=0.3)
            st["rollouts"] += 1
    elif mode == "beam":
      w = width
      while not c.out_of_time():             # anytime: widen and rerun while time remains
        width = w
        st["beam_runs"] += 1
        layer = [c.root()]
        while layer and not c.out_of_time():
            nxt = {}
            for n in layer:
                if _terminal(c.gen, n):
                    c.complete(n)
                    continue
                for _, ch in _children(c.gen, n, c.look):
                    f = ch.g + alpha * c.h(ch.D)
                    if ch.D not in nxt or nxt[ch.D][0] > f:
                        nxt[ch.D] = (f, ch)
                if c.out_of_time():
                    break
            layer = [x[1] for x in sorted(nxt.values(), key=lambda x: x[0])[:width]]
            st["layers"] += 1
        w *= 2
    elif mode == "dfs":
        def dive(n):
            if c.out_of_time():
                return
            st["dfs_nodes"] += 1
            if n.g + alpha * c.h(n.D) >= U():
                st["bound_cuts"] += 1
                return
            if _terminal(c.gen, n):
                c.complete(n)
                return
            for _, ch in _children(c.gen, n, c.look):
                dive(ch)
        import sys
        sys.setrecursionlimit(max(10000, sys.getrecursionlimit()))
        dive(c.root())
    elif mode in ("queue", "promise"):
        P = 1 if mode == "promise" else pause
        root = c.root()
        heap = [(0.0, 0, root)]
        tick = 1
        best_g = {}   # first-seen mode: g of the first arrival; reopen mode: best g
        while heap and not c.out_of_time():
            f, _, n = heapq.heappop(heap)
            if reopen and n.g > best_g.get(n.D, n.g):
                st["stale_pops"] += 1
                continue
            if cuts and f >= U():
                st["bound_cuts"] += 1
                st["pop_cuts"] += 1
                continue
            st["pops"] += 1
            if early and n.depth:
                c.rollout(n)
                st["early_completions"] += 1
            frontier = [n]
            for _ in range(P):
                nxt = []
                for m in frontier:
                    if _terminal(c.gen, m):
                        c.complete(m)
                        continue
                    nxt.extend(ch for _, ch in _children(c.gen, m, c.look))
                frontier = nxt
            for m in frontier:
                old = best_g.get(m.D)
                if old is not None:
                    if m.g >= old:
                        st["dup_arrivals"] += 1
                        continue
                    if not reopen:
                        st["rejected_cheaper"] += 1     # first-seen D suppresses a cheaper route
                        continue
                    st["reopens"] += 1
                best_g[m.D] = m.g
                fm = m.g + alpha * c.h(m.D)
                if cuts and fm >= U():
                    st["insert_cuts"] += 1
                    continue
                heapq.heappush(heap, (fm, tick, m))
                tick += 1
            st["pauses"] += 1
    else:
        raise ValueError(mode)
    st["gen_calls"] = c.gen.calls
    st["first_feasible_s"] = c.first_feasible
    st["best_found_s"] = c.best_found
    return c.best
