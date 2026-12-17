"""R2: certified preferences between two forced actions from *incomplete* exact searches (opt-in, bounded).

Model (relaxed, unlimited retention).  State = (S, D, L): safe pool S (starts u all defined values), obligations D
(distinct values still to be written), value limit L.  A forced action is an ordered list of definitions.
Replaying it writes ``c`` new distinct values (counted once), gives S' = S u new and D' = D - S'.  The cost of the
action is  cost = c + opt(S', D')  where opt = fewest further writes in the relaxed model
(= |D'| + fewest paid helpers; Query(starts=S', free=goals=D')).

  LB = c + |D'| + helper_lb           helper_lb certified by ``helper_pulse.decide`` (0 if absent); a budget b is used
                                       only if every budget 0..b was completely excluded by an *uninterrupted* run
  UB = c + (writes of a replayed relaxed witness): the best of the decide witness and a greedy plan_target replay,
       each re-checked with ``replay_recipes``.

Both bounds are valid for the relaxed optimum of the same (S, D, L, units), so ``strict_preference`` (UB(i) < LB(j))
is a proof of opt_i < opt_j in that scope.  An interrupted search only ever contributes the largest *fully excluded*
budget; it never becomes an upper bound, an infeasibility proof, or a negative label.  Restricted (first_helper)
failures are never used.  The cheap "cardinality" bound alone is LB0 = c + |D'| (helper_lb = 0).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from .helper_pulse import decide
from .pulse_types import FEASIBLE, INFEASIBLE, Limits, Query, replay_recipes
from . import rank_manifest as rm

TEACHER = "R2"
SCOPE = "unrestricted_relaxed"
UNITS = "window_writes"
CONT = "relaxed_window_obligations"


def replay_defs(S, defs, L):
    """Replay forced action definitions [v,op,a,b] on S (independent of the pool). Returns (new, S')."""
    have = set(S)
    new = []
    recs = []
    for v, op, a, b in defs:
        recs.append((op, a, b, v))
        if v not in have:
            new.append(v)
        have.add(v)
    replay_recipes(S, recs, L)           # operands available, arithmetic exact, in range (ValueError otherwise)
    return new, frozenset(have)


@dataclass
class ActionBound:
    key: str                       # chash of the action's definitions
    S: frozenset
    D: frozenset
    L: int
    defs: list
    new: list = field(default_factory=list)
    S2: frozenset = frozenset()
    Dp: frozenset = frozenset()
    lb: int = 0                    # absolute LB (writes)
    ub: int | None = None
    ub_src: str | None = None
    helper_lb: int = 0
    exhausted: int = -1
    cache: dict = field(default_factory=dict)
    cpu: float = 0.0
    nodes: int = 0
    interrupted: bool = False
    witness: tuple = ()

    def __post_init__(self):
        self.new, self.S2 = replay_defs(self.S, self.defs, self.L)
        self.c = len(self.new)
        self.Dp = frozenset(self.D) - self.S2
        self.lb_card = self.c + len(self.Dp)
        self.lb = self.lb_card
        if not self.Dp:
            self.ub, self.ub_src = self.lb_card, "no_obligations"
        self.k_done = -1

    @property
    def optimal(self):
        return self.ub is not None and self.lb == self.ub

    def refine(self, k: int, nodes: int) -> None:
        """One decide(k) call with a node allowance. Only certified information is used."""
        if self.optimal:
            return
        t0 = time.process_time()
        q = Query(starts=self.S2, free=self.Dp, goals=self.Dp, limit=self.L)
        lim = Limits(max_nodes=nodes)
        res = decide(q, k, lim, cache=self.cache)
        self.nodes += lim.nodes
        self.k_done = max(self.k_done, k)
        if res.status == FEASIBLE:
            recs = [r for r in res.recipes]
            have = replay_recipes(self.S2, recs, self.L)
            assert self.Dp <= have
            h = sum(1 for r in recs if r.result not in self.Dp)
            self._upd_ub(self.c + len(self.Dp) + h, "decide_witness", tuple(recs))
        # decide's helper_lb is only ever "last fully excluded budget + 1" (or the exact h on feasible)
        if res.helper_lb is not None:
            self.helper_lb = max(self.helper_lb, res.helper_lb)
            self.exhausted = max(self.exhausted, self.helper_lb - 1)
        if res.status == "unknown":
            self.interrupted = True
        self.lb = max(self.lb, self.lb_card + self.helper_lb)
        self.cpu += time.process_time() - t0

    def _upd_ub(self, ub, src, witness=()):
        if self.ub is None or ub < self.ub:
            self.ub, self.ub_src, self.witness = ub, src, witness
            if self.lb > self.ub:                       # impossible if everything is sound; fail loudly
                raise AssertionError(f"lb {self.lb} > ub {self.ub} ({src})")

    def greedy_ub(self, pool) -> None:
        """Replayed-continuation UB (plan_target replay of the remaining obligations), witness kept."""
        if self.ub is not None and self.optimal:
            return
        t0 = time.process_time()
        w, recs = greedy_continuation(pool, self.defs, self.Dp, self.S2, self.L)
        if w is not None:
            self._upd_ub(self.c + w, "greedy_replay", recs)
        self.cpu += time.process_time() - t0


def strict(a: ActionBound, b: ActionBound, card: bool = False) -> bool:
    """UB(a) < LB(b) (card=True: use the cardinality LB only)."""
    lb = b.lb_card if card else b.lb
    return a.ub is not None and a.ub < lb


def pair_status(a: ActionBound, b: ActionBound) -> str:
    if strict(a, b):
        return "a<b"
    if strict(b, a):
        return "b<a"
    if a.optimal and b.optimal and a.ub == b.ub:
        return "tie"
    return "open"


def refine_state(acts: list, ks=(0, 1, 2), nodes: int = 3000, stop_when_resolved: bool = True) -> dict:
    """Equal round-robin node allowances over k in ks. An action is refined only while it takes part in an
    unresolved pair. Returns telemetry incl. cumulative CPU when the first strict pair appeared."""
    tele = {"cpu_first_cert": None, "first_cert_both_optimal": None, "calls": 0}
    t0 = time.process_time()
    n = len(acts)

    def open_pairs():
        return [(i, j) for i in range(n) for j in range(i + 1, n) if pair_status(acts[i], acts[j]) == "open"]

    for k in ks:
        for i in range(n):
            op = open_pairs()
            if stop_when_resolved and not op:
                break
            if not any(i in p for p in op):
                continue
            acts[i].refine(k, nodes)
            tele["calls"] += 1
            if tele["cpu_first_cert"] is None:
                for x in range(n):
                    for y in range(n):
                        if x != y and strict(acts[x], acts[y]):
                            tele["cpu_first_cert"] = time.process_time() - t0
                            tele["first_cert_both_optimal"] = acts[x].optimal and acts[y].optimal
                            break
                    if tele["cpu_first_cert"] is not None:
                        break
    tele["cpu"] = time.process_time() - t0
    return tele


# ------------------------------------------------------------------------------------------- exact reference
def exact_opt(S, D, L, cap: int = 8):
    """Reference: fewest further writes to obtain every value of D from S (relaxed). BFS over added-value sets.
    Returns None if > cap. Intended only for tiny fixtures."""
    S = frozenset(S)
    D = frozenset(D) - S
    if not D:
        return 0

    def step(have):
        out = set()
        hv = sorted(have)
        for i, x in enumerate(hv):
            for y in hv[i:]:
                for v in (x + y, y - x, x * y):
                    if 1 <= v <= L and v not in have:
                        out.add(v)
                if x and y % x == 0 and 1 <= y // x <= L and (y // x) not in have:
                    out.add(y // x)
        return out

    frontier = {S}
    seen = {S}
    for depth in range(1, cap + 1):
        nxt = set()
        for h in frontier:
            for v in step(h):
                h2 = h | {v}
                if h2 in seen:
                    continue
                if D <= h2:
                    return depth
                seen.add(h2)
                nxt.add(h2)
        frontier = nxt
    return None


def forced_action_opt(S, D, L, defs, cap: int = 8):
    new, S2 = replay_defs(S, defs, L)
    r = exact_opt(S2, frozenset(D) - S2, L, cap)
    return None if r is None else len(new) + r


# ------------------------------------------------------------------------------------------- rows
def make_rows(manifest, puzzle, split, state, acts, extra=None):
    cands = rm.candidates_hash([a.defs for a in acts])
    # the obligation set D and the safe pool define the objective; key them into `continuation` so that
    # strict_preference never joins rows with different D
    cont = f"{CONT}:w{len(acts[0].D)}:{rm.chash(sorted(acts[0].D))[:8]}"
    rows = []
    for a in acts:
        lb, ub = a.lb, a.ub
        if ub is None:
            status = "unknown"
        elif lb == ub:
            status = "optimal"
        else:
            status = "bounded"
        kw = dict(manifest=manifest, puzzle=puzzle, split=split, policy="anchor", iteration=0, state=state,
                  task="proof", action=a.key, candidates=cands,
                  witness=rm.chash([list(r) for r in a.witness]) if a.witness else None,
                  features=[], teacher=TEACHER, scope=SCOPE, units=UNITS, lb=lb, ub=ub, status=status,
                  continuation=cont, cpu_s=round(a.cpu, 4), seed=0, verified=ub is not None)
        if status == "unknown":
            kw["lb_source"] = "cardinality+decide_exhausted_budget"
        kw.update(c=a.c, lb_card=a.lb_card, helper_lb=a.helper_lb, k_done=a.k_done, interrupted=a.interrupted,
                  ub_src=a.ub_src, n_dprime=len(a.Dp), nodes=a.nodes)
        if extra:
            kw.update(extra)
        rows.append(rm.make_row(**kw))
    return rows


def pair_counts(acts):
    """(strict pairs with the full LB, strict pairs with the cardinality LB only) as sets of (better, worse)."""
    n = len(acts)
    full = {(i, j) for i in range(n) for j in range(n) if i != j and strict(acts[i], acts[j])}
    card = {(i, j) for i in range(n) for j in range(n) if i != j and strict(acts[i], acts[j], card=True)}
    return full, card


def certified_pairs(rows):
    """All strict pairs among rows of one state via rank_manifest.strict_preference (-> (better, worse) indices)."""
    out = []
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            r = rm.strict_preference(rows[i], rows[j])
            if r == -1:
                out.append((i, j))
            elif r == 1:
                out.append((j, i))
    return out


# ------------------------------------------------------------------------------------------- greedy replay UB
def greedy_continuation(pool, defs, Dp, S2, L):
    """Replay a continuation on a deep copy of the pool: add the forced defs, then repeatedly plan the cheapest
    remaining obligation with split_beam.plan_target (the anchor's own planner) until D' is covered. Returns
    (extra_writes, recipes) with the recipes re-checked by replay_recipes from S', or (None, ()) on failure."""
    import copy
    from .split_beam import materialise, plan_target
    p = copy.deepcopy(pool)
    new0: list = []
    for r, op, a, b in defs:
        p.add(r, (op, a, b), new0)
    rem = set(Dp) - set(p.defs) - p.starts
    p.touch(set(new0))
    recs = []
    while rem:
        if p.dirty:
            p.build()
        best = None
        for t in sorted(rem):
            c, steps = plan_target(p, t, width=2, depth=10, beta=7.0, nprod=3)
            if steps is not None and (best is None or (c, t) < (best[0], best[1])):
                best = (c, t, steps)
        if best is None:
            return None, ()
        _, t, steps = best
        new = materialise(p, steps)
        for v in new:
            o, a, b = p.defs[v]
            recs.append((o, a, b, v))
        p.touch(set(new) | {t})
        rem -= set(new)
        rem.discard(t)
    seen, out = set(), []
    for r in recs:
        if r[3] not in seen:
            seen.add(r[3])
            out.append(r)
    have = replay_recipes(S2, out, L)
    if not set(Dp) <= have:
        return None, ()
    return len(out), tuple(out)


# ------------------------------------------------------------------------------------------- fixture verification
def verify_fixture(S, D, L, actions, ks=(0, 1, 2, 3), nodes=3000, cap=7, shared_cache=None):
    """Bound every forced action on a tiny instance and check against forced-action BFS.
    Returns dict with counts; raises AssertionError on ANY unsound bound or false certificate.
    Every action: lb <= opt <= ub.  Every emitted strict pair: opt_i < opt_j.  Certified ties: opt_i == opt_j."""
    acts = [ActionBound(rm.chash(d), frozenset(S), frozenset(D), L, d) for d in actions]
    if shared_cache is not None:
        for a in acts:
            a.cache = shared_cache
    refine_state(acts, ks, nodes, stop_when_resolved=False)
    opt = [forced_action_opt(S, D, L, a.defs, cap) for a in acts]
    out = {"pairs": 0, "strict": 0, "ties": 0, "open": 0, "skipped": 0}
    for a, o in zip(acts, opt):
        if o is None:
            out["skipped"] += 1
            continue
        assert a.lb <= o, ("lb above optimum", a.lb, o, a.defs)
        assert a.ub is None or a.ub >= o, ("ub below optimum", a.ub, o, a.defs)
    for i in range(len(acts)):
        for j in range(i + 1, len(acts)):
            st = pair_status(acts[i], acts[j])
            out["pairs"] += 1
            if opt[i] is None or opt[j] is None:
                continue
            if st == "a<b":
                assert opt[i] < opt[j], ("false certificate", acts[i].defs, acts[j].defs, opt[i], opt[j])
                out["strict"] += 1
            elif st == "b<a":
                assert opt[j] < opt[i], ("false certificate", acts[j].defs, acts[i].defs, opt[i], opt[j])
                out["strict"] += 1
            elif st == "tie":
                assert opt[i] == opt[j], ("false tie", opt[i], opt[j])
                out["ties"] += 1
            else:
                out["open"] += 1
    return out


def random_instance(rng, L=36):
    """Tiny instance: starts, obligations D (2-3), and 2..6 distinct valid forced actions (1-2 definitions)."""
    S = set(rng.sample(range(1, 9), rng.randint(2, 3)))
    cand = set(range(2, L + 1)) - S
    D = set(rng.sample(sorted(cand), rng.randint(2, 3)))

    def onestep(have):
        out = []
        hv = sorted(have)
        for i, x in enumerate(hv):
            for y in hv[i:]:
                for op, a, b, v in (("+", x, y, x + y), ("-", y, x, y - x), ("*", x, y, x * y),
                                    ("/", y, x, y // x if y % x == 0 else 0)):
                    if 1 <= v <= L and v not in have and a >= 1 and b >= 1:
                        out.append([v, op, a, b])
        return out

    acts = []
    for _ in range(20):
        d1 = rng.choice(onestep(S))
        d = [d1]
        if rng.random() < 0.5:
            o2 = onestep(S | {d1[0]})
            if o2:
                d.append(rng.choice(o2))
        if d not in acts:
            acts.append(d)
        if len(acts) >= rng.randint(2, 6):
            break
    return S, D, L, acts


def run_smoke(n: int = 60, seed: int = 0) -> dict:
    import random
    rng = random.Random(seed)
    tot = {"pairs": 0, "strict": 0, "ties": 0, "open": 0, "skipped": 0}
    shared: dict = {}
    for i in range(n):
        S, D, L, acts = random_instance(rng, rng.choice([24, 36, 48]))
        for nodes in (1, 50, 3000):
            r = verify_fixture(S, D, L, acts, nodes=nodes, shared_cache=shared if i % 3 == 0 else None)
            for k in tot:
                tot[k] += r[k]
    print("smoke ok", tot)
    return tot
