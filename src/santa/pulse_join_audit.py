"""U5 diagnostic: where does live bidirectional completion (bidir_pulse, M11) lose opportunities?

Nothing here edits bidir_pulse.py. `traced_construct` rewrites the *source* of
`bidir_construct` in memory (small, asserted text insertions of hook calls, see HOOK_EDITS) and
executes it in the bidir_pulse namespace, so the traced run is the same code plus observer calls.
`replay` then examines pairs (prefix pool A, reverse label D) offline, never combining pools.

Vocabulary
  decision time   arrival of the later label of a pair (what the online search could have probed)
  same-time win   verified program shorter than the incumbent held at that arrival
  future-only     beats the *final* start-only incumbent but not the incumbent at arrival (rare by
                  construction; reported as diagnostic only)
  unknown         pair not examined (sample cap, CPU cap, truncation); never a miss
"""
from __future__ import annotations

import inspect
import textwrap
import time
from collections import Counter

from . import bidir_pulse as _bp

TRACE_CAP = 20000          # events per kind per ID kept in the trace (truncation is counted)

# --------------------------------------------------------------------------- tracing
HOOK_EDITS = [
    # (old, new): each `old` must occur exactly once in the source of bidir_construct
    ("stats=None, meets=None):", "stats=None, meets=None, trace=None):"),
    ("    c.calibrate()\n",
     "    c.calibrate()\n    _tr = trace\n    if _tr is not None:\n        _tr.start(c, deadline, S)\n"),
    ("        steps, f = pools[A]\n        pre = ",
     "        steps, f = pools[A]\n        if _tr is not None:\n            _eid = _tr.meet(A, node, side, mid, c.best)\n        pre = "),
    ("            st[\"meet_pruned\"] += 1",
     "            if _tr is not None:\n                _tr.outcome(_eid, 'pruned', len({x[0] for x in full}))\n            st[\"meet_pruned\"] += 1"),
    ("            st[\"meet_complete_fail\"] += 1",
     "            if _tr is not None:\n                _tr.outcome(_eid, 'complete_fail')\n            st[\"meet_complete_fail\"] += 1"),
    ("        if offer(prog, kind) and meets is not None:",
     "        if _tr is not None:\n            _tr.outcome(_eid, 'built', len(prog))\n        if offer(prog, kind) and meets is not None:"),
    ("        rlabels[D] = node\n",
     "        rlabels[D] = node\n        if _tr is not None:\n            _tr.rev(node, c.best)\n"),
    ("        pools[A] = (steps, len(steps))\n",
     "        pools[A] = (steps, len(steps))\n        if _tr is not None:\n            _tr.fwd(A, steps, c.best)\n"),
    ("            st[\"bridge_hits\"] += 1",
     "            if _tr is not None:\n                _tr.bridge('hit', A, node, side)\n            st[\"bridge_hits\"] += 1"),
    ("            st[\"bridge_certified_pair_misses\"] += 1",
     "            if _tr is not None:\n                _tr.bridge('miss', A, node, side)\n            st[\"bridge_certified_pair_misses\"] += 1"),
    ("            st[\"bridge_unknown\"] += 1",
     "            if _tr is not None:\n                _tr.bridge('unknown', A, node, side)\n            st[\"bridge_unknown\"] += 1"),
]


RANK_EDITS = [
    ("meets=None, trace=None):", "meets=None, trace=None, rank=\"cov\"):"),
    ("        pre = list(steps) + [",
     "        pre = (_trim_prefix(steps, A, node, mid, S) if rank == \"cost\" else list(steps)) + ["),
    ("            for A in bucket:\n                if D <= A:\n                    st[\"direct_meets\"] += 1\n"
     "                    meet(A, node, \"reverse\")\n                    return\n",
     "            _hits = [A for A in bucket if D <= A]\n            if _hits:\n"
     "                A = _best_pool(_hits, pools, node, S) if rank == \"cost\" else _hits[0]\n"
     "                st[\"direct_meets\"] += 1\n                meet(A, node, \"reverse\")\n                return\n"),
    ("            for A, k in cnt.most_common(4):",
     "            for A, k in _top_pools(cnt, rank, need, node, pools, S, bridge):"),
]


