"""G (issue #7): two deterministic alternative-plan families for the U7 window (opt-in research code).

Context.  `pulse_sbalt.alternatives` offers, for each window goal, the split-beam anchor plan (slot 0) plus up to
nalt-1 other width-8 plans from `split_beam_la.plan_alts`.  Those plans are all residual-beam derivations that
only use values already in the frozen pool (V u E1 u E2); no plan ever uses another *remaining target* as an
operand and no plan builds a helper in order to serve several targets.  Two families add such plans:

  F1 "chain"   goal t derived from another remaining target u (built first, by u's own pool plan):
                 t = u +- d        (d = |t-u|, pool cost <= 1)
                 t = u * q +- r    (q = t//u or t//u+1 >= 2 cheap, r = |t - u*q| cheap or 0)
                 t = u / y         (u = t*y, y cheap)
               The plan of t then *contains* u's plan: a locally longer first action whose extra values are
               shared with u's own list in the window union (the "target reused as an intermediate" motif).
  F2 "qr"      shared quotient helper bundles: h = x*h' ... precisely M12's bundle rule (cheap x, h in
               {t//x, t//x+1}, residual small) but offered as ordinary alternatives for *every* goal of the
               bundle, so that the exact window union decides.  Plan for g in bundle(h):
                 plan(h) ; e = y*h ; g = e +- s       (y cheap, s small / cheap)
               M12 instead builds h as a separate round, gated by a quick-estimate margin, and only if h is in
               no shortlisted plan.

Both families append at most `maxx` extra alternatives per goal AFTER the base list (slot 0 and the base
alternatives are untouched: with families=() the output is bit-identical to `pulse_sbalt.alternatives`).
Extras are deduplicated by new-value set against the base list and each other for the local objective; recipes
with an identical value set but a different recipe are kept as `witnesses` (value set -> list of recipes) for
allocation studies.  Every recipe is self-contained: operands are starts, defs of the frozen pool, or earlier
steps of the same plan; results are positive, <= value limit; division exact.  Failures are counted, never
silently ignored.

`patched(families)` is a context manager that swaps `rank_manifest.alternatives` so that `rank_manifest.run_loop`
/ `continue_from` (identical selection, pool and continuation) use the extended generator.
"""
from __future__ import annotations

import contextlib
import copy
import time

from . import pulse_sbalt as PS
from . import rank_manifest as rm
from .split_beam import Pool, materialise, plan_target

FAMILIES = ("chain", "qr")
STATS: dict = {}          # counters, reset by reset_stats()


def reset_stats() -> None:
    STATS.clear()
    for k in ("calls", "cand_chain", "cand_qr", "kept_chain", "kept_qr", "dup_value_set", "witness_variants",
              "fail_chain", "fail_qr", "gen_cpu"):
        STATS[k] = 0.0 if k == "gen_cpu" else 0


reset_stats()


# ---------------------------------------------------------------------------------------------- helpers
def _shadow(pool: Pool) -> Pool:
    sh = copy.copy(pool)
    sh.defs, sh.pos = dict(pool.defs), dict(pool.pos)
    return sh


