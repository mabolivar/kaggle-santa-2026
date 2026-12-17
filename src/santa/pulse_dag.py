"""Joint regrowth of dependency-DAG neighbourhoods with the exact helper oracle (plan U3,
"rescheduling connected dependency cones"; heuristic neighbourhood, exact inside it).

Program -> value DAG (path_relinking.lift: value -> (op, a, b)). A neighbourhood N is a set of
seed nodes plus their private operand cones (operands all of whose users are in N, not targets).

  obligations D = {v in N : v is a target or has a user outside N}
  pool        A = starts + every kept value that is not a descendant of N (keeps the DAG acyclic)
  budget      |N| - 1 writes, i.e. k = |N| - 1 - |D| paid helpers

The relaxed oracle decides whether D can be produced from A with <= k helpers (k = 0, 1 by a
specialised path on a pool-wide recipe index, k = 2 by santa.helper_pulse.decide under a time
cap). A witness replaces N in the DAG; santa.virtual_registers.squeeze allocates the 48
registers and the program is replayed with check_program. Only verified shorter programs are
accepted. "Proved" here is local: the neighbourhood cannot be rebuilt cheaper from this pool.
"""
from __future__ import annotations

import random
import time
from collections import defaultdict

from .arithmetic import close, enumerate_recipes, one_step_inverse
from .helper_pulse import decide
from .io import Program, Puzzle
from .path_relinking import lift
from .pulse_types import FEASIBLE, INFEASIBLE, Limits, Query
from .verify import check_program
from .virtual_registers import squeeze


class DagState:
    def __init__(self, puzzle: Puzzle, program: Program):
        self.puzzle = puzzle
        self.program = program
        self.defs, self.pos = lift(puzzle, program)
        self.starts = frozenset(puzzle.starting_values)
        self.targets = frozenset(puzzle.targets) - self.starts
        # keep only values needed for targets (lift keeps dead writes too)
        need = set()
        stack = [t for t in self.targets]
        while stack:
            v = stack.pop()
            if v in need or v in self.starts:
                continue
            need.add(v)
            _, a, b = self.defs[v]
            stack += [a, b]
        self.defs = {v: d for v, d in self.defs.items() if v in need}
        self.users = defaultdict(set)
        for v, (_, a, b) in self.defs.items():
            self.users[a].add(v)
            self.users[b].add(v)
        self.nodes = sorted(self.defs, key=lambda v: self.pos[v])
        self._index = None

    @property
    def index(self):
        """One-step recipe index over every held value (superset of any neighbourhood pool)."""
        if self._index is None:
            self._index = enumerate_recipes(self.starts | frozenset(self.defs), self.puzzle.value_limit)
        return self._index

    def neighbourhood(self, seeds, cap=12):
        N = set(seeds)
        changed = True
        while changed and len(N) < cap:
            changed = False
            for v in list(N):
                _, a, b = self.defs[v]
                for x in (a, b):
                    if x in N or x in self.starts or x in self.targets:
                        continue
                    if self.users[x] <= N and len(N) < cap:
                        N.add(x)
                        changed = True
        return N

    def descendants(self, N):
        out = set()
        stack = list(N)
        while stack:
            v = stack.pop()
            for u in self.users[v]:
                if u not in out:
                    out.add(u)
                    stack.append(u)
        return out - set(N)

    def obligations(self, N):
        return frozenset(v for v in N if v in self.targets or (self.users[v] - N))


def _decide_fast(A, D, k, idx, limit, lim):
    """k in {0, 1}: relaxed decision using a superset index filtered to pool A. Returns
    ('feasible', recipes) | ('infeasible', None)."""
    A1, pre = close(A, D, limit)
    if D <= A1:
        return FEASIBLE, pre
    if k == 0:
        return INFEASIBLE, None
    seen = set()
    for t in sorted(D - A1):
        for h in sorted(one_step_inverse(t, A1, limit)):
            if h in seen:
                continue
            seen.add(h)
            lim.tick()
            r = None
            for w in idx.by_result.get(h, ()):
                if w.left in A1 and w.right in A1:
                    r = w
                    break
            if r is None:
                # h may be a pair result over values new in A1 (closure products): check directly
                from .arithmetic import produce
                if h in A1:
                    continue
                r = produce(h, A1, limit)
                if r is None:
                    continue
            A2, recs = close(A1 | {h}, D, limit)
            if D <= A2:
                return FEASIBLE, pre + (r,) + recs
    return INFEASIBLE, None


