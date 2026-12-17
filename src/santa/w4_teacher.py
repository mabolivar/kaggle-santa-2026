"""Wave 4 T: exact Pulse as an opt-in correction teacher (stem w4_teacher).

Wraps `bidir_pulse.bidir_exact` (tiny, relaxed, unlimited registers) and `helper_pulse.decide` (real values, fixed
windows) with explicit proof statuses, scope fields and caches keyed by objective, state, cap and solver version.
Never changes a solver, a default or the contract. Relaxed numbers are never physical regret.

Statuses (contract PROOF): EXACT, BOUNDED, INFEASIBLE_PROVEN, UNKNOWN.
  EXACT             lower == upper and a replay-verified witness attains upper
  BOUNDED           lower <= optimum (cap+1 after a clean failed cap), upper maybe None or a verified witness
  INFEASIBLE_PROVEN a goal lies outside the independent value closure of the starts (a proof independent of any cap)
  UNKNOWN           interrupted or witness failed verification; never cached, never reused as a certificate
"""
from __future__ import annotations

import hashlib
import itertools
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from . import w4_contract as C
from .bidir_pulse import bidir_exact
from .pulse_types import BudgetExceeded, Limits, Recipe, replay_recipes

EXACT, BOUNDED, INFEAS, UNKNOWN = "EXACT", "BOUNDED", "INFEASIBLE_PROVEN", "UNKNOWN"
OBJ_RELAXED = "relaxed_min_writes"


def _file_sha(name: str) -> str:
    return hashlib.sha256((Path(__file__).parent / name).read_bytes()).hexdigest()[:8]


def solver_version() -> str:
    return f"w4t1+bidir{_file_sha('bidir_pulse.py')}+helper{_file_sha('helper_pulse.py')}"


SOLVER_VERSION = solver_version()


def content_key(values, remaining_goals, limit, scope) -> str:
    """Path-independent join key: (sorted values, sorted remaining goals, value limit, scope)."""
    return C.sha({"values": sorted(int(v) for v in values), "remaining": sorted(int(v) for v in remaining_goals),
                  "limit": int(limit), "scope": scope})[:16]