def _apply(op: str, a: int, b: int) -> int:
    return {"+": a + b, "-": a - b, "*": a * b, "/": (a // b if b and a % b == 0 else -1)}[op]


def _newvals(pool: Pool, sh: Pool, new: list) -> list:
    seen, out = set(), []
    for v in new:
        if v not in seen and v in sh.defs and v not in pool.defs:
            seen.add(v)
            out.append((v,) + tuple(sh.defs[v]))
    return out


def _cheap(pool: Pool, v: int) -> bool:
    return v > 0 and pool.cost(v) <= 1


def _cheap2(pool: Pool, v: int) -> bool:
    """Reachable from the frozen pool with at most two writes (V u E1 u E2)."""
    return v > 0 and pool.cost(v) <= 2


def _small(pool: Pool, r: int, h: int) -> bool:
    return r == 0 or _cheap(pool, r) or r.bit_length() <= h.bit_length() // 2


def _prep(sh: Pool, pool: Pool, pwidth: int, depth: int, v: int, new: list, maxc: int = 12,
          low: bool = False) -> bool:
    """Make `v` available in `sh`: pool plan (width pwidth) if not already there. False if too expensive."""
    if v in sh.starts or v in sh.defs:
        return True
    c, steps = plan_target(pool, v, width=pwidth, depth=depth, nprod=3)
    if steps is not None and c > 1 and not low:      # the same re-plan run_loop applies to window goals
        c2, s2 = plan_target(pool, v, width=8, depth=depth)
        if s2 is not None and c2 < c:
            c, steps = c2, s2
    if steps is None or c > maxc:
        return False
    new += materialise(sh, steps)
    return v in sh.defs or v in sh.starts


def _close(sh: Pool, pool: Pool, t: int, op: str, a: int, b: int, new: list) -> bool:
    r = _apply(op, a, b)
    if r != t or not 0 < t <= pool.L or t in sh.defs or t in sh.starts:
        return False
    sh.add(t, (op, a, b), new)
    return True


def _residual(sh, pool, pwidth, depth, r, new) -> bool:
    if r == 0:
        return True
    if r in sh.defs or r in sh.starts:
        return True
    if pool.cost(r) <= 2:
        sh.mat(r, new)
        return r in sh.defs or r in sh.starts
    return _prep(sh, pool, pwidth, depth, r, new, maxc=3, low=True)


# ---------------------------------------------------------------------------------------------- family 1
def chain_candidates(pool: Pool, t: int, rem, pwidth: int = 2, depth: int = 10):
    """[(tag, N)] plans for t that start from another remaining target u. N = new values (v, op, a, b)."""
    out = []
    L = pool.L
    for u in sorted(rem):
        if u == t:
            continue
        rels = []
        d = abs(t - u)
        if d and _cheap2(pool, d) and d != u and d != t:
            rels.append(("+" if t > u else "-", u, d, "diff"))
        for q in {t // u, t // u + 1} if u < t else set():
            if q >= 2 and _cheap2(pool, q) and u * q <= L:
                r = abs(t - u * q)
                if r == 0:
                    rels.append(("*", u, q, "mulq"))
                elif _cheap2(pool, r) and u * q != t:
                    rels.append(("mulr", u, q, r))
        if u > t and u % t == 0 and _cheap2(pool, u // t):
            rels.append(("/", u, u // t, "div"))      # t = u / y
        for rel in rels:
            STATS["cand_chain"] += 1
            sh = _shadow(pool)
            new: list = []
            try:
                if not _prep(sh, pool, pwidth, depth, u, new):
                    STATS["fail_chain"] += 1
                    STATS["fail_chain_prep_u"] = STATS.get("fail_chain_prep_u", 0) + 1
                    continue
                upre = list(new)
                op, a, b, tag = rel
                if op == "mulr":
                    q, r = b, tag
                    e = u * q
                    sh.mat(q, new)
                    if not (_close_mid(sh, pool, e, "*", u, q, new) and _residual(sh, pool, pwidth, depth, r, new)):
                        STATS["fail_chain"] += 1
                        continue
                    ok = _close(sh, pool, t, "+" if t > e else "-", e, r, new)
                    tg = "mulr"
                else:
                    if op == "/":
                        ok = False
                        sh.mat(b, new)
                        ok = _close(sh, pool, t, "/", u, b, new)
                    else:
                        sh.mat(b, new)
                        ok = _close(sh, pool, t, op, u, b, new)
                    tg = tag
                if not ok:
                    STATS["fail_chain"] += 1
                    STATS["fail_chain_close"] = STATS.get("fail_chain_close", 0) + 1
                    continue
                N = _newvals(pool, sh, new)
                if N and N[-1][0] == t:
                    nu = len(_newvals(pool, sh, upre))
                    out.append((f"chain:{tg}:{u}", N, len(N) - nu))
            except (AssertionError, KeyError, RecursionError) as ex:
                STATS["fail_chain"] += 1
                k = "fail_chain_exc_" + type(ex).__name__
                STATS[k] = STATS.get(k, 0) + 1
    return out


def _close_mid(sh, pool, e, op, a, b, new) -> bool:
    if e in sh.defs or e in sh.starts:
        return True
    r = _apply(op, a, b)
    if r != e or not 0 < e <= pool.L:
        return False
    sh.add(e, (op, a, b), new)
    return True


# ---------------------------------------------------------------------------------------------- family 2
_BUNDLE_CACHE: dict = {}


def bundles(pool: Pool, rem, pwidth: int = 2, depth: int = 10, ntop: int = 8, nx: int = 6, max_targets: int = 4):
    """M12-style shared-helper bundles over the current remaining targets: [(h, served_targets)].
    Same proposal rule as `shared_helpers.propose` (cheap x near half the bits of t, h in {t//x, t//x+1}, small
    residual, bundle must serve >= 2 targets) without its shortlist/quick-saving gates; cached per pool state."""
    import numpy as np
    key = (frozenset(rem), frozenset(pool.defs), pool.stamp, pool.L)
    if key in _BUNDLE_CACHE:
        return _BUNDLE_CACHE[key]
    if len(_BUNDLE_CACHE) > 4:
        _BUNDLE_CACHE.clear()
    exp = []
    for t in sorted(rem):
        c, s = plan_target(pool, t, width=pwidth, depth=depth, nprod=3)
        if s is not None and c >= 3:
            exp.append((c, t))
    exp.sort(key=lambda x: (-x[0], x[1]))
    exp = exp[:ntop]
    res = []
    if len(exp) >= 2:
        Av = np.array(sorted(int(v) for v, c in zip(pool.Av, pool.Ac) if c <= 1 and v >= 2), dtype=np.int64)
        cand: dict = {}
        if len(Av):
            bits = np.array([int(a).bit_length() for a in Av])
            for c, t in exp:
                hb = t.bit_length() / 2
                order = np.argsort(np.abs(bits - hb), kind="stable")[:nx]
                for k in order:
                    x = int(Av[k])
                    q = t // x
                    for h in (q, q + 1):
                        if h < 2 or h > pool.L:
                            continue
                        if _small(pool, abs(t - x * h), h):
                            cand.setdefault(h, set()).add(t)
        for h in sorted(cand):
            if pool.cost(h) <= 1:
                continue
            served = set(cand[h])
            for c, u in exp:
                if u in served:
                    continue
                y = (u + h // 2) // h
                if y >= 1 and _cheap(pool, y) and _small(pool, abs(u - y * h), h):
                    served.add(u)
            if len(served) >= 2:
                price = {t: c for c, t in exp}
                served = tuple(sorted(sorted(served, key=lambda u: (-price.get(u, 0), u))[:max_targets]))
                res.append((h, served))
    _BUNDLE_CACHE[key] = res
    return res


def qr_candidates(pool: Pool, t: int, rem, pwidth: int = 2, depth: int = 10):
    """[(tag, N)] bundle plans for goal t: plan(h) ; e = y*h ; t = e +- s."""
    out = []
    for h, served in bundles(pool, rem, pwidth, depth):
        if t not in served:
            continue
        STATS["cand_qr"] += 1
        y = (t + h // 2) // h
        if y < 1 or not _cheap(pool, y) or y * h > pool.L:
            STATS["fail_qr"] += 1
            continue
        sh = _shadow(pool)
        new: list = []
        try:
            if not _prep(sh, pool, pwidth, depth, h, new):
                STATS["fail_qr"] += 1
                continue
            e = y * h
            if y == 1:
                e = h
            else:
                sh.mat(y, new)
                if not _close_mid(sh, pool, e, "*", y, h, new):
                    STATS["fail_qr"] += 1
                    continue
            s = abs(t - e)
            if s == 0:
                ok = t in sh.defs
            else:
                ok = _residual(sh, pool, pwidth, depth, s, new) and _close(
                    sh, pool, t, "+" if t > e else "-", e, s, new)
            if not ok:
                STATS["fail_qr"] += 1
                continue
            N = _newvals(pool, sh, new)
            if N and N[-1][0] == t:
                out.append((f"qr:{h}", N, len(N)))
        except (AssertionError, KeyError, RecursionError):
            STATS["fail_qr"] += 1
    return out


# ---------------------------------------------------------------------------------------------- merge
def alternatives_ext(pool: Pool, t: int, anchor, nalt: int, targets: frozenset, awidth: int = 8, depth: int = 10,
                     beta: float = 7.0, slack: int = 2, families=("chain", "qr"), maxx: int = 3,
                     maxextra_len: int = 4, info: dict | None = None) -> list:
    """`pulse_sbalt.alternatives` + at most `maxx` extras per family, appended after the base list.
    Extra plans longer than (shortest base plan + maxextra_len) are dropped (bounded first action)."""
    base = PS.alternatives(pool, t, anchor, nalt, targets, awidth, depth, beta, slack)
    if not families or nalt <= 1:
        return base
    t0 = time.process_time()
    STATS["calls"] += 1
    rem = set(targets) - pool.starts - set(pool.defs)
    seen = {frozenset(s[0] for s in N) for _, N in base}
    recipes = {frozenset(s[0] for s in N): [tuple(N)] for _, N in base}
    shortest = min(len(N) for _, N in base) if base else 0
    out = list(base)
    witness = info if info is not None else {}
    for fam in families:
        gen = chain_candidates if fam == "chain" else qr_candidates
        cands = gen(pool, t, rem, 2, depth)
        keep = []
        for tag, N, marg in cands:
            if (marg > shortest) if fam == "chain" else (len(N) > shortest + maxextra_len):
                continue
            key = frozenset(s[0] for s in N)
            if key in seen:
                STATS["dup_value_set"] += 1
                if tuple(N) not in recipes.setdefault(key, []):
                    recipes[key].append(tuple(N))
                    STATS["witness_variants"] += 1
                continue
            seen.add(key)
            recipes[key] = [tuple(N)]
            helpers = sum(1 for s in N if s[0] not in targets)
            keep.append((marg, helpers, tag, N))
        keep.sort(key=lambda x: (x[0], x[1], x[2]))
        for ln, hp, tag, N in keep[:maxx]:
            out.append((None, N))
            witness.setdefault("tags", {})[tuple(s[0] for s in N)] = tag
            STATS["kept_" + fam] += 1
    witness.setdefault("recipes", {}).update({tuple(sorted(k)): v for k, v in recipes.items() if len(v) > 1})
    STATS["gen_cpu"] += time.process_time() - t0
    return out


@contextlib.contextmanager
def patched(families=("chain", "qr"), **kw):
    """Swap rank_manifest.alternatives for the extended generator (restores on exit)."""
    old = rm.alternatives

    def alt(pool, t, anchor, nalt, targets, awidth=8, depth=10, beta=7.0, slack=2):
        return alternatives_ext(pool, t, anchor, nalt, targets, awidth, depth, beta, slack, families=families, **kw)

    rm.alternatives = alt
    try:
        yield
    finally:
        rm.alternatives = old


# ---------------------------------------------------------------------------------------------- window
def window_lists(puzzle, pool: Pool, dec, alt):
    """Mirror of run_loop's window: (order, lists). `alt` has the signature of `pulse_sbalt.alternatives`."""
    P = dec.params
    t, steps, prices = dec.t, dec.steps, dec.prices
    targets = frozenset(puzzle.targets)
    width, pwidth, depth, beta, awidth, slack = (P["width"], P["pwidth"], P["depth"], P["beta"], P["awidth"],
                                                 P["slack"])
    order = [t]
    lists = {t: alt(pool, t, steps, P["nalt"], targets, awidth, depth, beta, slack)}
    if P["window"] > 1:
        for cu, u, su in sorted(prices, key=lambda x: (x[0], x[1])):
            if len(order) >= P["window"]:
                break
            if u == t or su is None:
                continue
            if cu > 1 and width > pwidth:
                c2, s2 = plan_target(pool, u, width=width, depth=depth, beta=beta)
                if s2 is not None and c2 < cu:
                    su = s2
            lu = alt(pool, u, su, P["nalt"], targets, awidth, depth, beta, slack)
            if lu[0][1] and lu[0][1][-1][0] == u:
                order.append(u)
                lists[u] = lu
    return order, lists


def decide(puzzle, pool, dec, alt, node_cap: int = 200_000, nalt: int | None = None, base_len: int | None = None,
           tags: dict | None = None, always_info: bool = False):
    """Window selection exactly as run_loop does it.  Returns dict with
    defs (committed defs, always explicit), anchor (bool), info (select_window info), slot (index within t's list
    of the committed plan), family (committed plan is an appended extra), tag, lists, order."""
    if nalt is not None:
        dec = copy.copy(dec)
        dec.params = dict(dec.params, nalt=nalt)
    order, lists = window_lists(puzzle, pool, dec, alt)
    t = dec.t
    a_defs = [list(s) for s in lists[t][0][1]]
    if len(lists[t]) <= 1 and not always_info:
        return {"defs": a_defs, "anchor": True, "info": None, "lists": lists, "order": order, "slot": 0,
                "family": False, "tag": None, "n_plans": 1}
    opt, info = PS.select_window(PS.fixture_for(pool, puzzle, lists), order, "exact", node_cap)
    anchor_src = sum(len(lists[g]) for g in sorted(lists) if g < t)
    slot = opt.src - anchor_src
    defs = [list(x) for x in opt.steps]
    fam = base_len is not None and slot >= base_len
    tag = (tags or {}).get(tuple(x[0] for x in defs)) if fam else None
    return {"defs": defs, "anchor": slot == 0, "info": info, "lists": lists, "order": order, "slot": slot,
            "family": fam, "tag": tag, "n_plans": len(lists[t])}
