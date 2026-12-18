"""Wave 5 T: exact Pulse macro-action teacher (stem w5_teacher).

Objective (retained relaxed model): regret(plan) = k + V(s') - V(s), k committed writes, s' = apply(s, plan).
Always in [0, k] (s' holds a superset of the values, and the plan's k writes are a prefix of a solution).

Exact tools.
  * helper oracle (helper_pulse.decide) over a TARGET GROUP G: V_G(s) = |G missing| + H_G(s), H = minimum number of
    non-G helper writes. Iterative deepening gives a lower bound on H after every fully excluded budget.
  * exchange certificate: every write of a plan that produces a remaining target (inside the group) can be removed from
    an optimal solution, so regret <= h = k - (#produced group targets). h == 0 => regret = 0 EXACTLY (no search).
  * for a group G: regret_G = h_G + H_G(s') - H_G(s), h_G = k - |produced ∩ G|.

Scopes of a row (never mixed within one teacher):
  relaxed_full  G == all remaining targets (also pure plans, by the exchange argument), unrestricted values
  relaxed_group G = the targets the menu is about (union of plan groups/covers, <= group_max), conditional cost
Proof status: EXACT (lo == hi), BOUNDED (interval informative, i.e. tighter than [0,k]), UNKNOWN (nothing beyond the
structural [0,k]; regret_lo = regret_hi = None). A timeout only ever lowers information; it never produces a loss.
Rollout costs (builder completion) stay in w5_stubs.RolloutTeacher, scope 'rollout', NOT_A_PROOF.
"""
from __future__ import annotations

import json
import time
from collections import Counter

from . import w5_contract as W
from .helper_pulse import decide
from .pulse_types import FEASIBLE, INFEASIBLE, Limits, Query

NAME = "w5_teacher_v0"
DEFAULT_CAPS = {"query_cpu": 2.0, "group_max": 4, "full_max": 3, "kmax": 6, "succ_cpu_nowit": 0.4, "max_nodes": 400_000}


class HSolver:
    """H_G(values): minimum helper writes (non-G) so every G target is produced. Returns (lo, hi, cpu, reason);
    hi is None when no witness was found. Cached per (values, G, limit); a cached interval is only reused when it is
    exact or was obtained with at least the same budget."""

    def __init__(self):
        self.cache: dict = {}
        self.stats = Counter()
        self.cpu = 0.0

    def solve(self, values, G, limit, cap_s, kmax, max_nodes):
        values = frozenset(values)
        G = frozenset(G)
        missing = G - values
        if not missing:
            return 0, 0, 0.0, "group already available"
        key = (values, G, limit)
        hit = self.cache.get(key)
        if hit is not None and (hit[0] == hit[1] or hit[4] >= cap_s):
            self.stats["hit"] += 1
            return hit[0], hit[1], 0.0, hit[3]
        q = Query(values, G, G, limit)
        t0 = time.process_time()
        d = decide(q, kmax, Limits(max_nodes=max_nodes, deadline=time.monotonic() + cap_s))
        cpu = time.process_time() - t0
        self.cpu += cpu
        self.stats["solves"] += 1
        if d.status == FEASIBLE:
            helpers = sum(1 for r in d.recipes if r.result not in G)
            lb = d.helper_lb if d.helper_lb is not None else 0
            lo, hi = min(lb, helpers), helpers
            why = f"witness with {helpers} helpers; budgets < {lo} excluded"
        elif d.status == INFEASIBLE:
            lo, hi, why = kmax + 1, None, f"helper budgets 0..{kmax} excluded (H >= {kmax + 1}); no witness"
        else:
            lo, hi = d.exhausted + 1, None
            why = f"interrupted ({d.reason}); budgets 0..{d.exhausted} excluded (H >= {lo}); no witness"
        self.cache[key] = (lo, hi, cpu, why, cap_s)
        return lo, hi, cpu, why


def _plan_group(p: W.Plan, state: W.State) -> list:
    """Targets a plan is about: covers, produced remaining targets, and the generator's 'group' meta if present."""
    rem = set(state.remaining)
    g = set(int(t) for t in p.covers) & rem
    g |= {w[3] for w in p.writes if w[3] in rem}
    try:
        meta = json.loads(p.meta)
        g |= {int(t) for t in meta.get("group", [])} & rem
    except (ValueError, TypeError):
        pass
    return sorted(g)


