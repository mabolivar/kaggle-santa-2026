"""Resource bounds from projected demands (parallel plan, unit U3 "pulse_slack").

Opt-in research adapter around `target_pulse.exact_search`. Nothing here changes a default.

Slack. In the reverse search a state (D, b) asks for a program from S that holds every value of
D (outstanding demands, D disjoint from S) within b writes. Define the write slack s = b - |D|.
A reverse arc removes a last write v in D with recipe v = x op y; its predecessor is
D' = (D - {v}) | ({x, y} - S) at b - 1. With f = |{x, y} - S - (D - {v})| (distinct operands
outside S and the other demands; v itself counts when it is its own operand, e.g. v = v * 1),
|D'| = |D| - 1 + f, hence s' = (b - 1) - |D'| = s - f.  s < 0 is exactly the existing
cardinality bound |D| > b, so accounting alone changes no cut (`slack_step`, tested).

Projection. For nonempty Q <= D: any program producing D from S in b writes writes every value
of D once and at most s other values outside S | D. Skipping the writes of D - Q (granted as
starts) leaves a program from S | (D - Q) that produces Q with the same <= s paid helpers. So if
the relaxed helper oracle certifies Query(starts=S | (D - Q), free=Q, goals=Q) INFEASIBLE at
k = s, (D, b) is completely excluded. Only a complete INFEASIBLE answer cuts; unknown never
does. Several projections combine by maximum (any certified miss cuts); never by sum ({2} at
limit 10: {1} and {4} each need 1 write, {1, 4} needs 2, so subset answers do not add up and
a superset failure says nothing about a subset).

Reuse. A projection answer depends only on the context key (model, limit, starts, granted,
free, goals). A clean INFEASIBLE at allowance k (or `exhausted` = k of a FEASIBLE answer)
excludes every allowance <= k in the identical key; a FEASIBLE answer with h helpers holds for
every allowance >= h. Queried allowances are rounded up to a stored failure. Unknown or
restricted answers are never stored, and no answer is ever transferred to another key.

Hook. `exact_search` consults `index.dominated(D, left)` on every state after its cardinality,
elementarity and memo checks, and treats a non-None return as a clean (path-independent) cut.
`SlackIndex` plugs the projection test into that hook, so search order, recipes, joins and caps
are those of `exact_search` itself. It can wrap the M10 `SubsetIndex` as a reference arm.
"""
from __future__ import annotations

import time
from collections import Counter
from itertools import combinations

from .arithmetic import close
from .helper_pulse import decide
from .pulse_types import FEASIBLE, INFEASIBLE, BudgetExceeded, Limits, Query
from .target_pulse import SubsetIndex, exact_search

MODEL = "relaxed"


def slack_step(S, D, v, x, y):
    """(f, D') for the reverse arc removing v = x op y from demands D (identity s' = s - f)."""
    rest = D - {v}
    new = frozenset((x, y)) - S - rest
    return len(new), rest | new


class ProjectionCache:
    """Exact-key answers of projection queries. key -> [largest excluded k, smallest feasible k]."""

    def __init__(self):
        self.d = {}
        self.fail_hits = 0
        self.ok_hits = 0

    @staticmethod
    def key(starts, granted, Q, limit):
        return (MODEL, limit, frozenset(starts), frozenset(granted), frozenset(Q), frozenset(Q))

    def lookup(self, key, k):
        e = self.d.get(key)
        if e is None:
            return None
        if k <= e[0]:
            self.fail_hits += 1
            return INFEASIBLE
        if e[1] is not None and k >= e[1]:
            self.ok_hits += 1
            return FEASIBLE
        return None

    def store(self, key, decision, free):
        e = self.d.setdefault(key, [-1, None])
        if decision.status == INFEASIBLE:
            e[0] = max(e[0], decision.k)
        elif decision.status == FEASIBLE:
            e[0] = max(e[0], decision.exhausted)
            # paid helpers actually used by the witness: feasible for every allowance >= h
            h = sum(1 for r in decision.recipes if r.result not in free)
            e[1] = h if e[1] is None else min(e[1], h)

    def __len__(self):
        return len(self.d)


