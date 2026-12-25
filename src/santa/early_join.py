"""Fixed early join beside the A2 matched beam (owner comments 7859039950 and 7859234326 on PR #1).

The matched beam (`a2_search.run_matched_beam`) runs unchanged. The treatment adds one side probe
per beam layer:

  * Candidate: the first width discard, i.e. the layer's ranked, D-deduplicated candidates at
    position `width` (the best one the width cuts). If there is none, if max(D) > 1,024, or if
    this D was already probed in this puzzle, the layer is skipped: never scan further down.
  * Forward probe (`forward_probe`): from the starts, close every demand of D reachable by one
    legal move, repeatedly. If D is still uncovered, add one helper (any legal new value of the
    live set up to the puzzle limit) and close again. Identical live sets are merged; the best
    four (fewest missing demands, then lowest sum of their bit lengths) go to the next level; at
    most two helper levels. Fewer helpers are always tried first.
  * Join: on coverage, the forward witness followed by the candidate's backward steps in
    execution order is completed by `bd_mitm.complete` (allocation), replayed by
    `check_program`, and kept only if strictly shorter than the incumbent.
  * Budget: a fixed 3 CPU-s join allowance inside the arm's 30 CPU-s clock. Each probe stops at
    min(12 ms, remaining allowance, remaining arm time). Join-specific work (probe, completion,
    replay) is charged to the allowance. The beam is never changed and nothing is pruned on a
    failed join.

Everything here is heuristic. The probe proves nothing when it fails.
"""
from __future__ import annotations

import time
from collections import Counter

from .a2_search import CpuConstructor, ordered_unique_children
from .target_pulse import _fwd, _terminal

ARMS = ("beam", "beam_join")
MAX_D = 1024
PROBE_CPU = 0.012
ALLOWANCE_CPU = 3.0
KEEP = 4
MAX_HELPERS = 2


class _Timeout(Exception):
    pass


def _one_move(d, Ls, Lset):
    """A deterministic legal step (d, op, a, b) producing d from two values of the live set
    (the same value may be used twice), or None. `Ls` is the sorted live set."""
    for x in Ls:                                   # ascending: smallest first operand wins
        if x > d:
            break
        y = d - x
        if y < x:
            break
        if y in Lset:
            return (d, "+", y, x)
    for x in Ls:
        if d % x == 0:
            y = d // x
            if y < x:
                break
            if y in Lset:
                return (d, "*", y, x)
    for x in Ls:
        if d + x in Lset:
            return (d, "-", d + x, x)
    for x in Ls:
        if x > 1 and d * x in Lset:
            return (d, "/", d * x, x)
    return None


def _close(L, steps, R):
    """Write every demand of R reachable by one legal move from L, until none is."""
    L = set(L)
    steps = list(steps)
    while True:
        miss = sorted(R - L)
        if not miss:
            break
        Ls = sorted(L)
        added = False
        for d in miss:
            w = _one_move(d, Ls, L)
            if w is not None:
                L.add(d)
                steps.append(w)
                added = True
                Ls = sorted(L)
        if not added:
            break
    return frozenset(L), tuple(steps)


def _score(L, R):
    miss = R - L
    return (len(miss), sum(d.bit_length() for d in miss))


