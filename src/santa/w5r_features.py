"""R2.1 features: 12 interpretable, state-and-plan-only quantities, plus menu preparation, relative z-features.

Spec: docs/plans/parallel_specs/w5r21-spec@5ea2a4b.md sections 2-3. Nothing here calls a teacher."""
from __future__ import annotations

import hashlib
import json
import math

import numpy as np

from . import w5_contract as W

FORMULA_VERSION = "w5r-features-v1"
FEATURE_NAMES = ("length", "direct", "efficiency", "setup", "chained", "existing_reuse", "size",
                 "newly_reachable", "best_helper", "shared_helpers", "progress_cost", "progress_reach")
NF = 12
ZCLIP = 5.0


def H(obj) -> str:
    """Section 2.4 hash: SHA256 over UTF-8 compact sorted-key JSON."""
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def action_id(plan: W.Plan) -> str:
    return H([plan.plan_id, sorted(int(t) for t in plan.covers)])


def _reach(t: int, X, Xs) -> bool:
    """t obtainable in one legal operation from two operands of X (equal operands allowed, positive)."""
    for a in X:
        b = t - a
        if b > 0 and b in Xs:
            return True
        b = a - t                       # a - b = t
        if b > 0 and b in Xs:
            return True
        if t % a == 0 and (t // a) in Xs:      # a * b = t
            return True
        b = t * a if a > 0 else 0               # b / a = t  -> b = t*a
        if b in Xs and b > 0:
            return True
        if a % t == 0 and (a // t) in Xs:       # a / b = t  -> b = a/t
            return True
    return False


def _reach_u(t: int, u: int, Bs) -> bool:
    """t obtainable with u as one operand and another operand b in B (b may equal u)."""
    b = t - u
    if b > 0 and b in Bs:
        return True
    b = u - t
    if b > 0 and b in Bs:
        return True
    b = t + u                            # b - u = t
    if b in Bs:
        return True
    if t % u == 0 and (t // u) in Bs:    # u * b = t
        return True
    if u % t == 0 and (u // t) in Bs:    # u / b = t
        return True
    if t * u in Bs:                      # b / u = t
        return True
    return False


class StateCtx:
    """Per-state precomputation: R(A) over the remaining targets."""

    def __init__(self, state: W.State):
        self.state = state
        self.A = frozenset(state.values)
        self.T = tuple(state.remaining)
        self.N = max(1, len(self.T))
        self.L = max(1, int(state.limit).bit_length())
        self.RA = frozenset(t for t in self.T if _reach(t, self.A, self.A))


def features(ctx: StateCtx, plan: W.Plan) -> np.ndarray:
    """One feature row (float64, shape [12]) for a legal hypothetical plan before execution."""
    s = ctx.state
    A, T, N, L = ctx.A, set(ctx.T), ctx.N, ctx.L
    k = len(plan.writes)
    if k < 1:
        raise W.ContractError("empty plan")
    P = [w[3] for w in plan.writes]
    Pset = set(P)
    H_ = Pset & T
    U = Pset - T
    B = set(A) | Pset
    chained = 0
    reuse = 0
    prior: set = set()
    startset = set(s.starts)
    for (op, a, b, v) in plan.writes:
        if a in prior or b in prior:
            chained += 1
        for x in (a, b):
            if x in A and x not in startset:
                reuse += 1
        prior.add(v)
    RB = {t for t in ctx.T if t in ctx.RA or _reach(t, B, B)}
    D = (RB - ctx.RA) - H_
    best = 0
    shared = 0
    for u in U:
        du = sum(1 for t in D if _reach_u(t, u, B))
        best = max(best, du)
        if du >= 2:
            shared += 1
    nt = max(1, len(s.targets))
    f = np.zeros(NF, dtype=np.float64)
    f[0] = math.log1p(k)
    f[1] = len(H_) / N
    f[2] = len(H_) / k
    f[3] = len(U) / k
    f[4] = chained / k
    f[5] = reuse / (2 * k)
    f[6] = (sum(int(v).bit_length() for v in P) / k) / L
    f[7] = len(D) / N
    f[8] = best / N if U else 0.0
    f[9] = shared / max(1, len(U))
    f[10] = f[0] * N / nt
    f[11] = f[7] * N / nt
    return f


# ----------------------------------------------------------------------------------------------- menu
def prepare_menu(raw, baseline: W.Plan, state: W.State):
    """Section 2.3. Returns (menu, dropped). Baseline identity including covers is required. Plans are validated
    with W.check_plan. Exact duplicate transitions (ordered canonical writes and sorted covers) collapse,
    keeping the baseline first and otherwise the first in generator order. Entries after the baseline are sorted by
    (plan_id, action_id). Entries whose action_id repeats an earlier distinct transition are dropped and logged."""
    bid = action_id(baseline)
    seen: dict = {}
    order = []
    dropped = []
    for p in raw:
        W.check_plan(state, p)
        key = (tuple(p.writes), tuple(sorted(p.covers)))
        aid = action_id(p)
        if key in seen:
            if aid == bid and seen[key][1] != bid:
                seen[key] = (p, aid)
            dropped.append(("duplicate", aid))
            continue
        seen[key] = (p, aid)
        order.append(key)
    plans = [seen[k] for k in order]
    ids = [a for _, a in plans]
    if bid not in ids:
        raise W.ContractError("menu lacks the baseline including covers")
    base = next(p for p, a in plans if a == bid)
    if (tuple(base.writes), tuple(sorted(base.covers))) != (tuple(baseline.writes), tuple(sorted(baseline.covers))):
        raise W.ContractError("baseline transition mismatch")
    rest, seen_ids = [], {bid}
    for p, a in sorted(((p, a) for p, a in plans if p is not base), key=lambda x: (x[0].plan_id, x[1])):
        if a in seen_ids:
            dropped.append(("action_id_collision", a))
            continue
        seen_ids.add(a)
        rest.append(p)
    return [base] + rest, dropped


def raw_features(state: W.State, menu) -> np.ndarray:
    ctx = StateCtx(state)
    return np.stack([features(ctx, p) for p in menu])


def make_scale(x_rows: np.ndarray | None) -> np.ndarray:
    """scale[j] = sqrt(mean(x_j^2)) if >= 1e-6 else 1, over round-0 train root nonbaseline candidates."""
    if x_rows is None or len(x_rows) == 0:
        return np.ones(NF)
    sc = np.sqrt(np.mean(np.asarray(x_rows, dtype=np.float64) ** 2, axis=0))
    return np.where(sc >= 1e-6, sc, 1.0)


def zfeatures(F: np.ndarray, scale: np.ndarray) -> np.ndarray:
    """Menu tensor [m,12]: row 0 is the baseline. z = clip((f - f_baseline)/scale, -5, 5)."""
    if not np.all(np.isfinite(F)):
        raise W.ContractError("nonfinite features")
    return np.clip((F - F[0]) / scale, -ZCLIP, ZCLIP)