def _est_cost(steps, A, node, S, suf=None):
    """Estimated executable writes of the pair (A, D): useful (dependency-closed) prefix + missing
    values + distinct suffix writes. Not a bound on bd_complete's allocation overhead."""
    suf = suffix_steps(node) if suf is None else suf
    pre = prefix_closure(steps, (set(node.D) & A) - S, S)
    vals = {x[0] for x in pre} | {x[0] for x in suf}
    return len(vals) + len(set(node.D) - A - vals)


def _trim_prefix(steps, A, node, mid, S):
    need = (set(node.D) & A) - S
    for r in mid:
        for x in (r.left, r.right):
            if x not in S:
                need.add(x)
    return prefix_closure(steps, need, S)


def _best_pool(hits, pools, node, S):
    suf = suffix_steps(node)
    return min(hits, key=lambda A: _est_cost(pools[A][0], A, node, S, suf))


def _top_pools(cnt, rank, need, node, pools, S, bridge):
    if rank != "cost":
        return cnt.most_common(4)
    suf = suffix_steps(node)
    cands = [(_est_cost(pools[A][0], A, node, S, suf), -k, i, A, k)
             for i, (A, k) in enumerate(cnt.items()) if k >= need and len(node.D - A) <= bridge]
    cands.sort(key=lambda t: t[:3])
    return [(A, k) for _e, _nk, _i, A, k in cands[:4]]


def _build_traced():
    src = textwrap.dedent(inspect.getsource(_bp.bidir_construct))
    for old, new in HOOK_EDITS + RANK_EDITS:
        if src.count(old) != 1:
            raise RuntimeError(f"hook anchor not unique/absent: {old!r}")
        src = src.replace(old, new)
    ns = dict(_bp.__dict__)
    ns.update(_trim_prefix=_trim_prefix, _best_pool=_best_pool, _top_pools=_top_pools)
    exec(compile(src, "<bidir_construct+trace>", "exec"), ns)
    return ns["bidir_construct"]


_TRACED = None


class Trace:
    """Bounded observer. Counts what it had to drop (`truncated`)."""

    def __init__(self, cap=TRACE_CAP):
        self.cap = cap
        self.seq = 0
        self.f = []          # (seq, t, A, steps, inc)
        self.r = []          # (seq, t, node, inc)
        self.m = []          # meet events (dicts), outcome filled in later
        self.b = []          # bridge outcomes
        self.truncated = Counter()
        self.S = frozenset()
        self.deadline = 0.0
        self.t0 = 0.0

    def start(self, c, deadline, S):
        self.S, self.deadline, self.t0 = frozenset(S), deadline, time.monotonic()

    def _stamp(self):
        self.seq += 1
        return self.seq, round(time.monotonic() - self.t0, 4)

    def fwd(self, A, steps, best):
        s, t = self._stamp()
        if len(self.f) < self.cap:
            self.f.append((s, t, A, steps, None if best is None else len(best)))
        else:
            self.truncated["fwd"] += 1

    def rev(self, node, best):
        s, t = self._stamp()
        if len(self.r) < self.cap:
            self.r.append((s, t, node, None if best is None else len(best)))
        else:
            self.truncated["rev"] += 1

    def meet(self, A, node, side, mid, best):
        s, t = self._stamp()
        if len(self.m) >= self.cap:
            self.truncated["meet"] += 1
            return -1
        self.m.append(dict(seq=s, t=t, A=tuple(sorted(A)), D=tuple(sorted(node.D)), g=node.g, side=side,
                           bridge=len(mid), inc=None if best is None else len(best),
                           remaining=round(self.deadline - time.monotonic(), 4), outcome=None, n=None))
        return len(self.m) - 1

    def outcome(self, eid, what, n=None):
        if eid >= 0:
            self.m[eid]["outcome"] = what
            self.m[eid]["n"] = n

    def bridge(self, status, A, node, side):
        if len(self.b) < self.cap:
            self.b.append((status, side, len(node.D - A)))
        else:
            self.truncated["bridge"] += 1


def traced_construct(p, arm, seconds=2.0, seed=1, trace=None, stats=None, **kw):
    global _TRACED
    if _TRACED is None:
        _TRACED = _build_traced()
    return _TRACED(p, arm=arm, seconds=seconds, seed=seed, stats=stats, trace=trace, **kw)