class SlackIndex:
    """`exact_search` index hook that adds projected-demand cuts (see module docstring).

    smax: test projections only when the slack s <= smax.  qmax: largest |Q| (1 singletons,
    2 pairs); Q is enumerated in sorted order by size then values.  skip_full_upto: skip Q == D
    when left <= skip_full_upto (the existing join bound already asks that exact query).
    reuse: a ProjectionCache (None = recompute every query).  inner: optional M10 SubsetIndex
    consulted first (reference arm).  log: list to receive every cut as (D, left, Q, s).
    """

    def __init__(self, starts, limit, *, project=True, smax=2, qmax=2, skip_full_upto=0,
                 reuse: ProjectionCache | None = None, inner: SubsetIndex | None = None,
                 limits: Limits | None = None, log: list | None = None, decide_cache=None,
                 zero_closure=False):
        self.S = frozenset(starts)
        self.limit = limit
        self.key = (self.S, limit)
        self.project = project
        self.smax = smax
        self.qmax = qmax
        self.skip_full_upto = skip_full_upto
        self.reuse = reuse
        self.inner = inner
        self.limits = limits
        self.log = log
        self.decide_cache = decide_cache
        self.zero_closure = zero_closure
        self.checks = 0
        self.st = Counter()

    # -- SubsetIndex protocol ------------------------------------------------------------------
    def add(self, D, b):
        if self.inner is not None:
            self.inner.add(D, b)

    def __len__(self):
        return len(self.inner) if self.inner is not None else 0

    def dominated(self, D, left):
        st = self.st
        st["states"] += 1
        s = left - len(D)              # >= 0 here: exact_search cut |D| > left already
        st[f"slack_{min(s, 3)}"] += 1
        if self.inner is not None:
            hit = self.inner.dominated(D, left)
            self.checks = self.inner.checks
            if hit is not None:
                st["m10_cuts"] += 1
                return hit
        if not self.project or s > self.smax:
            return None
        t0 = time.process_time()
        try:
            return self._project(D, left, s)
        finally:
            st["proj_cpu_ns"] += int((time.process_time() - t0) * 1e9)

    # -- projections ---------------------------------------------------------------------------
    def _queries(self, D, left):
        vals = sorted(D)
        for m in range(1, min(self.qmax, len(vals)) + 1):
            for Q in combinations(vals, m):
                if m == len(vals) and left <= self.skip_full_upto:
                    continue
                yield frozenset(Q)

    def _project(self, D, left, s):
        st = self.st
        st["proj_states"] += 1
        if s == 0 and self.zero_closure:
            # Q = D at allowance 0 is decide(Query(S, D, D), 0): a single zero-helper closure.
            # It is exact for the state, so no smaller projection can add a cut at s = 0.
            if left <= self.skip_full_upto:
                return None
            st["closure_calls"] += 1
            if self.limits is not None:
                self.limits.tick()          # charge the closure like one oracle node
            if D <= close(self.S, D, self.limit)[0]:
                return None
            st["proj_cuts"] += 1
            st["proj_cuts_full_s0"] += 1
            if self.log is not None:
                self.log.append((D, left, D, 0))
            return D
        for Q in self._queries(D, left):
            granted = D - Q
            status = None
            key = None
            if self.reuse is not None:
                key = ProjectionCache.key(self.S, granted, Q, self.limit)
                status = self.reuse.lookup(key, s)
                if status is not None:
                    st["reuse_" + status] += 1
            if status is None:
                q = Query(self.S | granted, Q, Q, self.limit)
                dec = decide(q, s, self.limits, cache=self.decide_cache)
                st["oracle_calls"] += 1
                st["oracle_nodes"] += dec.stats.get("nodes", 0)
                status = dec.status
                st["oracle_" + status] += 1
                if key is not None and status != "unknown":
                    self.reuse.store(key, dec, Q)
            if status == INFEASIBLE:
                st["proj_cuts"] += 1
                st[f"proj_cuts_q{len(Q)}_s{s}"] += 1
                if self.log is not None:
                    self.log.append((D, left, Q, s))
                return Q
            if status == "unknown":
                st["proj_unknown"] += 1
        return None


