"""Value-set LNS with square/target-sum repair (owner comment 7859605948 on PR #1).

A copy of `value_lns` (left unchanged as the control) with one addition to REGROW: when b = 0
and b = 1 fail for a re-derived value u, offer before b = 2
  * nearby squares: q = floor(sqrt u) or q + 1, u = q*q (exact), u = q*q + c or u = q*q - c;
  * near sums of required targets: a + b of two resolved target values closest to u,
    u = (a+b) + c or u = (a+b) - c;
using only resolved operands or values one pair step from resolved ones (P1). Every new value
(q, q*q, a+b, c) is a charged helper; the option is taken only within the move's helper budget
(fewest helpers first; ties: floor square, ceiling square, target sum). Acceptance, scheduling,
register checks and the final physical replay are unchanged.

Original description follows.

Value-set cut-and-regrow LNS with plateau acceptance (numba kernel).

Idea borrowed from the public Santa 2026 notebooks (report/public_notebooks.md, 1.3-1.6,
Barbarich's `lns.cpp`); the implementation is ours. The first version (Python + numpy, 20-500 moves/s) regrew from a
sorted pair table rebuilt for every broken value; this one runs the whole move in a numba kernel.

State: the program's needed values in a schedulable topological order (node i), each with one
recipe (op, a, b) over earlier nodes; nodes 0..s-1 are the distinct starting values. Cost =
number of non-start nodes = program length (every node is emitted once).

One move:
  1. CUT     1 random node (2 with p = 0.3) + its private cone (operands whose users are all
             cut), up to cap = 3..10 (8..23 one time in 8).
             budget = #cut helpers - 1 + [p 0.5: +1 (plateau)] + [p 0.25: +1..slack (uphill)].
  2. REGROW  D = resolved values (starts, every kept value whose cone avoids the cut, values
             re-derived so far). Kept values that lost an operand and cut targets are re-derived,
             in order, from D with <= min(3, budget left) new values:
               b=0  u = x o d,  x, d in D
               b=1  u = x o d,  x in P1, d in D            (P1 = pair results of the value set)
               b=2  u = x o d,  x = y o d', y in P1  (chain, sampled x)
                    u = x o y,  x, y in P1            (meet in the middle, sampled scan of P1)
               b=3  u = w o d,  w = x o y, x, y in P1 (rare, sampled)
             A re-derived value can only use D, so the result is acyclic by construction.
             P1 is a persistent open-addressing multimap: entry (value, op, rid_a, rid_b) over a
             registry of value ids; it is updated incrementally on accepted moves (pairs of each
             value new to the state), stale entries are filtered at lookup (both operands must be
             in D) and the table is rebuilt from scratch when half full.
  3. ACCEPT  garbage-collected cost <= current (plateau walk), or with probability p_up up to
             best + slack. Then a Kahn order following the old positions (new values just before
             their user), else a greedy register-freeing list schedule; the exact live count of
             `path_relinking.emit` must stay within the register file.
  Reset to the best state after `reset` moves without improvement.

`improve(puzzle, programs, time_limit)` takes one program or a pool, starts from the shortest
valid one (optionally also from other lineages) and returns a program that passes
`check_program` and is never longer than the best valid input.
"""
from __future__ import annotations

import os
import random
import time

import numpy as np

os.environ.setdefault("NUMBA_CACHE_DIR", os.path.join(os.path.expanduser("~"), ".cache", "santa_numba"))
import numba as nb  # noqa: E402

from .io import Program, Puzzle  # noqa: E402
from .path_relinking import closure, emit, lift, realise  # noqa: E402
from .verify import check_program  # noqa: E402

_OPC = "+-*/"
_OPI = {c: i for i, c in enumerate(_OPC)}

# meta slots
M_N, M_S, M_BN, M_REG, M_PN, M_MOVES, M_LASTIMP, M_STAMP, M_LIM, M_REGS, M_SST = range(11)
# stats slots
(S_MOVES, S_SKIP, S_REPAIRED, S_ACC, S_SIDE, S_UP, S_UNSCHED, S_GAINS, S_RESET, S_REBUILD,
 S_B0, S_B1, S_B2C, S_B2M, S_B3, S_FAIL, S_GREEDY, S_SQ, S_TS) = range(19)
STAT_NAMES = ("moves", "skipped", "repaired", "accepted", "side", "uphill", "unsched", "gains",
              "resets", "rebuilds", "b0", "b1", "b2chain", "b2mitm", "b3", "regrow_fail", "greedy_sched",
              "square", "tsum")
# params slots
P_SLACK, P_PUP, P_RESET, P_PEQ, P_C2, P_M2, P_P3, P_W3, P_M3, P_P2 = range(10)
DEFAULTS = dict(slack=2, p_up=0.02, reset=20000, p_eq=1.0, chain=12, mitm=3000, p3=0.0625,
                w3=4, m3=1500, p2=1.0)
_BIG = 1 << 28


# --------------------------------------------------------------------------- #
# hashing: value registry (value -> id) and pair multimap P1
# --------------------------------------------------------------------------- #
@nb.njit(cache=True, inline="always")
def _hash(v, mask):
    x = np.uint64(v) * np.uint64(0x9E3779B97F4A7C15)
    x ^= x >> np.uint64(29)
    return np.int64(x & np.uint64(mask))


@nb.njit(cache=True)
def _reg_find(rkey, rid, v):
    mask = len(rkey) - 1
    h = _hash(v, mask)
    while True:
        k = rkey[h]
        if k == 0:
            return -1
        if k == v:
            return rid[h]
        h = (h + 1) & mask


@nb.njit(cache=True)
def _reg_get(rkey, rid, meta, v):
    mask = len(rkey) - 1
    h = _hash(v, mask)
    while True:
        k = rkey[h]
        if k == 0:
            i = meta[M_REG]
            meta[M_REG] = i + 1
            rkey[h] = v
            rid[h] = i
            return i
        if k == v:
            return rid[h]
        h = (h + 1) & mask


@nb.njit(cache=True)
def _p_ins(pv, pop, pa, pb, meta, v, op, ra, rb):
    mask = len(pv) - 1
    h = _hash(v, mask)
    while pv[h] != 0:
        h = (h + 1) & mask
    pv[h] = v
    pop[h] = op
    pa[h] = ra
    pb[h] = rb
    meta[M_PN] += 1