# --------------------------------------------------------------------------- pair algebra
def prefix_closure(steps, need, S):
    """Dependency closure of a forward prefix: keep only writes that (transitively) produce a
    value in `need`. steps: ordered tuples (z, op, x, y). Unused prefix definitions are trimmed
    only after the closure, so no kept write loses an operand."""
    need = set(need)
    keep = []
    for z, op, x, y in reversed(steps):
        if z in need:
            keep.append((z, op, x, y))
            for v in (x, y):
                if v not in S:
                    need.add(v)
    keep.reverse()
    return keep


def suffix_steps(node):
    from .target_pulse import _fwd
    return _fwd(node.steps)


def pair_lb(A, steps, node, S, trimmed):
    """Lower bound (distinct written values) for the pair; None if |M| > 2. The bridge writes
    (>= |M|) are included as |M|. Returns (lb, M, prefix_writes)."""
    M = frozenset(node.D) - A
    if len(M) > 2:
        return None, M, None
    pre = list(steps)
    if trimmed:
        pre = prefix_closure(steps, (set(node.D) & A) - S, S)
    suf = suffix_steps(node)
    vals = {s[0] for s in pre} | {s[0] for s in suf}
    return len(vals) + len(M - vals), M, pre


def online_filter(arm, fpools, D, dseq, S, bridge=2):
    """Pools (seq numbers) the online code would try for reverse label D arriving at dseq."""
    stored = [(s, A) for s, _t, A, _st, _i in fpools if s < dseq]
    cand = []
    for s, A in stored:
        if D <= A:
            cand.append(s)
    out = set()
    if D and stored:
        vals_ok = all(any(x in A for _s, A in stored) for x in D)
        if vals_ok:
            buckets = [[s for s, A in stored if x in A and x not in S] for x in D if x not in S]
            if buckets and all(buckets):
                b = min(buckets, key=len)
                for s in b:
                    A = next(A for ss, A in stored if ss == s)
                    if D <= A:
                        out.add(s)
                        return out          # direct: first hit only
    if arm == "bridge":
        cnt = Counter()
        for s, A in stored:
            k = len((D & A) - S)
            if k:
                cnt[s] = k
        need = len(D - S) - bridge
        Aof = {s: A for s, A in stored}
        for s, k in cnt.most_common(4):
            if k >= need and len(D - Aof[s]) <= bridge:
                out.add(s)
    return out


def fwd_filter(A, D, S):
    """Forward arrival: label D is probed against pool A iff max(D) in A - S."""
    return bool(D) and max(D) in (A - S)


# --------------------------------------------------------------------------- replay
def sample_forward(fpools, n=64):
    if len(fpools) <= n:
        return list(fpools)
    step = len(fpools) / n
    return [fpools[int(i * step)] for i in range(n)]


def sample_reverse(rlabels, fpools, S, n=64, stride_share=16, budget_end=None):
    """Deterministic reverse sample: `stride_share` evenly spaced labels (unbiased control group)
    plus the labels closest to some pool (min |D - A|, then g, then seq). The selection scan is
    charged to the offline CPU cap; if it runs out, the remainder is left to the stride group."""
    labs = list(rlabels)
    if len(labs) <= n:
        return labs, False
    step = len(labs) / stride_share
    chosen = {labs[int(i * step)][0]: labs[int(i * step)] for i in range(stride_share)}
    scored = []
    cut = False
    pa = [A for _s, _t, A, _st, _i in fpools]
    for lab in labs:
        if budget_end is not None and time.process_time() > budget_end:
            cut = True
            break
        D = lab[2].D
        if not D:
            continue
        m = min(len(D - A) for A in pa)
        scored.append((m, lab[2].g, lab[0], lab))
    scored.sort(key=lambda t: t[:3])
    for _m, _g, _s, lab in scored:
        if len(chosen) >= n:
            break
        chosen.setdefault(lab[0], lab)
    return sorted(chosen.values(), key=lambda l: l[0]), cut