BASES = {"ordered": (dict(order=True), 0), "join2_bound": (dict(order=True, join=2, bound=True), 2)}
# controls for the zero cut: a larger join already asks Q = D (k = s) whenever left <= join
CONTROL_BASES = {f"join{j}_bound": (dict(order=True, join=j, bound=True), j) for j in (3, 4)}
VARIANTS = {
    # suffix: SlackIndex options (None = plain exact_search); skip_full_upto is set per base
    "": None,
    "_acct": dict(project=False),                            # slack accounting only
    "_proj": dict(),                                         # oracle projections, s <= 2, |Q| <= 2
    "_proj_reuse": dict(reuse=True),
    "_zero": dict(zero_closure=True, smax=0),                # Q = D closure at s = 0 only
    "_zero_proj": dict(zero_closure=True),                   # + oracle projections at s = 1, 2
    "_zero_proj_reuse": dict(zero_closure=True, reuse=True),
    "_dom": "m10",                                           # M10 reference (exact_search dominance)
    "_dom_zero": dict(zero_closure=True, smax=0, m10=True),
}
ARMS = {}
for _b, (_sw, _skip) in BASES.items():
    for _suf, _opt in VARIANTS.items():
        if _opt is None:
            ARMS[_b + _suf] = (_sw, None)
        elif _opt == "m10":
            ARMS[_b + _suf] = (dict(_sw, dominance=True), None)
        else:
            o = dict(_opt)
            if o.get("project", True):
                o["skip_full_upto"] = _skip
            ARMS[_b + _suf] = (_sw, o)
for _b, (_sw, _skip) in CONTROL_BASES.items():
    ARMS[_b] = (_sw, None)
    ARMS[_b + "_zero"] = (_sw, dict(zero_closure=True, smax=0, skip_full_upto=_skip))


def slack_search(starts, goals, limit, cap, *, switches=None, slack=None, limits=None, log=None,
                 smax=None, qmax=None):
    """Run exact_search with an optional SlackIndex. Returns (writes | None, recipes, stats,
    status) with status 'decided' or 'unknown' (interrupted: never a proof)."""
    switches = dict(switches or {})
    limits = limits or Limits()
    st_extra = Counter()
    if slack is not None:
        opts = dict(slack)
        reuse = ProjectionCache() if opts.pop("reuse", False) else None
        inner = SubsetIndex(starts, limit) if opts.pop("m10", False) else None
        if smax is not None:
            opts["smax"] = smax
        if qmax is not None:
            opts["qmax"] = qmax
        ix = SlackIndex(starts, limit, reuse=reuse, inner=inner, limits=limits, log=log, **opts)
        switches["index"] = ix
    else:
        ix = None
    try:
        w, recs, st = exact_search(starts, goals, limit, cap, limits=limits, **switches)
        status = "decided"
    except BudgetExceeded:
        w, recs, st, status = None, (), Counter(), "unknown"
    st = Counter(st)
    if ix is not None:
        st.pop("dominance_hits", None)    # exact_search labels every hook cut this way
        st.update(ix.st)
        if ix.reuse is not None:
            st["reuse_entries"] = len(ix.reuse)
    st.update(st_extra)
    return w, recs, st, status


def run_arm(name, starts, goals, limit, cap, **kw):
    switches, slack = ARMS[name]
    return slack_search(starts, goals, limit, cap, switches=switches, slack=slack, **kw)


def project_query(query: Query, k: int, limits: Limits | None = None, qmax: int = 2,
                  reuse: ProjectionCache | None = None):
    """Projection screen for a helper query (starts S, goals G = free, allowance k): ask every
    Q <= G with 1 <= |Q| <= qmax (and Q != G), sorted, whether Q can be built from S | (G - Q)
    with <= k helpers. A certified INFEASIBLE projection certifies the query INFEASIBLE (same
    argument as in exact search: skip the granted writes). Returns (status, Q | None, stats)
    with status 'infeasible' (proof), 'open' (every projection feasible) or 'unknown'."""
    st = Counter()
    S, G = query.starts, query.goals
    if query.free != G:
        raise ValueError("projection screen expects free == goals")
    vals = sorted(G)
    unknown = False
    for m in range(1, min(qmax, len(vals) - 1) + 1):
        for q in combinations(vals, m):
            Q = frozenset(q)
            granted = G - Q
            status = None
            key = None
            if reuse is not None:
                key = ProjectionCache.key(S, granted, Q, query.limit)
                status = reuse.lookup(key, k)
            if status is None:
                dec = decide(Query(S | granted, Q, Q, query.limit), k, limits)
                st["oracle_calls"] += 1
                st["oracle_nodes"] += dec.stats.get("nodes", 0)
                status = dec.status
                if key is not None and status != "unknown":
                    reuse.store(key, dec, Q)
            st["q_" + status] += 1
            if status == INFEASIBLE:
                return INFEASIBLE, Q, st
            if status == "unknown":
                unknown = True
                if limits is not None:
                    try:
                        limits.check()
                    except BudgetExceeded:
                        return "unknown", None, st
    return ("unknown" if unknown else "open"), None, st