def choose_group(state: W.State, plans, group_max: int) -> tuple:
    """One common group for the whole menu so rows are comparable: baseline targets first, then by how many plans
    mention the target (ties: smaller value). Returns (group tuple, truncated flag)."""
    cnt = Counter()
    base = []
    for p in plans:
        for t in _plan_group(p, state):
            cnt[t] += 1
            if p.kind == "baseline" and t not in base:
                base.append(t)
    order = base + [t for t, _ in sorted(cnt.items(), key=lambda x: (-x[1], x[0])) if t not in base]
    if not order:       # no plan names a target: fall back to the builder's cheapest remaining targets (never empty)
        _, prices = W.builder_options(state)
        order = [t for _, t, _ in prices[:2]]
    return tuple(sorted(order[:group_max])), len(order) > group_max


class ProofTeacher:
    name = NAME

    def __init__(self, caps: dict | None = None):
        self.caps = {**DEFAULT_CAPS, **(caps or {})}
        self.h = HSolver()
        self.stats = Counter()

    def label(self, state: W.State, plans, caps: dict | None = None) -> list[dict]:
        c = {**self.caps, **(caps or {})}
        rem = set(state.remaining)
        if not plans:
            return []
        full = len(rem) <= c["full_max"]
        if full:
            G, trunc = tuple(sorted(rem)), False
        else:
            G, trunc = choose_group(state, plans, c["group_max"])
        scope_g = "relaxed_full" if set(G) == rem else "relaxed_group"
        t_call = time.process_time()
        hs = None
        rows = []
        for p in plans:
            t1 = time.process_time()
            succ = W.apply(state, p)
            k = len(p.writes)
            produced_full = {w[3] for w in p.writes if w[3] in rem}
            h_full = k - len(produced_full)
            extra = {"group": list(G), "group_truncated": trunc, "h_full": h_full, "plan_kind": p.kind}
            if h_full == 0:       # exchange argument: every write is a remaining target
                rows.append(self._row(state, p, k, "relaxed_full", "EXACT", 0, 0, 0 if succ.done else None, None,
                                      t1, "exchange: every write produces a remaining target", extra, state, succ, c,
                                      exact_v=False))
                self.stats["pure_exact"] += 1
                continue
            hG = k - len({w[3] for w in p.writes if w[3] in set(G)})
            extra["h_group"] = hG
            if hs is None:
                hs = self.h.solve(state.values, G, state.limit, c["query_cpu"], c["kmax"], c["max_nodes"])
            # a successor solve can only add information if H is small; without a parent witness use a short cap
            cap_s = c["query_cpu"] if hs[1] is not None else min(c["query_cpu"], c["succ_cpu_nowit"])
            hp = self.h.solve(succ.values, G, state.limit, cap_s, c["kmax"], c["max_nodes"])
            ls, us = hs[0], hs[1]
            lp, up = hp[0], hp[1]
            # structural tie: H(s') <= H(s) <= H(s') + hG
            lp = max(lp, ls - hG)
            if us is not None:
                up = us if up is None else min(up, us)
            if up is not None:
                us = up + hG if us is None else min(us, up + hG)
            lo = max(0, hG + lp - us) if us is not None else 0
            hi = min(hG, hG + up - ls) if up is not None else hG
            hi = max(hi, lo)
            exact = lo == hi
            if exact:
                status = "EXACT"
            elif lo > 0 or hi < k:
                status = "BOUNDED"
            else:
                status = "UNKNOWN"
            reason = f"s: {hs[3]} | s': {hp[3]}"
            vp = (len(set(G) - set(state.values)) + ls) if (us is not None and us == ls) else None
            vs = (len(set(G) - set(succ.values)) + lp) if (up is not None and up == lp) else None
            extra.update(H_parent=[ls, us], H_succ=[lp, up])
            rows.append(self._row(state, p, k, scope_g, status, lo if status != "UNKNOWN" else None,
                                  hi if status != "UNKNOWN" else None, vp, vs, t1, reason, extra, state, succ, c,
                                  exact_v=True))
            self.stats[status] += 1
        self.stats["calls"] += 1
        self.last_call_cpu = time.process_time() - t_call
        return rows

    def _row(self, state, p, k, scope, status, lo, hi, vp, vs, t1, reason, extra, st, succ, c, exact_v):
        return W.make_record("label", state_key=state.state_key, content_key=state.content_key(), plan_id=p.plan_id,
                             k=k, scope=scope, proof_status=status, regret_lo=lo, regret_hi=hi, v_parent=vp,
                             v_successor=vs, teacher=self.name, cpu=round(time.process_time() - t1, 4),
                             reason=reason, **extra)