def _new_values(L, limit):
    """Every legal new value one move from L (pairs include a value with itself), mapped to its
    first producing step in a fixed pair order (ascending pairs; +, -, *, /)."""
    Ls = sorted(L)
    out = {}
    n = len(Ls)
    for i in range(n):
        x = Ls[i]
        for j in range(i, n):
            y = Ls[j]
            steps = []
            if x <= limit - y:
                steps.append((x + y, "+", y, x))
            if y > x:
                steps.append((y - x, "-", y, x))
            if x <= limit // y:
                steps.append((x * y, "*", y, x))
            if y % x == 0:
                steps.append((y // x, "/", y, x))
            for step in steps:
                v = step[0]
                if v not in L and v not in out and 1 <= v <= limit:
                    out[v] = step
    return out


def _unlockers(L, R):
    """Values h for which some missing demand is one move from L | {h} using h."""
    U = set()
    for d in R - L:
        if d % 2 == 0:
            U.add(d // 2)
        r = int(round(d ** 0.5))
        for s in (r - 1, r, r + 1):
            if s > 0 and s * s == d:
                U.add(s)
        for x in L:
            if d > x:
                U.add(d - x)
            U.add(d + x)
            if x > d:
                U.add(x - d)
            if d % x == 0:
                U.add(d // x)
            U.add(d * x)
            if x % d == 0:
                U.add(x // d)
    return U


def forward_probe(starts, R, limit, deadline=None, keep=KEEP, max_helpers=MAX_HELPERS,
                  clock=time.process_time):
    """Forward witness covering R from `starts` with at most `max_helpers` helpers.

    Returns (steps, helpers, status) with status "covered", "uncovered" or "timeout"; steps is a
    tuple of (value, op, a, b) in execution order, or None."""
    R = frozenset(R) - frozenset(starts)

    def tick():
        if deadline is not None and clock() > deadline:
            raise _Timeout

    try:
        L0, st0 = _close(frozenset(starts), (), R)
        if R <= L0:
            return st0, 0, "covered"
        level = [(L0, st0)]
        for h in range(1, max_helpers + 1):
            last = h == max_helpers
            cand = {}
            for pi, (L, st) in enumerate(level):
                tick()
                base = _score(L, R)
                U = _unlockers(L, R)
                news = _new_values(L, limit)
                for v in sorted(news):
                    if v in U:
                        L2, st2 = _close(L | {v}, st + (news[v],), R)
                        key = _score(L2, R)
                    elif last:
                        continue                  # cannot cover at the last level
                    else:
                        L2, st2, key = L | {v}, st + (news[v],), base
                    k = (key, pi, v)
                    old = cand.get(L2)
                    if old is None or k < old[0]:
                        cand[L2] = (k, st2)
                tick()
            ranked = sorted(cand.items(), key=lambda kv: kv[1][0])
            for L2, (k, st2) in ranked:
                if k[0][0] == 0:
                    return st2, h, "covered"
                break
            level = [(L2, st2) for L2, (k, st2) in ranked[:keep]]
            if not level:
                break
        return None, None, "uncovered"
    except _Timeout:
        return None, None, "timeout"


class JoinState:
    """Join accounting for one treatment arm."""

    def __init__(self, allowance=ALLOWANCE_CPU, probe_cpu=PROBE_CPU, max_d=MAX_D):
        self.allowance = allowance
        self.probe_cpu = probe_cpu
        self.max_d = max_d
        self.used = 0.0
        self.probed = set()
        self.st = Counter()
        self.events = []                          # (cpu_s, len) for join improvements

    def layer(self, c, ranked, width):
        """Hook after a layer is ranked: probe the first width discard if eligible."""
        st = self.st
        st["layers"] += 1
        if len(ranked) <= width:
            st["no_discard"] += 1
            return
        node = ranked[width]
        R = frozenset(d for d in node.D if d not in c.gen.S)
        if R and max(R) > self.max_d:
            st["ineligible"] += 1
            return
        st["eligible_layers"] += 1
        if R in self.probed:
            st["dup_skips"] += 1
            return
        remaining_arm = c.cpu_cap - c.cpu()
        remaining = min(self.allowance - self.used, remaining_arm)
        if remaining <= 0:
            st["budget_skips"] += 1
            return
        self.probed.add(R)
        st["probes"] += 1
        t0 = time.process_time()
        try:
            steps, helpers, status = forward_probe(
                c.gen.S, R, c.p.value_limit, deadline=t0 + min(self.probe_cpu, remaining))
            st["probe_" + status] += 1
            if status == "covered":
                st[f"covered_h{helpers}"] += 1
                self._join(c, node, list(steps))
        finally:
            self.used += time.process_time() - t0

    def _join(self, c, node, pre):
        from .bd_mitm import complete as bd_complete
        from .verify import check_program
        try:
            prog = bd_complete(c.p, set(), pre + _fwd(node.steps))
            n = check_program(c.p, prog)
        except Exception:  # noqa: BLE001
            self.st["join_fail"] += 1
            return
        self.st["completions"] += 1
        if c.best is None or n < len(c.best):
            c.best = [tuple(i) for i in prog]
            t = round(c.cpu(), 4)
            c.events.append((t, n))
            self.events.append((t, n))
            self.st["verified_improvements"] += 1

    def record(self):
        return dict(stats=dict(self.st), join_cpu_s=round(self.used, 4),
                    join_events=self.events, distinct_D_probed=len(self.probed))


def run_matched_beam_join(c, js=None, width=6):
    """`a2_search.run_matched_beam`, line for line, plus the join hook after each layer's
    ranking. With js=None it is the control."""
    st = c.stats
    w = width
    while not c.out_of_time():
        width = w
        st["beam_runs"] += 1
        layer = [c.root()]
        depth = 0
        while layer and not c.out_of_time():
            nxt = {}
            for n in layer:
                if _terminal(c.gen, n):
                    c.complete(n)
                    st["completed"] += 1
                    continue
                for ch in ordered_unique_children(c, n, ranked=True):
                    f = ch.g + c.h(ch.D)
                    if ch.D not in nxt or nxt[ch.D][0] > f:
                        nxt[ch.D] = (f, ch)
                if c.out_of_time():
                    break
            ranked = [x[1] for x in sorted(nxt.values(), key=lambda x: x[0])]
            layer = ranked[:width]
            if js is not None and not c.out_of_time():
                js.layer(c, ranked, width)
            st["layers"] += 1
            depth += 1
            st["max_depth"] = max(st["max_depth"], depth)
        w *= 2


def run_arm(p, arm, cpu_s, *, theta=4, cap=40, look=2, K=3, wall_s=None,
            allowance=ALLOWANCE_CPU):
    """One arm on puzzle p with a fresh constructor, same calibration as `a2_search.run_arm`."""
    st = Counter()
    c = CpuConstructor(p, cpu_s, wall_s=wall_s, theta=theta, cap=cap, look=look, K=K, join=0,
                       stats=st)
    t_cal = time.process_time()
    c.calibrate()
    seed_len = len(c.best) if c.best else None
    if c.best and not c.events:
        c.events.append((round(c.cpu(), 4), len(c.best)))
    cal_cpu = time.process_time() - t_cal
    js = None
    if arm == "beam_join":
        js = JoinState(allowance=allowance)
    elif arm != "beam":
        raise ValueError(arm)
    run_matched_beam_join(c, js)
    events = c.events
    first_improve = next((t for t, u in events if seed_len is not None and u < seed_len), None)
    rec = dict(arm=arm, U=len(c.best) if c.best else None, seed_U=seed_len,
               first_improvement_cpu_s=first_improve, events=events,
               cpu_s=round(c.cpu(), 3), calibration_cpu_s=round(cal_cpu, 3),
               wall_stop=c.wall_stop, rate=c.rate, stats=dict(st))
    if js is not None:
        rec["join"] = js.record()
    return c.best, rec
