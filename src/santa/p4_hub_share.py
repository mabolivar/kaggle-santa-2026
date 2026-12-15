"""Policy P4 `p4_hub_share`: shared non-target hub values (report/pulse_strategies.md §4 P4).

A *hub* is a value u, not itself a target, that lies within one or two
instructions of several remaining targets. Building u once (price(u)
instructions) can make several targets cheap at once.

Loop: the P3 loop (`p3_backward_budget`), driven on a `PinMachine`. In every
*fallback* round (no remaining target costs <= K in the P3 table, so all
targets are priced by the v2 beam Planner anyway) a hub search runs before the
target is built:

1. Screen (numpy). For every remaining target t, the backward sets w.r.t. the
   current register values S: B1(t) (step 1), radix q/r/q+1/a-r whose partner
   is in S, B2(t) = B1(B1(t)) and the P-predecessors {u : t = x op u, x in P}
   (step 2). Per value u: gross = sum over tagged targets of (price[t] - step),
   minus an estimated hub cost (1 if u in P, 2 if in the F2 cache, else 3).
   The best `n_confirm` values, plus up to `n_confirm` target-pair values
   (gcd(ti, tj) > max S, tj - ti, tj // ti, tj % ti; ranked by how many targets
   they divide or are near), go to confirmation. `single=True` also admits
   values tagged by one target only (a hub then acts as a meet-in-the-middle
   plan for that target; its value stays in S for later targets).
2. Confirm exactly. price(u) = cost of the witness that would be emitted: P3
   table levels <= min(max_hub_cost, K), else the beam plan (only if
   max_hub_cost > K); rejected if > `max_hub_cost`. steps_t(u): exact cost <= 2
   of t from S u {u} (one-step set built incrementally, `Planner.two_step`;
   optional exact level 3 with `level3=True`). Planner.plan tries S, P and
   two_step first, so this matches the beam price estimator at those levels.
   Gain = alt - (price(u) + sum_t steps_t(u)), where alt is the hub-free
   alternative for the same dependents: build one dependent t* (beam price),
   then each other dependent from S u {t*} (cost <= 2 if possible, else its
   beam price), minimised over t*. Without `alt`, two close targets look like a
   big hub gain (measured: hubs then made results worse).
3. If the best gain >= `min_gain`, the hub is emitted instead of a target and
   pinned (persistent pin set, skipped by LRU while pinned). The targets
   with positive saving are its dependents; the pin is released when all of
   them are built or after `pin_rounds` rounds. At most `max_pins` pins live at
   once (48 registers), at most `max_hubs` hubs per puzzle.

Adaptive skip: after 3 consecutive hub searches without a hub, the search runs
only every 3rd fallback round. The hub phase has its own time budget
(`hub_frac * time_limit`). Deadlines as in P3 (table rounds until 0.80, v2
rounds until 0.95, v1 logic afterwards), all measured from one t0.

Prices are recomputed every round, so two hubs serving the same targets are
not double-counted across rounds.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

import numpy as np

from .cheapest_next import solve as v2_solve
from .cheapest_next import tree_cost
from .io import Program, Puzzle
from .p3_backward_budget import F2Cache, BudgetTable, _bwd, _finish_v1, _prelude, replay
from .solver import Machine, Planner
from .verify import check_program

_I64 = np.int64


# --------------------------------------------------------------------------- #
# Machine with a persistent pin set
# --------------------------------------------------------------------------- #
@dataclass
class PinMachine(Machine):
    hub_pins: set = field(default_factory=set)

    def _free_register(self, pinned: set) -> int:
        if self.hub_pins:
            try:
                return super()._free_register(pinned | self.hub_pins)
            except RuntimeError:
                pass  # everything pinned: let a hub go rather than fail
        return super()._free_register(pinned)


def _leaves(node, out: set):
    """Leaves of a (possibly heavily shared DAG) tree; each tuple object visited once."""
    seen = set()
    stack = [node]
    while stack:
        n = stack.pop()
        if isinstance(n, int):
            out.add(n)
        elif id(n) not in seen:
            seen.add(id(n))
            stack.append(n[1])
            stack.append(n[2])
    return out


# --------------------------------------------------------------------------- #
# Planner for S u {u}, built incrementally from the round's Planner
# --------------------------------------------------------------------------- #
def _planner_plus(pl: Planner, u: int, limit: int) -> Planner:
    q = Planner.__new__(Planner)
    S = set(pl.S)
    S.add(u)
    q.S = S
    q.Sl = sorted(S)
    q.limit = limit
    q.budget = 1
    q.beam = pl.beam
    q.memo = {}
    P = dict(pl.P)
    P.pop(u, None)
    for a in q.Sl:
        b, c = (u, a) if u >= a else (a, u)  # b >= c
        for op, v in (("+", b + c), ("*", b * c)):
            if v <= limit and v not in S and v not in P:
                P[v] = (op, b, c, v)
        if b > c:
            v = b - c
            if v not in S and v not in P:
                P[v] = ("-", b, c, v)
            if b % c == 0:
                v = b // c
                if v not in S and v not in P:
                    P[v] = ("/", b, c, v)
        elif 1 not in S and 1 not in P:
            P[1] = ("/", b, b, 1)
    q.P = P
    q.logbase = math.log2(max(3, max(S)))
    return q


# --------------------------------------------------------------------------- #
# hub search
# --------------------------------------------------------------------------- #
def _screen(rem, price, S_arr, P_arr, limit, Sset, P, use_b2=True, use_pp=True, top=12,
            f2hits=None, min_count_one=True):
    """Candidate hubs with a screen score; returns [(score, u, {t: step})]."""
    vals, tags, steps = [], [], []
    nS = len(S_arr)
    for k, t in enumerate(rem):
        u, _, _ = _bwd(np.full(nS, t, dtype=_I64), S_arr, limit)
        big = S_arr[(S_arr >= 2) & (S_arr < t)]
        qq, rr = t // big, t % big
        m = (qq >= 2) & (rr > 0)
        # t = q*a + r / (q+1)*a - s is 2 steps only if the other part is in S
        inS_r = np.isin(rr, S_arr)
        inS_q = np.isin(qq, S_arr)
        sv = big - rr
        inS_s = np.isin(sv, S_arr)
        inS_q1 = np.isin(qq + 1, S_arr)
        rad = np.concatenate([qq[m & inS_r], rr[m & inS_q], qq[m & inS_s] + 1, sv[m & inS_q1]])
        parts = [(u, 1), (rad, 2)]
        if use_b2 and len(u):
            w, _, _ = _bwd(np.repeat(u, nS), np.tile(S_arr, len(u)), limit)
            parts.append((w, 2))
        if use_pp and len(P_arr):
            y, _, _ = _bwd(np.full(len(P_arr), t, dtype=_I64), P_arr, limit)
            parts.append((y, 2))
        for arr, st in parts:
            if len(arr):
                vals.append(arr)
                tags.append(np.full(len(arr), k, dtype=_I64))
                steps.append(np.full(len(arr), st, dtype=_I64))
    if not vals:
        return []
    V = np.concatenate(vals)
    T = np.concatenate(tags)
    St = np.concatenate(steps)
    # one entry per (value, tag) with the smallest step
    nt = len(rem)
    key_order = np.lexsort((St, T, V))
    V, T, St = V[key_order], T[key_order], St[key_order]
    first = np.ones(len(V), dtype=bool)
    first[1:] = (V[1:] != V[:-1]) | (T[1:] != T[:-1])
    V, T, St = V[first], T[first], St[first]
    # values carried by >= 2 targets
    start = np.ones(len(V), dtype=bool)
    start[1:] = V[1:] != V[:-1]
    grp = np.cumsum(start) - 1
    cnt = np.bincount(grp)
    pr = np.asarray([price[t] for t in rem], dtype=_I64)
    sav = np.maximum(0, pr[T] - St)
    score = np.bincount(grp, weights=sav)
    uv = V[start]
    ok = (uv > 0) & (uv <= limit) & ~np.isin(uv, S_arr)
    if not min_count_one:
        ok &= cnt >= 2
    # pair candidates (deeper shares the screen cannot see)
    extra = set()
    ra = rem[: min(len(rem), 40)]
    smax = int(S_arr.max()) if nS else 0
    for i, a in enumerate(ra):
        for b in ra[i + 1:]:
            g = math.gcd(a, b)
            if g > smax:
                extra.add(g)
            extra.add(b - a)
            q_, r_ = divmod(b, a)
            if q_ >= 2:
                extra.add(q_)
            if r_:
                extra.add(r_)
    cands = {}
    idx = np.flatnonzero(ok)
    if len(idx):
        # estimated hub cost: 1 if in P, 2 if in the F2 (super)set, else 3
        x = uv[idx]
        est = np.full(len(x), 3, dtype=np.float64)
        if f2hits is not None:
            est[f2hits(x)] = 2
        est[np.isin(x, P_arr)] = 1
        net = score[idx] - est
        keep = net > 0
        idx, net = idx[keep], net[keep]
        order = np.argsort(-net, kind="stable")[:top]
        for g in order.tolist():
            cands[int(uv[idx[g]])] = float(net[g])
    for e in extra:
        if 0 < e <= limit and e not in Sset and e not in cands:
            cands[int(e)] = -1.0  # unknown screen score: confirm anyway (cheap)
    return list(cands.items())


def _hub_search(rem, price, S, pl, tab, limit, *, min_gain, n_confirm, level3, max_hub_cost, single, stats,
                t_stop):
    S_arr = np.array(sorted(S), dtype=_I64)
    P_arr = np.array(sorted(pl.P), dtype=_I64)
    f2hits = tab._f2_hits if (tab.f2cache is not None and tab.f2cache.chunks) else None
    cands = _screen(rem, price, S_arr, P_arr, limit, S, pl.P, top=n_confirm, f2hits=f2hits,
                    min_count_one=single)
    # confirm: screened by score first, pair extras after (bounded)
    cands.sort(key=lambda c: -c[1])
    screened = [c for c in cands if c[1] >= 0][:n_confirm]
    extras = [c for c in cands if c[1] < 0]
    # cheap prefilter for extras: keep the ones that divide / are near the most targets
    if extras:
        def near(u):
            return sum(1 for t in rem if t % u == 0 or abs(t - u) in S or (t - u) in pl.P)
        extras = sorted(extras, key=lambda c: -near(c[0]))[:n_confirm]
    best = None
    stats["hub_cands"] = stats.get("hub_cands", 0) + len(screened) + len(extras)
    for u, _ in screened + extras:
        if time.perf_counter() > t_stop:
            break
        # price(u): the witness that would be emitted (cheap hubs only)
        c, node = None, None
        for k in range(min(max_hub_cost, tab.K) + 1):
            node = tab.at_level(u, k)
            if node is not None:
                c = k
                break
        if node is None:
            if max_hub_cost <= tab.K:
                stats["rej_cost"] = stats.get("rej_cost", 0) + 1
                continue
            try:
                node = pl.plan(u)
            except RecursionError:
                continue
            c = tree_cost(node)
            if c > max_hub_cost:
                stats["rej_cost"] = stats.get("rej_cost", 0) + 1
                continue
        q = _planner_plus(pl, u, limit)
        tab_u = BudgetTable(q.S, limit, 3, planner=q) if level3 else None
        gross, deps = 0, []
        for t in rem:
            if price[t] <= 1:
                continue
            s = None
            if t in q.P:
                s = 1
            elif price[t] > 2 and q.two_step(t) is not None:
                s = 2
            elif level3 and price[t] > 3 and tab_u._level3(t) is not None:
                s = 3
            if s is not None and price[t] > s:
                gross += price[t] - s
                deps.append(t)
        if gross - c < min_gain or len(deps) < 1:
            stats["rej_gross"] = stats.get("rej_gross", 0) + 1
            continue
        # Compare with the hub-free alternative for the same dependents:
        # build one dependent t* first, then the others from S u {t*}.
        # (Without this, two close targets look like a huge "hub" gain.)
        hub_total = c + sum(price[t] for t in deps) - gross
        alt = None
        for ts in deps:
            qa = _planner_plus(pl, ts, limit)
            a_cost = price[ts]
            for t in deps:
                if t == ts:
                    continue
                if t in qa.P:
                    a_cost += 1
                elif price[t] > 2 and qa.two_step(t) is not None:
                    a_cost += 2
                else:
                    a_cost += price[t]
            alt = a_cost if alt is None else min(alt, a_cost)
            if time.perf_counter() > t_stop:
                break
        gain = alt - hub_total
        if gain < min_gain:
            stats["rej_alt"] = stats.get("rej_alt", 0) + 1
        if gain >= min_gain and (best is None or gain > best[0]):
            best = (gain, u, node, deps, gross, c)
    return best


# --------------------------------------------------------------------------- #
# Driver
# --------------------------------------------------------------------------- #
def _prices(m, pl, rem):
    price, nodes = {}, {}
    for t in rem:
        node = pl.plan(t)
        price[t] = tree_cost(node)
        nodes[t] = node
    return price, nodes


def _p4_raw(puzzle: Puzzle, K: int, t0: float, time_limit: float, stats: dict, *,
            budget: int = 1000, score_budget: int = 300, beam: int = 3,
            skip_after: int = 3, skip_every: int = 3,
            min_gain: int = 1, n_confirm: int = 12, level3: bool = False, max_hub_cost: int = 6,
            single: bool = True,
            max_hubs: int = 10, max_pins: int = 8, pin_rounds: int = 12,
            hub_frac: float = 0.25, hub_skip_after: int = 3, hub_skip_every: int = 3) -> Program:
    deadline = t0 + 0.80 * time_limit
    hard_deadline = t0 + 0.95 * time_limit
    hub_budget = hub_frac * time_limit
    m = PinMachine(puzzle)
    _prelude(m, puzzle)
    limit = puzzle.value_limit
    f2c = F2Cache(limit) if K >= 4 else None
    miss, rnd = 0, 0
    hub_miss, fb_rounds, t_hub = 0, 0, 0.0
    pins: dict[int, list] = {}  # hub -> [deps set, round built]
    hubs_all: set = set()
    used_by: set = set()
    n_hubs = 0

    def emit(node):
        if hubs_all and _leaves(node, set()) & hubs_all:
            v = node if isinstance(node, int) else node[3]
            if v in puzzle.targets:
                used_by.add(v)
        m.emit_tree(node)

    def update_pins():
        for h in list(pins):
            deps, r0 = pins[h]
            if not (deps & m.remaining) or rnd - r0 > pin_rounds or h not in m.where:
                del pins[h]
        m.hub_pins = set(pins)

    while m.remaining:
        rnd += 1
        update_pins()
        now = time.perf_counter()
        if now > hard_deadline:
            stats["finished_v1"] = stats.get("finished_v1", 0) + len(m.remaining)
            m.hub_pins = set()
            _finish_v1(m, limit)
            break
        S = m.values
        pl = Planner(S, limit, budget=score_budget, beam=beam)
        rem = sorted(m.remaining)
        if now > deadline:
            stats["finished_v2"] = stats.get("finished_v2", 0) + 1
            price, nodes = _prices(m, pl, rem)
            best_t = min(rem, key=lambda t: (price[t], t))
            emit(nodes[best_t])
            continue
        tab = BudgetTable(S, limit, K, planner=pl, f2cache=f2c)
        hits, level = [], None
        top = tab.K if (miss < skip_after or rnd % skip_every == 0) else min(tab.K, 2)
        for k in range(top + 1):
            if k == 4:
                f2c.update(S, pl.P)
            hits = [(t, n) for t in rem if (n := tab.at_level(t, k)) is not None]
            if hits:
                level = k
                break
        if top < 3:
            stats["skipped"] = stats.get("skipped", 0) + 1
        elif not hits or level >= 3:
            miss = 0 if hits else miss + 1
        if hits:
            if len(hits) > 1 and level >= 2:
                tab.set_targets(rem)
                pos = {t: i for i, t in enumerate(rem)}
                best = max(hits, key=lambda h: (tab.share_count(h[0], pos[h[0]]), -h[0]))
            else:
                best = hits[0]
            replay(best[1], S, limit)
            stats[f"L{level}"] = stats.get(f"L{level}", 0) + 1
            emit(best[1])
            continue
        # fallback round: v2 beam prices for every target
        stats["fallback"] = stats.get("fallback", 0) + 1
        fb_rounds += 1
        price, nodes = _prices(m, pl, rem)
        try_hub = (n_hubs < max_hubs and len(pins) < max_pins and t_hub < hub_budget
                   and len(rem) >= 2
                   and (hub_miss < hub_skip_after or fb_rounds % hub_skip_every == 0))
        if try_hub:
            th = time.perf_counter()
            res = _hub_search(rem, price, S, pl, tab, limit, min_gain=min_gain,
                              n_confirm=n_confirm, level3=level3, max_hub_cost=max_hub_cost,
                              single=single, stats=stats,
                              t_stop=min(deadline, th + hub_budget - t_hub))
            t_hub += time.perf_counter() - th
            if res is not None:
                gain, u, node, deps, gross, c = res
                hub_miss = 0
                replay(node, S, limit)
                m.emit_tree(node)
                if u in m.where:
                    n_hubs += 1
                    hubs_all.add(u)
                    pins[u] = [set(deps), rnd]
                    m.hub_pins = set(pins)
                    stats["hub_pred_gain"] = stats.get("hub_pred_gain", 0) + gain
                    stats["hub_cost"] = stats.get("hub_cost", 0) + c
                continue
            hub_miss += 1
        best_t = min(rem, key=lambda t: (price[t], t))
        best_node, best_c = nodes[best_t], price[best_t]
        if best_c > 2:
            node = Planner(S, limit, budget=budget, beam=beam).plan(best_t)
            if tree_cost(node) < best_c:
                best_node = node
        emit(best_node)
    stats["hubs"] = n_hubs
    stats["hub_users"] = len(used_by)
    stats["t_hub"] = round(t_hub, 3)
    return m.program


def solve(puzzle: Puzzle, K: int = 4, time_limit: float = 4.0, *, compare_v2: bool = False,
          stats: dict | None = None, **kw) -> Program:
    """P4 with internal deadline (all phases measured from one t0).

    compare_v2=True also runs v2 (cheapest_next) and returns the shorter
    program. If P4 itself raises an Exception, v2 is returned.
    Extra keyword arguments go to `_p4_raw` (min_gain, n_confirm, level3, ...).
    """
    t0 = time.perf_counter()
    if stats is None:
        stats = {}
    raw = None
    try:
        raw = _p4_raw(puzzle, K, t0, time_limit, stats, **kw)
        check_program(puzzle, raw)
        stats["raw"] = len(raw)
    except Exception as e:  # noqa: BLE001  (never BaseException: SIGALRM must pass)
        stats["crash"] = f"{type(e).__name__}: {e}"[:200]
        raw = None
    base = None
    if compare_v2 or raw is None:
        try:
            base = v2_solve(puzzle, budget=1000, score_budget=300, beam=3)
            check_program(puzzle, base)
            stats["v2"] = len(base)
        except RecursionError as e:
            stats["v2_crash"] = f"{type(e).__name__}: {e}"[:200]
            base = None
    stats["t_total"] = round(time.perf_counter() - t0, 3)
    if raw is None:
        if base is None:
            raise RuntimeError(f"{puzzle.id}: both P4 and v2 failed: {stats}")
        return base
    if base is not None and len(base) < len(raw):
        return base
    return raw