def try_neighbourhood(st: DagState, N, lim: Limits, kmax=1, k2_seconds=0.5, stats=None):
    """Returns a verified shorter program or None; updates stats."""
    pz = st.puzzle
    D = st.obligations(N)
    k = len(N) - 1 - len(D)
    if k < 0:
        return None
    stats["tried"] += 1
    stats.setdefault("by_k", {}).setdefault(k, 0)
    stats["by_k"][k] += 1
    if k > kmax:
        stats["skipped_k"] += 1
        return None
    bad = set(N) | st.descendants(N)
    A = frozenset(v for v in st.starts | frozenset(st.defs) if v not in bad)
    if k <= 1:
        status, recs = _decide_fast(A, D, k, st.index, pz.value_limit, lim)
    else:
        q = Query(A, D, D, pz.value_limit)
        sub = Limits(deadline=min(lim.deadline, time.monotonic() + k2_seconds))
        d = decide(q, k, sub)
        status, recs = d.status, d.recipes
    if status == INFEASIBLE:
        stats["proved"] += 1
        return None
    if status != FEASIBLE:
        stats["unknown"] += 1
        return None
    defs = {v: d for v, d in st.defs.items() if v not in N}
    pos = dict(st.pos)
    p0 = min(st.pos[v] for v in N)
    for i, r in enumerate(recs):
        defs[r.result] = (r.op, r.left, r.right)
        pos[r.result] = p0 - 1 + (i + 1) / (len(recs) + 1)
    prog = squeeze(pz, defs, pos)
    if prog is None:
        stats["sched_fail"] += 1
        return None
    try:
        check_program(pz, prog)
    except Exception:  # noqa: BLE001
        stats["replay_fail"] += 1
        return None
    if len(prog) >= len(st.program):
        stats["no_gain_after_alloc"] += 1
        return None
    return [tuple(i) for i in prog]


def improve(puzzle: Puzzle, program: Program, time_limit: float = 2.0, seed: int = 1,
            cap: int = 12, kmax: int = 1, k2_seconds: float = 0.5, stats: dict | None = None):
    t_end = time.monotonic() + time_limit
    rng = random.Random(seed)
    best = [tuple(i) for i in program]
    check_program(puzzle, best)
    stats = stats if stats is not None else {}
    for key in ("tried", "proved", "unknown", "skipped_k", "sched_fail", "replay_fail",
                "no_gain_after_alloc", "accepted", "saved"):
        stats.setdefault(key, 0)
    st = DagState(puzzle, best)
    seen = set()
    stale = 0
    while time.monotonic() < t_end and stale < 4000:
        nodes = st.nodes
        if not nodes:
            break
        u = rng.choice(nodes)
        seeds = {u}
        # related second seed: a sibling (shares an operand) or a co-operand of a user
        if rng.random() < 0.7:
            _, a, b = st.defs[u]
            rel = set()
            for x in (a, b):
                rel |= st.users[x]
            for w in st.users[u]:
                _, c, d = st.defs[w]
                rel |= {c, d}
            rel = [v for v in rel if v in st.defs and v != u]
            if rel:
                seeds.add(rng.choice(rel))
                if rng.random() < 0.3:
                    seeds.add(rng.choice(rel))
        N = frozenset(st.neighbourhood(seeds, cap))
        if N in seen:
            stale += 1
            continue
        seen.add(N)
        lim = Limits(deadline=t_end)
        try:
            prog = try_neighbourhood(st, N, lim, kmax, k2_seconds, stats)
        except Exception as e:  # noqa: BLE001  (budget or unexpected) - keep incumbent
            if type(e).__name__ != "BudgetExceeded":
                stats["errors"] = stats.get("errors", 0) + 1
                stats["last_error"] = repr(e)
            break
        if prog is not None:
            stats["accepted"] += 1
            stats["saved"] += len(best) - len(prog)
            best = prog
            st = DagState(puzzle, best)
            seen = set()
            stale = 0
    check_program(puzzle, best)
    return best