@nb.njit(cache=True)
def _p_pairs(pv, pop, pa, pb, meta, x, rx, y, ry, lim):
    """Insert every legal result of x o y (both orders) with left operand first."""
    if x < y:
        x, y = y, x
        rx, ry = ry, rx
    if x <= lim - y:
        _p_ins(pv, pop, pa, pb, meta, x + y, 0, rx, ry)
    if x > y:
        _p_ins(pv, pop, pa, pb, meta, x - y, 1, rx, ry)
    if y > 1 and x <= lim // y:
        _p_ins(pv, pop, pa, pb, meta, x * y, 2, rx, ry)
    if y > 1 and x > y and x % y == 0:
        _p_ins(pv, pop, pa, pb, meta, x // y, 3, rx, ry)
    if x == y and x > 1:
        _p_ins(pv, pop, pa, pb, meta, 1, 3, rx, ry)


@nb.njit(cache=True)
def _p_find(pv, pa, pb, nor, res, x):
    """Slot of an entry with value x whose operands are both resolved, or -1."""
    mask = len(pv) - 1
    h = _hash(x, mask)
    while True:
        k = pv[h]
        if k == 0:
            return -1
        if k == x:
            na = nor[pa[h]]
            nb_ = nor[pb[h]]
            if na >= 0 and nb_ >= 0 and res[na] and res[nb_]:
                return h
        h = (h + 1) & mask


@nb.njit(cache=True)
def _node(rkey, rid, nor, skey, snode, sst, stamp, x):
    """Work node holding value x, or -1."""
    r = _reg_find(rkey, rid, x)
    if r >= 0:
        return nor[r]
    mask = len(skey) - 1
    h = _hash(x, mask)
    while sst[h] == stamp:
        if skey[h] == x:
            return snode[h]
        h = (h + 1) & mask
    return -1


@nb.njit(cache=True, inline="always")
def _form(u, d, f, lim):
    """x with u = recipe_f(x, d), or -1."""
    if f == 0:
        return u - d if d < u else -1
    if f == 1:
        return u + d if d <= lim - u else -1
    if f == 2:
        return d - u if d > u else -1
    if f == 3:
        return u // d if (d > 1 and d < u and u % d == 0) else -1
    if f == 4:
        return u * d if (d > 1 and u <= lim // d) else -1
    return d // u if (d > u and d % u == 0) else -1


@nb.njit(cache=True, inline="always")
def _rec(f, xn, dn):
    if f == 0:
        return 0, xn, dn
    if f == 1:
        return 1, xn, dn
    if f == 2:
        return 1, dn, xn
    if f == 3:
        return 2, xn, dn
    if f == 4:
        return 3, xn, dn
    return 3, dn, xn


@nb.njit(cache=True)
def _need(x, rkey, rid, nor, skey, snode, sst, stamp, res, pv, pa, pb):
    """0 if x is resolved, 1 if one pair step from resolved values (P1), else -1."""
    nd = _node(rkey, rid, nor, skey, snode, sst, stamp, x)
    if nd >= 0 and res[nd]:
        return 0
    if _p_find(pv, pa, pb, nor, res, x) >= 0:
        return 1
    return -1


@nb.njit(cache=True)
def _isqrt(v):
    q = int(np.sqrt(np.float64(v)))
    while q * q > v:
        q -= 1
    while (q + 1) * (q + 1) <= v:
        q += 1
    return q


# --------------------------------------------------------------------------- #
# state maintenance
# --------------------------------------------------------------------------- #
@nb.njit(cache=True)
def _csr(n, s, sa, sb, uptr, uidx):
    for i in range(n + 1):
        uptr[i] = 0
    for i in range(s, n):
        uptr[sa[i] + 1] += 1
        if sb[i] != sa[i]:
            uptr[sb[i] + 1] += 1
    for i in range(n):
        uptr[i + 1] += uptr[i]
    fill = uptr[:n].copy()
    for i in range(s, n):
        a = sa[i]
        uidx[fill[a]] = i
        fill[a] += 1
        b = sb[i]
        if b != a:
            uidx[fill[b]] = i
            fill[b] += 1


@nb.njit(cache=True)
def _rebuild(meta, sv, sa, sb, srid, uptr, uidx, rkey, rid, nor, pv, pop, pa, pb):
    n = meta[M_N]
    lim = meta[M_LIM]
    rkey[:] = 0
    nor[:] = -1
    pv[:] = 0
    meta[M_REG] = 0
    meta[M_PN] = 0
    for i in range(n):
        r = _reg_get(rkey, rid, meta, sv[i])
        srid[i] = r
        nor[r] = i
    for i in range(n):
        for j in range(i, n):
            _p_pairs(pv, pop, pa, pb, meta, sv[i], srid[i], sv[j], srid[j], lim)
    _csr(n, meta[M_S], sa, sb, uptr, uidx)


@nb.njit(cache=True)
def _setnode(x, op, la, lb, kv, n0, wv, wo, wa, wb, res, cnt, key, wk, rkey, rid, nor, tch,
             skey, snode, sst, stamp, uptr, uidx, stk):
    """Give value x the recipe (op, la, lb) (creating its node if needed), mark it resolved
    and resolve, transitively, every kept node whose original operands are now all resolved."""
    nd = _node(rkey, rid, nor, skey, snode, sst, stamp, x)
    if nd < 0:
        nd = wk[0]
        wk[0] += 1
        wv[nd] = x
        key[nd] = kv
        cnt[nd] = 0
        r = _reg_find(rkey, rid, x)
        if r >= 0:
            nor[r] = nd
            tch[wk[1]] = r
            wk[1] += 1
        else:
            mask = len(skey) - 1
            h = _hash(x, mask)
            while sst[h] == stamp:
                h = (h + 1) & mask
            sst[h] = stamp
            skey[h] = x
            snode[h] = nd
    wo[nd] = op
    wa[nd] = la
    wb[nd] = lb
    res[nd] = True
    if nd < n0:
        stk[0] = nd
        top = 1
        while top > 0:
            top -= 1
            y = stk[top]
            for k in range(uptr[y], uptr[y + 1]):
                w = uidx[k]
                if not res[w]:
                    cnt[w] -= 1
                    if cnt[w] == 0:
                        res[w] = True
                        stk[top] = w
                        top += 1
    return nd


@nb.njit(cache=True)
def _hpush(hk, hv, sz, k, v):
    i = sz
    hk[i] = k
    hv[i] = v
    while i > 0:
        p = (i - 1) >> 1
        if hk[p] <= hk[i]:
            break
        hk[p], hk[i] = hk[i], hk[p]
        hv[p], hv[i] = hv[i], hv[p]
        i = p
    return sz + 1


@nb.njit(cache=True)
def _hpop(hk, hv, sz):
    v = hv[0]
    sz -= 1
    hk[0] = hk[sz]
    hv[0] = hv[sz]
    i = 0
    while True:
        l = 2 * i + 1
        if l >= sz:
            break
        c = l
        if l + 1 < sz and hk[l + 1] < hk[l]:
            c = l + 1
        if hk[i] <= hk[c]:
            break
        hk[c], hk[i] = hk[i], hk[c]
        hv[c], hv[i] = hv[i], hv[c]
        i = c
    return v, sz


@nb.njit(cache=True)
def _live_ok(order, m, s, wa, wb, last, regs):
    """Exact live-register check of path_relinking.emit for this order."""
    for i in range(m):
        v = order[i]
        last[wa[v]] = -1
        last[wb[v]] = -1
        last[v] = -1
    for i in range(s):
        last[i] = -1
    for i in range(m):
        v = order[i]
        last[wa[v]] = i
        last[wb[v]] = i
    live = 0
    for i in range(s):
        if last[i] >= 0:
            live += 1
    for i in range(m):
        v = order[i]
        a = wa[v]
        b = wb[v]
        if last[a] == i:
            live -= 1
        if b != a and last[b] == i:
            live -= 1
        if live >= regs:
            return False
        if last[v] >= 0:
            live += 1
    return True


@nb.njit(cache=True)
def _schedule(wn, s, mark, wa, wb, key, regs, order, indeg, cptr, cidx, hk, hv, last, rem, st):
    """Topological order of the marked nodes that fits in `regs` registers; returns m or -1."""
    for i in range(wn + 1):
        cptr[i] = 0
    m = 0
    for v in range(s, wn):
        if mark[v]:
            m += 1
            a = wa[v]
            b = wb[v]
            c = 0
            if a >= s:
                cptr[a + 1] += 1
                c += 1
            if b >= s and b != a:
                cptr[b + 1] += 1
                c += 1
            indeg[v] = c
    for i in range(wn):
        cptr[i + 1] += cptr[i]
    fill = cptr[:wn].copy()
    for v in range(s, wn):
        if mark[v]:
            a = wa[v]
            b = wb[v]
            if a >= s:
                cidx[fill[a]] = v
                fill[a] += 1
            if b >= s and b != a:
                cidx[fill[b]] = v
                fill[b] += 1
    deg = indeg.copy()
    sz = 0
    for v in range(s, wn):
        if mark[v] and deg[v] == 0:
            sz = _hpush(hk, hv, sz, key[v], v)
    k = 0
    while sz > 0:
        v, sz = _hpop(hk, hv, sz)
        order[k] = v
        k += 1
        for j in range(cptr[v], cptr[v + 1]):
            w = cidx[j]
            deg[w] -= 1
            if deg[w] == 0:
                sz = _hpush(hk, hv, sz, key[w], w)
    if k != m:
        return -1
    if _live_ok(order, m, s, wa, wb, last, regs):
        return m
    # greedy list scheduling: prefer steps that free registers
    st[S_GREEDY] += 1
    for v in range(wn):
        rem[v] = 0
    for v in range(s, wn):
        if mark[v]:
            rem[wa[v]] += 1
            if wb[v] != wa[v]:
                rem[wb[v]] += 1
    deg = indeg.copy()
    nr = 0
    ready = hv  # reuse buffer
    for v in range(s, wn):
        if mark[v] and deg[v] == 0:
            ready[nr] = v
            nr += 1
    k = 0
    while nr > 0:
        bi = 0
        bd = 99
        bk = 0.0
        for t in range(nr):
            v = ready[t]
            a = wa[v]
            b = wb[v]
            d = 1 if rem[v] > 0 else 0
            if rem[a] == 1:
                d -= 1
            if b != a and rem[b] == 1:
                d -= 1
            if d < bd or (d == bd and key[v] < bk):
                bd = d
                bk = key[v]
                bi = t
        v = ready[bi]
        nr -= 1
        ready[bi] = ready[nr]
        order[k] = v
        k += 1
        rem[wa[v]] -= 1
        if wb[v] != wa[v]:
            rem[wb[v]] -= 1
        for j in range(cptr[v], cptr[v + 1]):
            w = cidx[j]
            deg[w] -= 1
            if deg[w] == 0:
                ready[nr] = w
                nr += 1
    if _live_ok(order, m, s, wa, wb, last, regs):
        return m
    return -1


# --------------------------------------------------------------------------- #
# the move loop
# --------------------------------------------------------------------------- #
@nb.njit(cache=True)
def _run(nmoves, seed, prm, meta, st,
         sv, so, sa, sb, stg, srid, bv, bo, ba, bb, btg,
         uptr, uidx, rkey, rid, nor, rpres, pv, pop, pa, pb):
    np.random.seed(seed)
    slack = int(prm[P_SLACK])
    p_up = prm[P_PUP]
    reset = int(prm[P_RESET])
    p_eq = prm[P_PEQ]
    c2 = int(prm[P_C2])
    m2 = int(prm[P_M2])
    p3 = prm[P_P3]
    w3 = int(prm[P_W3])
    m3 = int(prm[P_M3])
    p2 = prm[P_P2]
    lim = meta[M_LIM]
    regs = meta[M_REGS]
    s = meta[M_S]
    cap_state = len(sv)
    W = cap_state + 160
    wv = np.zeros(W, np.int64)
    wo = np.zeros(W, np.int8)
    wa = np.zeros(W, np.int32)
    wb = np.zeros(W, np.int32)
    wt = np.zeros(W, np.bool_)
    res = np.zeros(W, np.bool_)
    cut = np.zeros(W, np.bool_)
    need = np.zeros(W, np.bool_)
    mark = np.zeros(W, np.bool_)
    cnt = np.zeros(W, np.int32)
    key = np.zeros(W, np.float64)
    stk = np.zeros(3 * W, np.int32)
    order = np.zeros(W, np.int32)
    indeg = np.zeros(W, np.int32)
    cptr = np.zeros(W + 1, np.int32)
    cidx = np.zeros(2 * W, np.int32)
    hk = np.zeros(W, np.float64)
    hv = np.zeros(W, np.int32)
    last = np.zeros(W, np.int32)
    rem = np.zeros(W, np.int32)
    newidx = np.zeros(W, np.int32)
    tch = np.zeros(W, np.int32)
    R = np.zeros(W, np.int32)
    skey = np.zeros(512, np.int64)
    snode = np.zeros(512, np.int32)
    sst = np.zeros(512, np.int64)
    wk = np.zeros(4, np.int64)
    fresh = np.zeros(W, np.bool_)
    PH = len(pv)
    for _it in range(nmoves):
        mv = meta[M_MOVES] + 1
        meta[M_MOVES] = mv
        st[S_MOVES] += 1
        n = meta[M_N]
        cur = n - s
        bn = meta[M_BN]
        best = bn - s
        if cur <= 0:
            break
        if mv - meta[M_LASTIMP] > reset and cur > best:
            for i in range(bn):
                sv[i] = bv[i]
                so[i] = bo[i]
                sa[i] = ba[i]
                sb[i] = bb[i]
                stg[i] = btg[i]
            meta[M_N] = bn
            _rebuild(meta, sv, sa, sb, srid, uptr, uidx, rkey, rid, nor, pv, pop, pa, pb)
            meta[M_LASTIMP] = mv
            st[S_RESET] += 1
            continue
        # ---------------- cut ----------------
        for i in range(n):
            cut[i] = False
        nroot = 2 if (np.random.random() < 0.3 and cur > 2) else 1
        nR = 0
        while nR < nroot:
            v = s + np.random.randint(cur)
            if not cut[v]:
                cut[v] = True
                R[nR] = v
                nR += 1
        if np.random.random() < 0.125:
            capR = 8 + np.random.randint(16)
        else:
            capR = 3 + np.random.randint(8)
        grew = True
        while grew and nR < capR:
            grew = False
            t = 0
            while t < nR and nR < capR:
                v = R[t]
                t += 1
                for side in range(2):
                    p = sa[v] if side == 0 else sb[v]
                    if p < s or cut[p] or nR >= capR:
                        continue
                    priv = True
                    for k in range(uptr[p], uptr[p + 1]):
                        if not cut[uidx[k]]:
                            priv = False
                            break
                    if priv:
                        cut[p] = True
                        R[nR] = p
                        nR += 1
                        grew = True
        nt = 0
        for t in range(nR):
            if stg[R[t]]:
                nt += 1
        budget = (nR - nt) - 1
        if np.random.random() < 0.5:
            budget += 1
        if np.random.random() < 0.25:
            budget += 1 + np.random.randint(slack)
        if budget < 0:
            st[S_SKIP] += 1
            continue
        # ---------------- regrow ----------------
        for i in range(n):
            wv[i] = sv[i]
            wo[i] = so[i]
            wa[i] = sa[i]
            wb[i] = sb[i]
            wt[i] = stg[i]
            key[i] = i
            need[i] = False
        for i in range(s):
            res[i] = True
            cnt[i] = 0
        for i in range(s, n):
            if cut[i]:
                res[i] = False
                cnt[i] = _BIG
                continue
            a = sa[i]
            b = sb[i]
            c = 0
            if not res[a]:
                c += 1
            if b != a and not res[b]:
                c += 1
            cnt[i] = c
            res[i] = c == 0
        for i in range(n - 1, s - 1, -1):
            if stg[i]:
                need[i] = True
            if need[i] and not cut[i]:
                need[sa[i]] = True
                need[sb[i]] = True
        wk[0] = n
        wk[1] = 0
        meta[M_SST] += 1
        stamp = meta[M_SST]
        nnew = 0
        ok = True
        seq = 0
        for u in range(s, n):
            if res[u]:
                continue
            if cut[u]:
                if not stg[u]:
                    continue
            elif not need[u]:
                continue
            bmax = budget - nnew
            if bmax > 3:
                bmax = 3
            if wk[0] + 8 >= W:
                ok = False
                break
            uval = wv[u]
            ku = key[u] - 0.5
            wn = wk[0]
            got = -1
            # ---- b = 0 / 1: u = x o d, d in D, x in D (b0) or in P1 (b1)
            for b01 in range(2):
                if b01 == 1 and bmax < 1:
                    break
                off = np.random.randint(wn)
                fo = np.random.randint(6)
                for i in range(wn):
                    j = off + i
                    if j >= wn:
                        j -= wn
                    if not res[j]:
                        continue
                    d = wv[j]
                    for ff in range(6):
                        f = fo + ff
                        if f >= 6:
                            f -= 6
                        x = _form(uval, d, f, lim)
                        if x <= 0 or x == uval:
                            continue
                        nd = _node(rkey, rid, nor, skey, snode, sst, stamp, x)
                        if b01 == 0:
                            if nd >= 0 and res[nd]:
                                op, l, r = _rec(f, nd, j)
                                _setnode(uval, op, l, r, 0.0, n, wv, wo, wa, wb, res, cnt, key, wk,
                                         rkey, rid, nor, tch, skey, snode, sst, stamp, uptr, uidx, stk)
                                got = 0
                                break
                        else:
                            if nd >= 0 and res[nd]:
                                continue
                            h = _p_find(pv, pa, pb, nor, res, x)
                            if h >= 0:
                                seq += 1
                                xn = _setnode(x, pop[h], nor[pa[h]], nor[pb[h]], ku + 1e-4 * seq, n,
                                              wv, wo, wa, wb, res, cnt, key, wk, rkey, rid, nor, tch,
                                              skey, snode, sst, stamp, uptr, uidx, stk)
                                op, l, r = _rec(f, xn, j)
                                _setnode(uval, op, l, r, 0.0, n, wv, wo, wa, wb, res, cnt, key, wk,
                                         rkey, rid, nor, tch, skey, snode, sst, stamp, uptr, uidx, stk)
                                got = 1
                                break
                    if got >= 0:
                        break
                if got >= 0:
                    st[S_B0 + b01] += 1
                    break
            # ---- square / target-sum repair (this module only)
            if got < 0 and bmax >= 1:
                bk = -1
                bh = 99
                bq = 0
                bt = 0
                bc = 0
                q0 = _isqrt(uval)
                for kq in range(2):
                    q = q0 + kq
                    if q < 2 or q >= uval or q > lim // q:
                        continue
                    sq = q * q
                    c = uval - sq if sq <= uval else sq - uval
                    hq = _need(q, rkey, rid, nor, skey, snode, sst, stamp, res, pv, pa, pb)
                    if hq < 0:
                        continue
                    hc = 0
                    hs = 0
                    if c > 0:
                        hs = _need(sq, rkey, rid, nor, skey, snode, sst, stamp, res, pv, pa, pb)
                        hs = 0 if hs == 0 else 1
                        if c == q:
                            hc = 0
                        elif c == sq:
                            hc = 0
                        else:
                            hc = _need(c, rkey, rid, nor, skey, snode, sst, stamp, res, pv, pa, pb)
                            if hc < 0:
                                continue
                    tot = hq + hs + hc
                    if tot <= bmax and tot < bh:
                        bk, bh, bq, bt, bc = kq, tot, q, sq, c
                ta = -1
                tb = -1
                tdist = -1
                for i in range(wn):
                    if not (res[i] and i >= s and i < n and wt[i]):
                        continue
                    for i2 in range(i + 1, wn):
                        if not (res[i2] and i2 >= s and i2 < n and wt[i2]):
                            continue
                        a1 = wv[i]
                        a2 = wv[i2]
                        if a1 >= uval or a2 >= uval or a1 > lim - a2:
                            continue
                        tsum = a1 + a2
                        dd = uval - tsum if tsum <= uval else tsum - uval
                        if tdist < 0 or dd < tdist:
                            tdist, ta, tb = dd, i, i2
                if ta >= 0 and tdist > 0:
                    tsum = wv[ta] + wv[tb]
                    c = tdist
                    ht = _need(tsum, rkey, rid, nor, skey, snode, sst, stamp, res, pv, pa, pb)
                    ht = 0 if ht == 0 else 1
                    hc = 0
                    if c != tsum and c != wv[ta] and c != wv[tb]:
                        hc = _need(c, rkey, rid, nor, skey, snode, sst, stamp, res, pv, pa, pb)
                    if hc >= 0 and ht + hc <= bmax and ht + hc < bh:
                        bk, bh, bt, bc = 2, ht + hc, tsum, c
                if bk >= 0:
                    if bk < 2:
                        q = bq
                        sq = bt
                        c = bc
                        qn = _node(rkey, rid, nor, skey, snode, sst, stamp, q)
                        if not (qn >= 0 and res[qn]):
                            h = _p_find(pv, pa, pb, nor, res, q)
                            seq += 1
                            qn = _setnode(q, pop[h], nor[pa[h]], nor[pb[h]], ku + 1e-4 * seq, n,
                                          wv, wo, wa, wb, res, cnt, key, wk, rkey, rid, nor, tch,
                                          skey, snode, sst, stamp, uptr, uidx, stk)
                        if c == 0:
                            _setnode(uval, 2, qn, qn, 0.0, n, wv, wo, wa, wb, res, cnt, key, wk,
                                     rkey, rid, nor, tch, skey, snode, sst, stamp, uptr, uidx, stk)
                        else:
                            sn = _node(rkey, rid, nor, skey, snode, sst, stamp, sq)
                            if not (sn >= 0 and res[sn]):
                                seq += 1
                                sn = _setnode(sq, 2, qn, qn, ku + 1e-4 * seq, n,
                                              wv, wo, wa, wb, res, cnt, key, wk, rkey, rid, nor, tch,
                                              skey, snode, sst, stamp, uptr, uidx, stk)
                            cn = _node(rkey, rid, nor, skey, snode, sst, stamp, c)
                            if not (cn >= 0 and res[cn]):
                                h = _p_find(pv, pa, pb, nor, res, c)
                                seq += 1
                                cn = _setnode(c, pop[h], nor[pa[h]], nor[pb[h]], ku + 1e-4 * seq, n,
                                              wv, wo, wa, wb, res, cnt, key, wk, rkey, rid, nor, tch,
                                              skey, snode, sst, stamp, uptr, uidx, stk)
                            if sq < uval:
                                _setnode(uval, 0, sn, cn, 0.0, n, wv, wo, wa, wb, res, cnt, key, wk,
                                         rkey, rid, nor, tch, skey, snode, sst, stamp, uptr, uidx, stk)
                            else:
                                _setnode(uval, 1, sn, cn, 0.0, n, wv, wo, wa, wb, res, cnt, key, wk,
                                         rkey, rid, nor, tch, skey, snode, sst, stamp, uptr, uidx, stk)
                        st[S_SQ] += 1
                    else:
                        tsum = bt
                        c = bc
                        tn = _node(rkey, rid, nor, skey, snode, sst, stamp, tsum)
                        if not (tn >= 0 and res[tn]):
                            seq += 1
                            tn = _setnode(tsum, 0, ta, tb, ku + 1e-4 * seq, n,
                                          wv, wo, wa, wb, res, cnt, key, wk, rkey, rid, nor, tch,
                                          skey, snode, sst, stamp, uptr, uidx, stk)
                        cn = _node(rkey, rid, nor, skey, snode, sst, stamp, c)
                        if not (cn >= 0 and res[cn]):
                            h = _p_find(pv, pa, pb, nor, res, c)
                            seq += 1
                            cn = _setnode(c, pop[h], nor[pa[h]], nor[pb[h]], ku + 1e-4 * seq, n,
                                          wv, wo, wa, wb, res, cnt, key, wk, rkey, rid, nor, tch,
                                          skey, snode, sst, stamp, uptr, uidx, stk)
                        if tsum < uval:
                            _setnode(uval, 0, tn, cn, 0.0, n, wv, wo, wa, wb, res, cnt, key, wk,
                                     rkey, rid, nor, tch, skey, snode, sst, stamp, uptr, uidx, stk)
                        else:
                            _setnode(uval, 1, tn, cn, 0.0, n, wv, wo, wa, wb, res, cnt, key, wk,
                                     rkey, rid, nor, tch, skey, snode, sst, stamp, uptr, uidx, stk)
                        st[S_TS] += 1
                    got = bh
            # ---- b = 2
            if got < 0 and bmax >= 2 and np.random.random() < p2:
                first = np.random.randint(2)
                for which in range(2):
                    mode = first ^ which
                    if mode == 0:
                        # chain: u = x o d, x = y o d', y in P1
                        tries = 0
                        att = 0
                        while tries < c2 and att < 8 * c2 and got < 0:
                            att += 1
                            j = np.random.randint(wn)
                            if not res[j]:
                                continue
                            f = np.random.randint(6)
                            x = _form(uval, wv[j], f, lim)
                            if x <= 0 or x == uval:
                                continue
                            nx = _node(rkey, rid, nor, skey, snode, sst, stamp, x)
                            if nx >= 0 and res[nx]:
                                continue
                            tries += 1
                            off = np.random.randint(wn)
                            fo = np.random.randint(6)
                            for i in range(wn):
                                j2 = off + i
                                if j2 >= wn:
                                    j2 -= wn
                                if not res[j2]:
                                    continue
                                d2 = wv[j2]
                                for ff in range(6):
                                    f2 = fo + ff
                                    if f2 >= 6:
                                        f2 -= 6
                                    y = _form(x, d2, f2, lim)
                                    if y <= 0 or y == uval or y == x:
                                        continue
                                    ny = _node(rkey, rid, nor, skey, snode, sst, stamp, y)
                                    if ny >= 0 and res[ny]:
                                        continue
                                    h = _p_find(pv, pa, pb, nor, res, y)
                                    if h >= 0:
                                        seq += 1
                                        yn = _setnode(y, pop[h], nor[pa[h]], nor[pb[h]], ku + 1e-4 * seq, n,
                                                      wv, wo, wa, wb, res, cnt, key, wk, rkey, rid, nor, tch,
                                                      skey, snode, sst, stamp, uptr, uidx, stk)
                                        op, l, r = _rec(f2, yn, j2)
                                        seq += 1
                                        xn = _setnode(x, op, l, r, ku + 1e-4 * seq, n,
                                                      wv, wo, wa, wb, res, cnt, key, wk, rkey, rid, nor, tch,
                                                      skey, snode, sst, stamp, uptr, uidx, stk)
                                        op, l, r = _rec(f, xn, j)
                                        _setnode(uval, op, l, r, 0.0, n, wv, wo, wa, wb, res, cnt, key, wk,
                                                 rkey, rid, nor, tch, skey, snode, sst, stamp, uptr, uidx, stk)
                                        got = 2
                                        break
                                if got >= 0:
                                    break
                        if got >= 0:
                            st[S_B2C] += 1
                            break
                    else:
                        # meet in the middle: u = x o y, x, y in P1
                        h0 = np.random.randint(PH)
                        seen = 0
                        for t in range(PH):
                            if seen >= m2:
                                break
                            h = h0 + t
                            if h >= PH:
                                h -= PH
                            x = pv[h]
                            if x == 0:
                                continue
                            seen += 1
                            if x == uval:
                                continue
                            na = nor[pa[h]]
                            nb_ = nor[pb[h]]
                            if na < 0 or nb_ < 0 or not res[na] or not res[nb_]:
                                continue
                            nx = _node(rkey, rid, nor, skey, snode, sst, stamp, x)
                            if nx >= 0 and res[nx]:
                                continue
                            for f in range(6):
                                y = _form(uval, x, f, lim)
                                if y <= 0 or y == uval:
                                    continue
                                ny = _node(rkey, rid, nor, skey, snode, sst, stamp, y)
                                if ny >= 0 and res[ny]:
                                    continue
                                h2 = _p_find(pv, pa, pb, nor, res, y)
                                if h2 >= 0:
                                    seq += 1
                                    xn = _setnode(x, pop[h], na, nb_, ku + 1e-4 * seq, n,
                                                  wv, wo, wa, wb, res, cnt, key, wk, rkey, rid, nor, tch,
                                                  skey, snode, sst, stamp, uptr, uidx, stk)
                                    if y != x:
                                        seq += 1
                                        yn = _setnode(y, pop[h2], nor[pa[h2]], nor[pb[h2]], ku + 1e-4 * seq, n,
                                                      wv, wo, wa, wb, res, cnt, key, wk, rkey, rid, nor, tch,
                                                      skey, snode, sst, stamp, uptr, uidx, stk)
                                    else:
                                        yn = xn
                                    op, l, r = _rec(f, yn, xn)
                                    _setnode(uval, op, l, r, 0.0, n, wv, wo, wa, wb, res, cnt, key, wk,
                                             rkey, rid, nor, tch, skey, snode, sst, stamp, uptr, uidx, stk)
                                    got = 2 if y != x else 1
                                    break
                            if got >= 0:
                                break
                        if got >= 0:
                            st[S_B2M] += 1
                            break
            # ---- b = 3: u = w o d, w = x o y, x, y in P1
            if got < 0 and bmax >= 3 and np.random.random() < p3:
                for _w in range(w3):
                    j = np.random.randint(wn)
                    if not res[j]:
                        continue
                    fw = np.random.randint(6)
                    w = _form(uval, wv[j], fw, lim)
                    if w <= 0 or w == uval:
                        continue
                    nw = _node(rkey, rid, nor, skey, snode, sst, stamp, w)
                    if nw >= 0 and res[nw]:
                        continue
                    h0 = np.random.randint(PH)
                    seen = 0
                    for t in range(PH):
                        if seen >= m3:
                            break
                        h = h0 + t
                        if h >= PH:
                            h -= PH
                        x = pv[h]
                        if x == 0:
                            continue
                        seen += 1
                        if x == uval or x == w:
                            continue
                        na = nor[pa[h]]
                        nb_ = nor[pb[h]]
                        if na < 0 or nb_ < 0 or not res[na] or not res[nb_]:
                            continue
                        nx = _node(rkey, rid, nor, skey, snode, sst, stamp, x)
                        if nx >= 0 and res[nx]:
                            continue
                        for f in range(6):
                            y = _form(w, x, f, lim)
                            if y <= 0 or y == uval or y == w:
                                continue
                            ny = _node(rkey, rid, nor, skey, snode, sst, stamp, y)
                            if ny >= 0 and res[ny]:
                                continue
                            h2 = _p_find(pv, pa, pb, nor, res, y)
                            if h2 >= 0:
                                seq += 1
                                xn = _setnode(x, pop[h], na, nb_, ku + 1e-4 * seq, n,
                                              wv, wo, wa, wb, res, cnt, key, wk, rkey, rid, nor, tch,
                                              skey, snode, sst, stamp, uptr, uidx, stk)
                                if y != x:
                                    seq += 1
                                    yn = _setnode(y, pop[h2], nor[pa[h2]], nor[pb[h2]], ku + 1e-4 * seq, n,
                                                  wv, wo, wa, wb, res, cnt, key, wk, rkey, rid, nor, tch,
                                                  skey, snode, sst, stamp, uptr, uidx, stk)
                                else:
                                    yn = xn
                                op, l, r = _rec(f, yn, xn)
                                seq += 1
                                wnd = _setnode(w, op, l, r, ku + 1e-4 * seq, n,
                                               wv, wo, wa, wb, res, cnt, key, wk, rkey, rid, nor, tch,
                                               skey, snode, sst, stamp, uptr, uidx, stk)
                                op, l, r = _rec(fw, wnd, j)
                                _setnode(uval, op, l, r, 0.0, n, wv, wo, wa, wb, res, cnt, key, wk,
                                         rkey, rid, nor, tch, skey, snode, sst, stamp, uptr, uidx, stk)
                                got = 3 if y != x else 2
                                break
                        if got >= 0:
                            break
                    if got >= 0:
                        st[S_B3] += 1
                        break
            if got < 0:
                ok = False
                break
            nnew += got
        for t in range(wk[1]):
            nor[tch[t]] = -1
        if not ok:
            st[S_FAIL] += 1
            continue
        st[S_REPAIRED] += 1
        wn = wk[0]
        for i in range(n, wn):
            wt[i] = False
        # ---------------- garbage collect + cost ----------------
        for i in range(wn):
            mark[i] = False
        top = 0
        for i in range(s, n):
            if wt[i]:
                stk[top] = i
                top += 1
        cost = 0
        while top > 0:
            top -= 1
            v = stk[top]
            if v < s or mark[v]:
                continue
            mark[v] = True
            cost += 1
            stk[top] = wa[v]
            top += 1
            stk[top] = wb[v]
            top += 1
        if cost <= cur:
            if cost == cur:
                if p_eq < 1.0 and np.random.random() >= p_eq:
                    continue
        elif not (cost <= best + slack and np.random.random() < p_up):
            continue
        if s + cost > cap_state:
            continue
        m = _schedule(wn, s, mark, wa, wb, key, regs, order, indeg, cptr, cidx, hk, hv, last, rem, st)
        if m < 0:
            st[S_UNSCHED] += 1
            continue
        # ---------------- accept: new state in schedule order ----------------
        st[S_ACC] += 1
        if cost == cur:
            st[S_SIDE] += 1
        elif cost > cur:
            st[S_UP] += 1
        meta[M_STAMP] += 1
        acc = meta[M_STAMP]
        for i in range(n):
            rpres[srid[i]] = acc
            nor[srid[i]] = -1
        for i in range(s):
            newidx[i] = i
        for i in range(m):
            newidx[order[i]] = s + i
        for i in range(m):
            v = order[i]
            k = s + i
            sv[k] = wv[v]
            so[k] = wo[v]
            sa[k] = newidx[wa[v]]
            sb[k] = newidx[wb[v]]
            stg[k] = wt[v]
        nn = s + m
        meta[M_N] = nn
        nfresh = 0
        for k in range(nn):
            r = _reg_get(rkey, rid, meta, sv[k])
            srid[k] = r
            nor[r] = k
            fresh[k] = rpres[r] != acc
            if fresh[k]:
                nfresh += 1
        if meta[M_PN] + 5 * nfresh * nn > PH // 2 or meta[M_REG] + 2 * W > len(rpres):
            _rebuild(meta, sv, sa, sb, srid, uptr, uidx, rkey, rid, nor, pv, pop, pa, pb)
            st[S_REBUILD] += 1
        else:
            for k in range(nn):
                if fresh[k]:
                    for j in range(nn):
                        if j < k or not fresh[j]:
                            _p_pairs(pv, pop, pa, pb, meta, sv[k], srid[k], sv[j], srid[j], lim)
                    _p_pairs(pv, pop, pa, pb, meta, sv[k], srid[k], sv[k], srid[k], lim)
            _csr(nn, s, sa, sb, uptr, uidx)
        if cost < best:
            st[S_GAINS] += best - cost
            for i in range(nn):
                bv[i] = sv[i]
                bo[i] = so[i]
                ba[i] = sa[i]
                bb[i] = sb[i]
                btg[i] = stg[i]
            meta[M_BN] = nn
            meta[M_LASTIMP] = mv
    return st[S_MOVES]


# --------------------------------------------------------------------------- #
# Python driver
# --------------------------------------------------------------------------- #
def _pow2(x):
    p = 1
    while p < x:
        p <<= 1
    return p


class _Engine:
    """State arrays of one LNS lineage."""

    def __init__(self, puzzle: Puzzle, program: Program, seed: int, params: dict):
        self.puzzle = puzzle
        starts = list(dict.fromkeys(puzzle.starting_values))
        sset = set(starts)
        roots = [t for t in puzzle.targets if t not in sset]
        defs, pos = lift(puzzle, program)
        order = sorted(closure(defs, roots, sset, pos), key=lambda v: pos[v])
        s = len(starts)
        n0 = s + len(order)
        slack = int(params["slack"])
        cap = n0 + slack + 8
        idx = {v: i for i, v in enumerate(starts)}
        for k, v in enumerate(order):
            idx[v] = s + k
        self.sv = np.zeros(cap, np.int64)
        self.so = np.zeros(cap, np.int8)
        self.sa = np.zeros(cap, np.int32)
        self.sb = np.zeros(cap, np.int32)
        self.stg = np.zeros(cap, np.bool_)
        self.srid = np.zeros(cap, np.int32)
        tset = set(roots)
        for i, v in enumerate(starts):
            self.sv[i] = v
        for k, v in enumerate(order):
            op, a, b = defs[v]
            i = s + k
            self.sv[i], self.so[i], self.sa[i], self.sb[i] = v, _OPI[op], idx[a], idx[b]
            self.stg[i] = v in tset
        self.bv, self.bo, self.ba, self.bb, self.btg = (self.sv.copy(), self.so.copy(), self.sa.copy(),
                                                       self.sb.copy(), self.stg.copy())
        self.uptr = np.zeros(cap + 1, np.int32)
        self.uidx = np.zeros(2 * cap, np.int32)
        RH = _pow2(8 * (cap + 1024))
        self.rkey = np.zeros(RH, np.int64)
        self.rid = np.zeros(RH, np.int32)
        self.nor = np.full(RH // 2, -1, np.int32)
        self.rpres = np.zeros(RH // 2, np.int64)
        PH = _pow2(max(1 << 14, 8 * cap * cap))
        self.pv = np.zeros(PH, np.int64)
        self.pop = np.zeros(PH, np.int8)
        self.pa = np.zeros(PH, np.int32)
        self.pb = np.zeros(PH, np.int32)
        self.meta = np.zeros(16, np.int64)
        self.meta[M_N] = n0
        self.meta[M_S] = s
        self.meta[M_BN] = n0
        self.meta[M_LIM] = puzzle.value_limit
        self.meta[M_REGS] = puzzle.registers
        self.st = np.zeros(len(STAT_NAMES), np.int64)
        p = np.zeros(10)
        p[P_SLACK], p[P_PUP], p[P_RESET], p[P_PEQ] = params["slack"], params["p_up"], params["reset"], params["p_eq"]
        p[P_C2], p[P_M2], p[P_P3], p[P_W3], p[P_M3], p[P_P2] = (params["chain"], params["mitm"], params["p3"],
                                                                params["w3"], params["m3"], params["p2"])
        self.prm = p
        self.seed = seed
        self.calls = 0
        _rebuild(self.meta, self.sv, self.sa, self.sb, self.srid, self.uptr, self.uidx, self.rkey, self.rid,
                 self.nor, self.pv, self.pop, self.pa, self.pb)

    @property
    def best_len(self):
        return int(self.meta[M_BN] - self.meta[M_S])

    def run(self, deadline: float):
        chunk = 64
        while True:
            now = time.time()
            if now >= deadline or self.meta[M_N] <= self.meta[M_S]:
                break
            t = time.time()
            self.calls += 1
            _run(chunk, (self.seed * 1000003 + self.calls) & 0x7FFFFFFF, self.prm, self.meta, self.st,
                 self.sv, self.so, self.sa, self.sb, self.stg, self.srid,
                 self.bv, self.bo, self.ba, self.bb, self.btg,
                 self.uptr, self.uidx, self.rkey, self.rid, self.nor, self.rpres,
                 self.pv, self.pop, self.pa, self.pb)
            dt = time.time() - t
            left = deadline - time.time()
            target = min(0.05, max(left, 0.0))
            if dt < 1e-4:
                chunk = min(chunk * 4, 1 << 16)
            else:
                chunk = int(min(max(chunk * target / dt, 8), chunk * 4, 1 << 16))

    def best_program(self):
        s = int(self.meta[M_S])
        n = int(self.meta[M_BN])
        sv = self.bv
        defs = {int(sv[i]): (_OPC[self.bo[i]], int(sv[self.ba[i]]), int(sv[self.bb[i]])) for i in range(s, n)}
        order = [int(sv[i]) for i in range(s, n)]
        prog = emit(self.puzzle, defs, order)
        if prog is None:
            prog = realise(self.puzzle, defs, [{v: k for k, v in enumerate(order)}])
        if prog is None:
            return None
        check_program(self.puzzle, prog)
        return prog

    def stats(self):
        return {k: int(v) for k, v in zip(STAT_NAMES, self.st)}


def warmup(puzzle: Puzzle, program: Program) -> None:
    """Compile (or load from cache) the numba kernels outside any time budget."""
    eng = _Engine(puzzle, program, 1, dict(DEFAULTS))
    _run(1, 1, eng.prm, eng.meta, eng.st, eng.sv, eng.so, eng.sa, eng.sb, eng.stg, eng.srid,
         eng.bv, eng.bo, eng.ba, eng.bb, eng.btg, eng.uptr, eng.uidx, eng.rkey, eng.rid, eng.nor, eng.rpres,
         eng.pv, eng.pop, eng.pa, eng.pb)


def _valid(puzzle, prog):
    try:
        check_program(puzzle, prog)
        return True
    except Exception:
        return False


def improve(puzzle: Puzzle, programs, time_limit: float = 30.0, seed: int = 1, lineages: int = 1,
            lineage_gap: float = 0.08, stats: dict | None = None, **params) -> Program:
    """Value-set LNS from the shortest valid program of `programs` (one program or a list).

    lineages > 1: also run from up to lineages-1 other distinct programs within `lineage_gap` of
    the best (half the time on the best one, the rest shared), then spend nothing more.
    Returns a verified program, never longer than the best valid input."""
    t_end = time.time() + time_limit
    if not programs or (len(programs[0]) > 0 and isinstance(programs[0][0], str)):
        programs = [programs]          # a single program
    pool = sorted({tuple(tuple(i) for i in p) for p in programs if _valid(puzzle, p)}, key=len)
    if not pool:
        raise ValueError(f"{puzzle.id}: no valid input program")
    best = [tuple(i) for i in pool[0]]
    prm = dict(DEFAULTS)
    prm.update(params)
    st = stats if stats is not None else {}
    starts = [list(p) for p in pool[:1]]
    if lineages > 1:
        for p in pool[1:]:
            if len(starts) >= lineages:
                break
            if len(p) <= len(best) * (1 + lineage_gap):
                starts.append(list(p))
    for k, prog in enumerate(starts):
        now = time.time()
        if now >= t_end:
            break
        share = (t_end - now) * (0.5 if (k == 0 and len(starts) > 1) else 1.0 / (len(starts) - k))
        try:
            eng = _Engine(puzzle, prog, seed + 7919 * k, prm)
            eng.run(min(t_end, now + share))
            if eng.best_len < len(best):
                out = eng.best_program()
                if out is not None and len(out) < len(best):
                    best = [tuple(i) for i in out]
            for key_, v in eng.stats().items():
                st[key_] = st.get(key_, 0) + v
        except Exception as e:  # never lose the input
            st["errors"] = st.get("errors", 0) + 1
            st["last_error"] = repr(e)
    check_program(puzzle, best)
    return best