# ------------------------------------------------------------------------------------------ independent reference
def _results(vals, limit):
    out = set()
    for a in vals:
        for b in vals:
            for v in (a + b, a - b, a * b, (a // b if a % b == 0 else 0)):
                if 0 < v <= limit:
                    out.add(v)
    return out


def value_closure(starts, limit):
    cur = set(starts)
    while True:
        nxt = cur | _results(cur, limit)
        if nxt == cur:
            return frozenset(cur)
        cur = nxt


def bfs_min_writes(avail, goals, limit, max_depth=None):
    """Independent BFS on value sets: minimum writes so goals <= values; None when unreachable."""
    S = frozenset(avail)
    G = frozenset(goals)
    if G <= S:
        return 0
    seen = {S}
    layer = [S]
    d = 0
    while layer and (max_depth is None or d < max_depth):
        d += 1
        nxt = []
        for A in layer:
            for v in _results(A, limit) - A:
                B = A | {v}
                if G <= B:
                    return d
                if B not in seen:
                    seen.add(B)
                    nxt.append(B)
        layer = nxt
    return None


# ------------------------------------------------------------------------------------------ certificates
@dataclass
class Cert:
    status: str
    scope: str
    lower: int | None
    upper: int | None
    witness: tuple = ()
    cpu: float = 0.0
    nodes: int = 0
    reason: str = ""
    engine: str = "bidir"
    key: tuple = ()
    cached: bool = False
    extra: dict = field(default_factory=dict)


class TeacherCache:
    """EXACT / INFEASIBLE_PROVEN certificates are cap independent, keyed (objective, state, limit, engine,
    version). BOUNDED ones also by cap. UNKNOWN is never stored."""

    def __init__(self, version: str | None = None):
        self.version = version or SOLVER_VERSION
        self.exact: dict = {}
        self.bounded: dict = {}
        self.stats = Counter()

    def get(self, objective, state, limit, engine, cap, version=None):
        version = version or self.version
        k = (objective, state, limit, engine, version)
        c = self.exact.get(k)
        if c is not None:
            self.stats["hit_exact"] += 1
            return c
        c = self.bounded.get(k + (cap,))
        if c is not None:
            self.stats["hit_bounded"] += 1
            return c
        if any(kk[:4] == k[:4] and kk[4] != version for kk in itertools.chain(self.exact, (b[:5] for b in self.bounded))):
            self.stats["stale_miss"] += 1
        self.stats["miss"] += 1
        return None

    def put(self, objective, state, limit, engine, cap, cert, version=None):
        version = version or self.version
        k = (objective, state, limit, engine, version)
        if cert.status in (EXACT, INFEAS):
            self.exact[k] = cert
        elif cert.status == BOUNDED:
            self.bounded[k + (cap,)] = cert
        else:
            self.stats["unknown_not_cached"] += 1


@dataclass
class Counters:
    solves: int = 0
    exact: int = 0
    bounded: int = 0
    infeasible_proven: int = 0
    unknown_interrupted: int = 0       # unavailable: no proof either way
    disproven_witness: int = 0         # solver claimed a witness that failed verification
    false_certificates: int = 0
    aborted: int = 0
    cpu: float = 0.0


def verify_witness(avail, goals, limit, recs, w):
    try:
        have = replay_recipes(set(avail), [Recipe(*r) for r in recs], limit)
    except Exception as e:  # noqa: BLE001
        return False, repr(e)
    if not set(goals) <= have:
        return False, "goals not produced"
    if len(recs) != w:
        return False, f"witness length {len(recs)} != certified optimum {w}"
    return True, ""


def solve_relaxed(avail, goals, limit, cap=None, *, arm="meet", cache=None, max_nodes=None, counters=None,
                  version=None, engine_fn=None) -> Cert:
    """Relaxed minimum writes to see every goal from `avail` (monotone values). Scope relaxed_full.
    cap defaults to |closure - avail|, which always suffices when the goals are reachable; a clean None at such a
    cap is a solver defect (UNKNOWN + false certificate), never a proof."""
    engine_fn = engine_fn or bidir_exact
    avail = frozenset(int(v) for v in avail)
    goals = frozenset(int(v) for v in goals)
    need = goals - avail
    state = (tuple(sorted(avail)), tuple(sorted(goals)))
    cnt = counters if counters is not None else Counters()
    eng = "bidir:" + arm
    clo = value_closure(avail, limit)
    if cap is None:
        cap = max(0, len(clo - avail))
    if cache is not None:
        hit = cache.get(OBJ_RELAXED, state, limit, eng, cap, version)
        if hit is not None:
            hit.cached = True
            return hit
    key = (OBJ_RELAXED, state, limit, eng, cap, version or SOLVER_VERSION)
    if not need:
        c = Cert(EXACT, "relaxed_full", 0, 0, (), 0.0, 0, "no remaining goals", "bidir", key)
        if cache is not None:
            cache.put(OBJ_RELAXED, state, limit, eng, cap, c, version)
        return c
    cnt.solves += 1
    if not need <= clo:
        c = Cert(INFEAS, "relaxed_full", None, None, (), 0.0, 0,
                 f"goals {sorted(need - clo)} outside the value closure of the available values", "bidir", key)
        cnt.infeasible_proven += 1
        if cache is not None:
            cache.put(OBJ_RELAXED, state, limit, eng, cap, c, version)
        return c
    lim = Limits(max_nodes=max_nodes) if max_nodes else Limits()
    t0 = time.process_time()
    try:
        w, recs, st = engine_fn(avail, goals, limit, cap, arm=arm, limits=lim)
    except (BudgetExceeded, RuntimeError) as e:
        cpu = time.process_time() - t0
        cnt.unknown_interrupted += 1
        cnt.aborted += 1
        cnt.cpu += cpu
        return Cert(UNKNOWN, "relaxed_full", len(need), None, (), cpu, lim.nodes,
                    f"interrupted: {type(e).__name__} {e}", "bidir", key)
    cpu = time.process_time() - t0
    cnt.cpu += cpu
    if w is None:
        if cap >= len(clo - avail):
            cnt.false_certificates += 1
            return Cert(UNKNOWN, "relaxed_full", None, None, (), cpu, lim.nodes,
                        "solver returned None at a cap that always suffices: defect", "bidir", key)
        c = Cert(BOUNDED, "relaxed_full", cap + 1, None, (), cpu, lim.nodes,
                 f"clean failed cap {cap}: optimum > cap (not global impossibility)", "bidir", key)
        cnt.bounded += 1
    else:
        ok, why = verify_witness(avail, goals, limit, recs, w)
        if not ok:
            cnt.disproven_witness += 1
            cnt.false_certificates += 1
            return Cert(UNKNOWN, "relaxed_full", None, None, (), cpu, lim.nodes,
                        f"witness failed verification: {why}", "bidir", key)
        c = Cert(EXACT, "relaxed_full", w, w, tuple(tuple(r) for r in recs), cpu, lim.nodes,
                 "layered bidirectional search certified; witness replayed", "bidir", key)
        cnt.exact += 1
    if cache is not None:
        cache.put(OBJ_RELAXED, state, limit, eng, cap, c, version)
    return c


def forced_q(avail, goals, limit, action, *, cache=None, counters=None, cap=None, max_nodes=None):
    """Q(s,a) = 1 + V(next). A write of an already held value changes nothing: Q = 1 + V(s)."""
    nxt = frozenset(avail) | {action["result"]}
    c = solve_relaxed(nxt, goals, limit, cap, cache=cache, counters=counters, max_nodes=max_nodes)
    lo = None if c.lower is None else 1 + c.lower
    up = None if c.upper is None else 1 + c.upper
    return c, lo, up


def label_state(avail, goals, limit, *, cache=None, counters=None, actions=None, cap=None, max_nodes=None,
                offered=None):
    """Exhaustive label of one relaxed state: V(s), Q and regret of every legal write, all minimisers kept.
    Exact regret only when V(s) and V(next) are EXACT. Certified preference only when U(a) < L(b)."""
    avail = frozenset(avail)
    goals = frozenset(goals)
    v = solve_relaxed(avail, goals, limit, cap, cache=cache, counters=counters, max_nodes=max_nodes)
    acts = actions if actions is not None else C.legal_actions(avail, limit)
    rows = []
    for a in acts:
        c, lo, up = forced_q(avail, goals, limit, a, cache=cache, counters=counters, cap=cap, max_nodes=max_nodes)
        row = dict(action=a, q_lower=lo, q_upper=up, next=c, repeat=a["result"] in avail)
        if v.status == EXACT and c.status == EXACT:
            row["regret"], row["exact"] = up - v.upper, True
        else:
            row["regret"], row["exact"] = None, False
        row["minimiser"] = bool(row["exact"] and row["regret"] == 0)
        rows.append(row)
    mins = [r["action"]["action_id"] for r in rows if r["minimiser"]]
    out = dict(V=v, rows=rows, minimisers=mins, terminal=not (goals - avail))
    if offered is not None:
        out["generator_miss"] = bool(mins) and not (set(mins) & set(offered))
    out["certified_prefs"] = [(a["action"]["action_id"], b["action"]["action_id"])
                              for a, b in itertools.permutations(rows, 2)
                              if a["q_upper"] is not None and b["q_lower"] is not None
                              and a["q_upper"] < b["q_lower"]]
    return out


# ------------------------------------------------------------------------------------------ tiny domain
def tiny_parents(max_limit=8, starts=(1,), max_goals=2):
    out = []
    for L in range(2, max_limit + 1):
        cand = [v for v in range(1, L + 1) if v not in starts]
        clo = value_closure(set(starts), L)
        for m in range(1, max_goals + 1):
            for g in itertools.combinations(cand, m):
                if set(g) <= clo:
                    out.append((tuple(starts), tuple(g), L))
    return out


def reachable_sets(starts, limit):
    """Every value set reachable by legal writes with its minimum depth (all student detours included)."""
    S = frozenset(starts)
    depth = {S: 0}
    layer = [S]
    d = 0
    while layer:
        d += 1
        nxt = []
        for A in layer:
            for v in _results(A, limit) - A:
                B = A | {v}
                if B not in depth:
                    depth[B] = d
                    nxt.append(B)
        layer = nxt
    return depth


# ------------------------------------------------------------------------------------------ physical tiny reference
def phys_step(regs, seen, goals, limit, op, i, j, d):
    """One physical write (mirrors verify.check_program); None if illegal. A seen goal stays seen when lost."""
    a, b = regs[i], regs[j]
    if a is None or b is None:
        return None
    if op == "+":
        v = a + b
    elif op == "-":
        v = a - b
    elif op == "*":
        v = a * b
    else:
        if b == 0 or a % b:
            return None
        v = a // b
    if v <= 0 or v > limit:
        return None
    r2 = list(regs)
    r2[d] = v
    return tuple(r2), frozenset(seen | ({v} & goals))


def phys_moves(regs, seen, goals, limit):
    R = len(regs)
    for i in range(R):
        for j in range(R):
            for op in "+-*/":
                for d in range(R):
                    t = phys_step(regs, seen, goals, limit, op, i, j, d)
                    if t is not None:
                        yield (op, i, j, d), t


def phys_graph(starts, goals, limit, R):
    """Reachable physical graph from the starts; exact V by backward BFS from terminal states (seen == goals).
    Returns (info {state: (depth, V|None)}, succ {state: {next: move}}, V)."""
    goals = frozenset(goals)
    regs0 = tuple(list(starts) + [None] * (R - len(starts)))
    s0 = (regs0, frozenset(g for g in goals if g in set(starts)))
    succ, depth = {}, {s0: 0}
    layer = [s0]
    while layer:
        nxt = []
        for s in layer:
            outs = {}
            for mv, t in phys_moves(s[0], s[1], goals, limit):
                outs.setdefault(t, mv)
            succ[s] = outs
            for t in outs:
                if t not in depth:
                    depth[t] = depth[s] + 1
                    nxt.append(t)
        layer = nxt
    pred = {}
    for s, outs in succ.items():
        for t in outs:
            pred.setdefault(t, []).append(s)
    V = {s: 0 for s in succ if s[1] == goals}
    layer, d = list(V), 0
    while layer:
        d += 1
        nxt = []
        for t in layer:
            for s in pred.get(t, ()):
                if s not in V:
                    V[s] = d
                    nxt.append(s)
        layer = nxt
    return {s: (depth[s], V.get(s)) for s in succ}, succ, V


def phys_witness(succ, V, s):
    path = []
    while V[s] > 0:
        for t, mv in succ[s].items():
            if V.get(t) == V[s] - 1:
                path.append(mv)
                s = t
                break
    return path
