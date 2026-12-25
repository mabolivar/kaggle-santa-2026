"""Arm B of the three-arm comparison (owner comment 7859550127 on PR #1): two extra backward
recipes in the shared generator, used during initialization (calibration) and search.

  * Square: for demand v, q = floor(sqrt v) and q + 1 (ceiling root). v = q*q + r or
    v = q*q - s. Steps: (q*q = q * q), then (v = q*q + r) or (v = q*q - s); an exact square is
    the single step v = q * q.
  * Closest target sum: among outstanding original targets smaller than v (demands of D that
    are puzzle targets), take the pair a < b whose sum is closest to v (ties: smaller a, then
    smaller b). Steps: (a + b), then (v = (a+b) + r) or (v = (a+b) - s); an exact sum is the
    single step v = a + b.

Charging follows `Gen.cands`: cost is the number of steps; values that are neither demands nor
starts are fresh demands, each charged once (q used twice is one demand), and shared demands
(already in D or the starts) are credited. Value limit: every written value must be <= limit.
Register limit: the same `room` check on fresh demands as the existing recipes. A candidate whose
steps duplicate an existing candidate's is skipped, as is doubling (a == b, or v = 2u, already
covered by u * 2). Scoring, ranking and the top-K cap are unchanged. No new pruning.
"""
from __future__ import annotations

from math import isqrt

from .target_pulse import Gen


class GenB(Gen):
    def __init__(self, p, theta, cap, xw=0.5, K=3):
        super().__init__(p, theta, cap, xw, K)
        self.T = frozenset(p.targets)
        self.extra = {"square": 0, "tsum": 0, "dup_skips": 0}

    def cands(self, v, D):
        out = self._all_base(v, D)                    # one generator call, as in Gen.cands
        if out and out[0][0] == 1e9:                  # direct join: Gen.cands returns it alone
            return out[:1]
        S, phi = self.S, self.phi
        ps = {u for u in (D | S) if u < v}
        seen = {c[3] for c in out}
        room = self.cap - (len(D) - 1)
        for kind, cost, new, steps in self._extra(v, D):
            if steps in seen:
                self.extra["dup_skips"] += 1
                continue
            seen.add(steps)
            fresh = tuple(sorted({x for x in new if x not in ps}))
            if len(fresh) > room:
                continue
            add = sum(phi(x) for x in fresh)
            small = sum(1 for x in fresh if phi(x) == 0)
            sc = (phi(v) - add) / (cost + self.xw * small)
            out.append((sc, cost, fresh, steps))
            self.extra[kind] += 1
        out.sort(key=lambda c: -c[0])
        return out[: self.K]

    def _all_base(self, v, D):
        """Gen.cands' full candidate list before its top-K cut (same order), without the
        early-return joins (handled by the caller)."""
        K = self.K
        self.K = 10**9
        try:
            return Gen.cands(self, v, D)
        finally:
            self.K = K

    def _extra(self, v, D):
        limit = self.limit
        out = []
        q0 = isqrt(v)
        for q in (q0, q0 + 1):
            if q < 2:
                continue
            sq = q * q
            if sq > limit:
                continue
            if sq == v:
                out.append(("square", 1, (q,), ((v, "*", q, q),)))
            elif sq < v:
                r = v - sq
                out.append(("square", 2, (q, r), ((sq, "*", q, q), (v, "+", sq, r))))
            else:
                s = sq - v
                out.append(("square", 2, (q, s), ((sq, "*", q, q), (v, "-", sq, s))))
        T = sorted(d for d in D if d in self.T and d < v)
        best = None
        for i in range(len(T)):
            for j in range(i + 1, len(T)):
                a, b = T[i], T[j]
                t = a + b
                if t > limit:
                    break
                k = (abs(v - t), a, b)
                if best is None or k < best[0]:
                    best = (k, a, b)
        if best is not None:
            _, a, b = best
            t = a + b
            if t == v:
                out.append(("tsum", 1, (a, b), ((v, "+", b, a),)))
            elif t < v:
                out.append(("tsum", 2, (a, b, v - t), ((t, "+", b, a), (v, "+", t, v - t))))
            else:
                out.append(("tsum", 2, (a, b, t - v), ((t, "+", b, a), (v, "-", t, t - v))))
        return out


ARMS3 = ("A", "B", "C")


def run_arm3(p, arm, search_cpu_s, *, theta=4, cap=40, look=2, K=3):
    """A: matched beam (A2, unchanged). B: matched beam with GenB during calibration and search.
    C: B plus the fixed early join (`early_join.JoinState`, unchanged). Same calibration
    procedure for all; no randomness is used. `search_cpu_s` is the internal stop on the
    constructor's clock; the caller keeps headroom for setup, cleanup and replay."""
    import time
    from collections import Counter

    from .a2_search import CpuConstructor
    from .early_join import JoinState, run_matched_beam_join

    if arm not in ARMS3:
        raise ValueError(arm)
    st = Counter()
    c = CpuConstructor(p, search_cpu_s, theta=theta, cap=cap, look=look, K=K, join=0, stats=st)
    if arm in ("B", "C"):
        c.gen = GenB(p, theta, cap, c.gen.xw, K)
    t_cal = time.process_time()
    c.calibrate()
    cal_cpu = time.process_time() - t_cal
    seed_len = len(c.best) if c.best else None
    seed_prog = [list(i) for i in c.best] if c.best else None
    if c.best and not c.events:
        c.events.append((round(c.cpu(), 4), len(c.best)))
    js = JoinState() if arm == "C" else None
    run_matched_beam_join(c, js)
    rec = dict(arm=arm, U=len(c.best) if c.best else None, seed_U=seed_len, seed_program=seed_prog,
               events=c.events, search_cpu_s=round(c.cpu(), 4),
               calibration_cpu_s=round(cal_cpu, 4), wall_stop=c.wall_stop, rate=c.rate,
               stats=dict(st), clock_start=c.c0)
    if isinstance(c.gen, GenB):
        rec["recipes_b"] = dict(c.gen.extra)
    if js is not None:
        rec["join"] = js.record()
    return c.best, rec