def replay(p, tr, arm, final_start_len, cpu_cap=2.0, n=64, verify=True, bridge_r=2):
    """Offline replay of sampled pairs of one trace. Returns a result dict (all counts)."""
    from .bd_mitm import complete as bd_complete
    from .helper_pulse import decide
    from .pulse_types import FEASIBLE, Limits, Query
    from .verify import check_program
    S = tr.S
    c0 = time.process_time()
    end = c0 + cpu_cap
    res = Counter()
    res["trunc_fwd"], res["trunc_rev"], res["trunc_meet"] = (tr.truncated["fwd"], tr.truncated["rev"],
                                                              tr.truncated["meet"])
    F = sample_forward(tr.f, n)
    R, cut = sample_reverse(tr.r, tr.f, S, n, budget_end=end)
    res["fwd_sampled"], res["rev_sampled"], res["fwd_total"], res["rev_total"] = len(F), len(R), len(tr.f), len(tr.r)
    res["selection_cut"] = int(cut)
    wins = []
    rows = []
    cache = {}
    unknown = 0
    pairs = [(fa, ra) for ra in R for fa in F]
    res["pairs_total"] = len(pairs)
    for i, (fa, ra) in enumerate(pairs):
        if time.process_time() > end:
            unknown = len(pairs) - i
            break
        fseq, _ft, A, fsteps, finc = fa
        dseq, _dt, node, dinc = ra
        D = node.D
        later = max(fseq, dseq)
        inc = finc if fseq > dseq else dinc     # incumbent when the later label arrived
        arrival = "forward" if fseq > dseq else "reverse"
        lb_f, M, _ = pair_lb(A, fsteps, node, S, False)
        if lb_f is None:
            res["too_far(|M|>2)"] += 1
            continue
        lb_t, M, pre = pair_lb(A, fsteps, node, S, True)
        res["near_pairs"] += 1
        if not M:
            res["direct_pairs"] += 1
        # online filter status
        key = ("rf", dseq)
        if arrival == "reverse":
            if key not in cache:
                cache[key] = online_filter(arm, tr.f, D, dseq, S, bridge_r)
            probed = fseq in cache[key]
        else:
            probed = fwd_filter(A, D, S) and (not M or arm == "bridge")
        res["probed_online" if probed else "not_probed_online"] += 1
        if inc is None:
            res["no_incumbent_at_arrival"] += 1
            continue
        if M and arm != "bridge":
            res["bridge_pair_ignored(arm=%s)" % arm] += 1
            continue
        if lb_f >= inc:
            res["dominated_untrimmed_lb"] += 1
            if lb_t >= inc:
                res["dominated_trimmed_lb"] += 1
                continue
            res["rescued_by_trim_lb"] += 1
        # candidate: build
        res["candidates"] += 1
        mid = ()
        if M:
            d = decide(Query(A, M, M, p.value_limit), bridge_r - len(M),
                       Limits(deadline=time.monotonic() + 0.05))
            if d.status != FEASIBLE:
                res["bridge_not_feasible_or_unknown"] += 1
                continue
            mid = tuple(d.recipes)
        Ltrim = Lfull = None
        for tag, prefix in (("trim", pre), ("full", list(fsteps))):
            full = list(prefix) + [(r.result, r.op, r.left, r.right) for r in mid] + suffix_steps(node)
            try:
                prog = bd_complete(p, set(), full)
                check_program(p, prog)
            except Exception:  # noqa: BLE001
                res["verify_or_complete_fail_" + tag] += 1
                continue
            L = len(prog)
            if tag == "trim":
                Ltrim = L
            else:
                Lfull = L
        row = dict(fseq=fseq, dseq=dseq, arrival=arrival, probed=probed, M=len(M), inc=inc,
                   L_trim=Ltrim, L_full=Lfull, lb_t=lb_t, lb_f=lb_f,
                   final_start=final_start_len)
        Lb = min(x for x in (row["L_trim"], row["L_full"]) if x is not None) if (
            row["L_trim"] is not None or row["L_full"] is not None) else None
        if Lb is None:
            continue
        row["L"] = Lb
        rows.append(row)
        if Lb < inc:
            res["same_time_wins_vs_incumbent"] += 1
            if not probed:
                res["same_time_wins_not_probed_online"] += 1
            if Lb < final_start_len:
                res["same_time_wins_vs_final_start"] += 1
            wins.append(row)
        elif Lb < final_start_len:
            res["future_only_vs_final_start"] += 1
        if row["L_trim"] is not None and row["L_full"] is not None and row["L_trim"] < row["L_full"]:
            res["trim_shorter_than_full"] += 1
    res["unknown_pairs"] = unknown
    res["offline_cpu_s"] = round(time.process_time() - c0, 3)
    return dict(counts=dict(res), wins=wins, rows=rows[:200])
