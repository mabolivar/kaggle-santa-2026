"""Wave 5 G: global multi-target arithmetic construction (generator + choosers).

GroupGenerator.propose(state, caps) -> menu of <= menu_max plans, always containing the unchanged builder step.
Alternatives commit 2..6 writes that cover 2..4 outstanding targets together through a shared intermediate,
a difference relation (t2 = t1 +- d), a ratio relation (t2 = t1 * q or t1 / q) or a common factor
(t = g * q), plus a few single-target independent plans from the builder's own pricing. Every alternative is
executed value-exactly against the state's pool and returned only if check_plan accepts it.

Rules: stateless (menu = f(state), memoised by state_key only); no teacher, no future incumbent writes; the
baseline plan object is returned unchanged. Choosers (no teacher calls) read plan features from the
generator's meta (or recompute them from the plan alone).
"""
from __future__ import annotations

import json
import math
from itertools import combinations

from . import w5_contract as W
from .split_beam import expand, materialise, plan_target

NAME = "w5_group_generator_v1"
MAX_W = W.MENU_MAX_WRITES


class _Fail(Exception):
    pass


def _run(pool, fn):
    """Execute fn(pool, new) on the pool, return the writes it created, then restore the pool."""
    d0, p0 = dict(pool.defs), dict(pool.pos)
    new: list = []
    try:
        fn(pool, new)
        return [(pool.defs[v][0], pool.defs[v][1], pool.defs[v][2], v) for v in new]
    except (AssertionError, KeyError, ValueError, _Fail):
        return None
    finally:
        pool.defs, pool.pos = d0, p0


def _steps_for(pool, t, e, st):
    """Steps for t = e +- r with e produced by step ``st`` and r planned from the pool."""
    r = abs(t - e)
    if r == 0:
        return [(t, 0, st)]
    c, rs = plan_target(pool, r, width=2, depth=10, nprod=3)
    if rs is None:
        raise _Fail
    return [(t, r, st)] + list(rs)


def _mat_steps(pool, steps, new):
    new += materialise(pool, steps)


def _cost(pool, v):
    return 0 if v == 0 else pool.cost(v)


def _yard_price(state, plan, yard):
    """(sum of builder prices of the yard targets after ``plan`` is applied, {t: drop vs now}). The plan may be
    longer than 6 writes: this is a hypothetical, never offered whole."""
    succ = W.apply(state, plan)
    pool = W.builder_pool(succ, W.BUILDER_K)
    pool0 = W.builder_pool(state, W.BUILDER_K)
    for pl in (pool, pool0):
        if pl.dirty:
            pl.build()
    tot, drops = 0, {}
    for t in yard:
        if t in succ.values:
            drops[t] = 0
            continue
        c, st = plan_target(pool, t, width=2, depth=10, nprod=3)
        c = c if st is not None else 30
        c0, st0 = plan_target(pool0, t, width=2, depth=10, nprod=3)
        c0 = c0 if st0 is not None else 30
        tot += c
        drops[t] = c0 - c
    return tot, drops


def _e_of(st):
    return st[1] if st[0] == "s" else st[1] * st[2]


def _first_key(steps):
    """Identity of a plan's first split (the top-level step)."""
    r, rr, st = steps[0]
    return (rr, st[0], tuple(x for x in st[1:3] if isinstance(x, int)))


def _seed_steps(pool, e, st):
    """Steps that make the value e (a split_beam 's' or 'p' step with zero residual)."""
    return [(e, 0, st)]


def _hit_targets(pool, e, rem, price):
    """[(residual cost, target)] of outstanding targets t with t = e +- r and r held or cheap (cost <= 2)."""
    out = []
    for t in rem:
        if t not in price:
            continue
        r = abs(t - e)
        c = 0 if r == 0 else pool.cost(r)
        if r == 0 or c <= 2:
            out.append((c if r else -1, t))
    out.sort()
    return out


class GroupGenerator:
    name = NAME

    def __init__(self, n_cheap: int = 6, n_far: int = 2, max_group: int = 4, memo_cap: int = 4000,
                 recipe_reprice: int = 4):
        self.recipe_reprice = recipe_reprice      # cap on hypothetical-recipe re-pricings per state
        self.n_cheap, self.n_far, self.max_group, self.memo_cap = n_cheap, n_far, max_group, memo_cap
        self._memo: dict = {}
        self.stats = {"calls": 0, "hits": 0, "nonbaseline_states": 0}

    # ------------------------------------------------------------------------------------------ public
    def propose(self, state: W.State, caps: dict) -> list[W.Plan]:
        cap = int(caps.get("menu_max", 8))
        key = (state.state_key, cap)
        self.stats["calls"] += 1
        if key in self._memo:
            self.stats["hits"] += 1
            return list(self._memo[key])
        menu = self._build(state, cap)
        if len(self._memo) > self.memo_cap:
            self._memo.clear()
        self._memo[key] = tuple(menu)
        if len(menu) > 1:
            self.stats["nonbaseline_states"] += 1
        return menu

    # ------------------------------------------------------------------------------------------ build
    def _build(self, state: W.State, cap: int) -> list[W.Plan]:
        base = W.builder_step(state)
        pool, prices = W.builder_options(state)
        feas = [(c, t, s) for c, t, s in prices if s is not None]
        price = {t: c for c, t, s in feas}
        steps_of = {t: s for c, t, s in feas}
        rem = list(state.remaining)
        cands: dict[str, W.Plan] = {}

        def offer(writes, kind, covers_hint, meta):
            if not writes or len(writes) > MAX_W:
                return None
            try:
                p = W.make_plan(writes, kind, NAME, covers=covers_hint, meta=meta)
                prod = W.check_plan(state, p)
            except W.ContractError:
                return None
            if len(writes) == 1:
                if len(prod) != len(state.remaining):          # a lone write must finish the puzzle
                    return None
                p = W.make_plan(writes, "terminal", NAME, covers=prod, meta=meta)
            if p.plan_id == base.plan_id or p.plan_id in cands:
                return None
            if not W.is_alternative_shape(p, state):
                return None
            cands[p.plan_id] = p
            return p

        # candidate targets: cheapest feasible, plus far-apart (in sorted target order) partners
        order = {t: i for i, t in enumerate(rem)}
        C = [t for c, t, s in feas][: self.n_cheap]
        if feas:
            anchor = feas[0][1]
            far = sorted((t for c, t, s in feas if t not in C and c <= MAX_W + 2),
                         key=lambda t: (-abs(order[t] - order[anchor]), t))
            C += far[: self.n_far]
        near = {}                                               # other remaining targets for reuse accounting

        def natural(t):
            return lambda pl, new: _mat_steps(pl, steps_of[t], new)

        # ---- pair relations
        pair_plans: list = []
        for a, b in combinations(C, 2):
            if price[a] + price[b] > 2 * MAX_W + 2:
                continue
            for relname, fn, est in self._pair_variants(pool, a, b, price, steps_of):
                if est > MAX_W + 1:
                    continue
                w = _run(pool, fn)
                if w is None:
                    continue
                meta = {"group": [a, b], "relation": relname, "est_indep": price[a] + price[b], "est": est}
                p = offer(w, "joint", (a, b), meta)
                if p is not None:
                    pair_plans.append((p, fn, (a, b)))
        # ---- extend the best pair plans to groups of 3..4
        pair_plans.sort(key=lambda x: (len(x[0].writes), x[0].plan_id))
        for p, fn, grp in pair_plans[:3]:
            cur_fn, cur_grp, cur_w = fn, tuple(grp), len(p.writes)
            for _ in range(self.max_group - 2):
                best = None
                for c in C:
                    if c in cur_grp:
                        continue
                    ext = self._extension(pool, cur_fn, c)
                    if ext is None:
                        continue
                    efn, relname = ext
                    w = _run(pool, efn)
                    if w is None or len(w) > MAX_W:
                        continue
                    key = (len(w), c)
                    if best is None or key < best[0]:
                        best = (key, efn, c, w, relname)
                if best is None:
                    break
                _, cur_fn, c, w, relname = best
                cur_grp += (c,)
                meta = {"group": list(cur_grp), "relation": "chain:" + relname,
                        "est_indep": sum(price[g] for g in cur_grp)}
                offer(w, "joint", cur_grp, meta)
        # ---- shared-intermediate bundles: a value e (2..6 writes) that makes many outstanding targets cheap
        for e, st, ce, w0 in self._bundle_seeds(pool, rem, price):
            hits = _hit_targets(pool, e, rem, price)
            if len(hits) < 2:
                continue
            cov = [t for r, t in hits][:3]

            for variant, covs in (("seed_only", ()), ("seed_cover", tuple(cov))):
                def fn2(pl, new, covs=covs, e=e, st=st):
                    _mat_steps(pl, _seed_steps(pl, e, st), new)
                    for t in covs:
                        if t != e:
                            _mat_steps(pl, _steps_for(pl, t, e, ("s", e)), new)
                w = _run(pool, fn2)
                if w is None or len(w) < 2:
                    continue
                meta = {"group": list(covs) or [t for r, t in hits][:4], "relation": "bundle_" + variant,
                        "shared_e": e, "hits": len(hits)}
                offer(w, "joint", covs, meta)
        # ---- partial commitments: dependency-closed prefixes of whole-target plans (the builder's own steps and
        # alternative first splits), and two targets started together (interleaved prefixes, shared writes kept once)
        def alt_steps(t):
            out = [(price[t], steps_of[t], "natural")]
            seen_first = {_first_key(steps_of[t])}
            for dc, rr, st in expand(pool, t, 2, 6, 7.0)[:12]:
                if rr == 0 or rr >= t:
                    continue
                try:
                    stp = _steps_for(pool, t, _e_of(st), st)
                except _Fail:
                    continue
                k = _first_key(stp)
                if k in seen_first:
                    continue
                seen_first.add(k)
                out.append((dc, stp, "alt"))
            out.sort(key=lambda x: x[0])
            return out[:3]

        prefixes: dict = {}
        for t in C[:4]:
            for c, stp, tag in alt_steps(t):
                w = _run(pool, lambda pl, new, stp=stp: _mat_steps(pl, stp, new))
                if not w:
                    continue
                prefixes.setdefault(t, []).append((c, w, tag))
                if len(w) <= MAX_W:
                    offer(w, "independent", (t,), {"group": [t], "relation": "full_" + tag, "est": c})
                else:
                    for k in sorted({MAX_W, MAX_W - 1, max(2, len(w) // 2)}, reverse=True):
                        if 2 <= k < len(w):
                            offer(w[:k], "independent", (), {"group": [t], "relation": f"prefix_{tag}", "est": c})
                            break
        for a, b in combinations(C[:4], 2):
            pa, pb = prefixes.get(a), prefixes.get(b)
            if not pa or not pb:
                continue
            wa, wb = pa[0][1], pb[0][1]
            have, merged = set(), []
            for x in wa[: MAX_W // 2] + wb[: MAX_W // 2]:
                if x[3] not in have:
                    have.add(x[3])
                    merged.append(x)
            # keep executable order (dependencies first): wa and wb are each ordered; their union is valid
            if len(merged) >= 2:
                offer(merged, "joint", (), {"group": [a, b], "relation": "interleave",
                                           "est_indep": price[a] + price[b]})
        # ---- individually costlier, jointly cheaper: a non-cheapest recipe for target a, selected by re-pricing the
        # other near-term targets (yard) after the hypothetical recipe (capped at self.recipe_reprice re-pricings)
        if self.recipe_reprice and len(feas) >= 2:
            yard = [t for c, t, s_ in feas][:8]
            a = feas[0][1]
            others = [t for t in yard if t != a]
            nat_total = price[a] + _yard_price(state, W.make_plan(_run(pool, natural(a)) or [], "stress", NAME), others)[0] \
                if _run(pool, natural(a)) else None
            seen_first = {_first_key(steps_of[a])}
            n_rep = 0
            for dc, rr, st in expand(pool, a, 2, 6, 7.0)[:12]:
                if n_rep >= self.recipe_reprice or nat_total is None:
                    break
                if rr == 0 or rr >= a:
                    continue
                try:
                    stp = _steps_for(pool, a, _e_of(st), st)
                except _Fail:
                    continue
                k = _first_key(stp)
                if k in seen_first:
                    continue
                seen_first.add(k)
                w = _run(pool, lambda pl, new, stp=stp: _mat_steps(pl, stp, new))
                if not w or len(w) < 2:
                    continue
                try:
                    full = W.make_plan(w, "stress", NAME)
                    W.check_plan(state, full)
                except W.ContractError:
                    continue
                n_rep += 1
                after, drops = _yard_price(state, full, others)
                total = len(w) + after
                if total < nat_total and len(w) > price[a]:        # costlier alone, cheaper together
                    off = w[:MAX_W]
                    offer(off, "joint", (a,) if len(w) <= MAX_W else (),
                          {"group": [a] + [t for t, d in drops.items() if d > 0], "relation": "recipe_joint",
                           "recipe_len": len(w), "natural_len": price[a], "est_total": total, "nat_total": nat_total,
                           "price_drops": {str(t): d for t, d in drops.items() if d > 0}})
        # ---- independent single-target plans (builder pricing), cheapest first
        n_ind = 0
        for c, t, s in feas:
            if n_ind >= 3:
                break
            if t in base.covers:
                continue
            w = _run(pool, natural(t))
            if w is None:
                continue
            if offer(w, "independent", (t,), {"group": [t], "relation": "independent", "est": c}) is not None:
                n_ind += 1

        alts = []
        for p in cands.values():
            f = plan_features(state, p)
            alts.append(dataclass_with_meta(p, f))
        cat = {"shared_e": 0, "diff": 0, "ratio_up": 0, "ratio_down": 0, "gcd": 0}

        def category(p):
            r = meta_of(p).get("relation", "")
            if r.startswith("chain") or r in cat or r == "recipe_joint":
                return 0
            if r.startswith("bundle"):
                return 1
            if r == "interleave":
                return 2
            if r.startswith("full") or r.startswith("prefix"):
                return 3
            return 4

        def rank(p):
            f = meta_of(p)
            return (len(p.writes) / max(1, f["covered"]) if f["covered"] else 99.0, len(p.writes), p.plan_id)
        buckets: dict = {}
        for p in sorted(alts, key=rank):
            buckets.setdefault(category(p), []).append(p)
        pick = []
        while len(pick) < cap - 1 and any(buckets.values()):
            for c in sorted(buckets):
                if buckets[c] and len(pick) < cap - 1:
                    pick.append(buckets[c].pop(0))
        for p in pick:
            FEATS[(state.state_key, p.plan_id)] = meta_of(p)
        FEATS[(state.state_key, base.plan_id)] = plan_features(state, base)
        return [base] + pick

    def _bundle_seeds(self, pool, rem, price, top: int = 6):
        """Candidate shared values e: children of every outstanding target's expansion, not yet held, buildable
        in <= MAX_W writes. Ranked by the number of outstanding targets within a cheap residual of e."""
        seen, rows = set(), []
        for t in rem:
            for dc, rr, st in expand(pool, t, 2, 6, 7.0):
                if st[0] not in "sp":
                    continue
                e = st[1] if st[0] == "s" else st[1] * st[2]
                if e in seen or e in pool.V or e in pool.defs or e in pool.starts:
                    continue
                seen.add(e)
                ce = _cost(pool, e) if st[0] == "s" else _cost(pool, st[1]) + _cost(pool, st[2]) + 1
                if not 1 <= ce <= MAX_W:
                    continue
                rows.append((e, st, ce))
        scored = []
        for e, st, ce in rows:
            h = _hit_targets(pool, e, rem, price)
            if len(h) >= 2:
                sav = sum(price[t] - 1 - r for r, t in h if t in price)
                scored.append((-(sav - ce), -len(h), e, st, ce))
        scored.sort(key=lambda x: x[:3])
        return [(e, st, ce, None) for _, _, e, st, ce in scored[:top]]

    # ------------------------------------------------------------------------------------------ relations
    def _pair_variants(self, pool, a, b, price, steps_of):
        """Yield (relation, executor, estimated writes) for the target pair (a, b)."""
        out = []
        ch = {}
        for t in (a, b):
            for dc, rr, st in expand(pool, t, 2, 6, 7.0):
                if st[0] in "sp":
                    e = st[1] if st[0] == "s" else st[1] * st[2]
                    if e not in ch and e not in (a, b):
                        ch[e] = st
        scored = []
        for e, st in ch.items():
            ce = (_cost(pool, st[1]) if st[0] == "s" else _cost(pool, st[1]) + _cost(pool, st[2]) + 1)
            ra, rb = abs(a - e), abs(b - e)
            est = ce + sum(_cost(pool, r) + (1 if r else 0) for r in (ra, rb))
            if est <= MAX_W + 1:
                scored.append((est, e, st))
        scored.sort()
        for est, e, st in scored[:2]:
            def fn(pl, new, e=e, st=st):
                _mat_steps(pl, _steps_for(pl, a, e, st), new)
                _mat_steps(pl, _steps_for(pl, b, e, ("s", e)), new)
            out.append(("shared_e", fn, est))
        # difference relation: one target is the anchor, the other = anchor +- d
        for x, y in ((a, b), (b, a)):
            r = abs(y - x)
            if r and _cost(pool, r) <= 2:
                est = price[x] + _cost(pool, r) + 1

                def fn(pl, new, x=x, y=y):
                    _mat_steps(pl, steps_of[x], new)
                    _mat_steps(pl, _steps_for(pl, y, x, ("s", x)), new)
                out.append(("diff", fn, est))
        # ratio relation: big = small * q
        lo, hi = (a, b) if a < b else (b, a)
        if hi % lo == 0 and hi // lo >= 2 and _cost(pool, hi // lo) <= 2:
            q = hi // lo
            est = price[lo] + _cost(pool, q) + 1

            def fn(pl, new, lo=lo, hi=hi, q=q):
                _mat_steps(pl, steps_of[lo], new)
                pl.mat(q, new)
                pl.add(hi, ("*", lo, q), new)
            out.append(("ratio_up", fn, est))
            est = price[hi] + _cost(pool, q) + 1

            def fn(pl, new, lo=lo, hi=hi, q=q):
                _mat_steps(pl, steps_of[hi], new)
                pl.mat(q, new)
                pl.add(lo, ("/", hi, q), new)
            out.append(("ratio_down", fn, est))
        # common factor: a = g*qa, b = g*qb
        g = math.gcd(a, b)
        if g > 1 and a != g and b != g and _cost(pool, g) <= 2:
            qa, qb = a // g, b // g
            est = _cost(pool, g) + sum(_cost(pool, q) + 1 for q in (qa, qb))
            if est <= MAX_W + 1:
                def fn(pl, new, g=g, qa=qa, qb=qb):
                    pl.mat(g, new)
                    for t, q in ((a, qa), (b, qb)):
                        pl.mat(q, new)
                        pl.add(t, ("*", g, q), new)
                out.append(("gcd", fn, est))
        return out

    def _extension(self, pool, prev_fn, c):
        """Extend an executor by target c = u +- r or u * q for a value u made by prev_fn (decided at run time)."""
        def fn(pl, new):
            prev_fn(pl, new)
            made = list(new)
            if not made:
                raise _Fail
            best = None
            for u in sorted(made, key=lambda v: abs(v - c))[:3]:
                r = abs(c - u)
                if r and pl.cost(r) <= 2:
                    k = (pl.cost(r), 0, u)
                    if best is None or k < best[0]:
                        best = (k, "add", u, r)
                if u > 1 and c % u == 0 and c // u >= 2 and pl.cost(c // u) <= 2:
                    k = (pl.cost(c // u), 0, u)
                    if best is None or k < best[0]:
                        best = (k, "mul", u, c // u)
            if best is None:
                raise _Fail
            _, kind, u, r = best
            if kind == "add":
                _mat_steps(pl, _steps_for(pl, c, u, ("s", u)), new)
            else:
                pl.mat(r, new)
                pl.add(c, ("*", u, r), new)
        return fn, "ext"

    # ------------------------------------------------------------------------------------------ features

FEATS: dict = {}


def _unstr(x):
    if isinstance(x, dict):
        return {k: _unstr(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_unstr(v) for v in x]
    if isinstance(x, str) and x.lstrip("-").isdigit():
        return int(x)
    return x


def meta_of(p: W.Plan) -> dict:
    """Plan meta with the contract's canonical-JSON decimal strings turned back into ints."""
    return _unstr(json.loads(p.meta))


def plan_features(state: W.State, plan: W.Plan, pool=None, rem=None, price=None) -> dict:
    """covered targets, intra-plan reuse, shared intermediates and, with a pool and the builder's current
    per-target prices, the estimated cost of the rest: sum over uncovered targets of
    min(price, 1 + cost(|t - v|)) over the plan's new values v (and 1 + cost(t / v) when v divides t)."""
    rem = list(state.remaining) if rem is None else rem
    produced = [w[3] for w in plan.writes]
    rs = set(rem)
    covered = [v for v in produced if v in rs]
    use: dict = {}
    for op, a, b, v in plan.writes:
        for x in (a, b):
            use[x] = use.get(x, 0) + 1
    new_vals = set(produced)
    shared = sorted(v for v in new_vals if v not in rs and use.get(v, 0) >= 2)
    chain = sorted(v for v in covered if use.get(v, 0) >= 1)       # a covered target reused as an operand
    f = {"covered": len(covered), "targets": covered, "shared": shared, "chain": chain,
         "reuse": len(shared) + len(chain), "future_hits": 0, "est_rest": None}
    if pool is not None and price is not None:
        fallback = max(price.values(), default=8) + 2
        hits, est = 0, 0
        for t in rem:
            if t in new_vals:
                continue
            p0 = price.get(t, fallback)
            best = p0
            for v in produced:
                r = abs(t - v)
                c = pool.cost(r)
                if c < 99 and 1 + c < best:
                    best = 1 + c
                if v > 1 and t % v == 0:
                    c = pool.cost(t // v)
                    if c < 99 and 1 + c < best:
                        best = 1 + c
            hits += best < p0
            est += best
        f["future_hits"], f["est_rest"] = hits, est
    try:
        m = meta_of(plan)
    except Exception:
        m = {}
    return {**m, **f}


def dataclass_with_meta(p: W.Plan, meta: dict) -> W.Plan:
    return W.make_plan(p.writes, p.kind, p.source, p.covers, meta)


def _feat(state, p):
    f = FEATS.get((state.state_key, p.plan_id))
    if f is None:
        f = plan_features(state, p)
    return f


# --------------------------------------------------------------------------------------------- choosers
class UnchangedBuilder:
    name = "w5_unchanged_builder"

    def scores(self, state, plans):
        return [1.0 if p.kind == "baseline" else 0.0 for p in plans]


class IndependentChooser:
    """Cheapest writes per newly covered target; shared intermediates and future reuse are ignored."""
    name = "w5_independent_chooser"

    def scores(self, state, plans):
        out = []
        for p in plans:
            f = _feat(state, p)
            cov = f["covered"]
            out.append((-len(p.writes) / cov if cov else -1e9) + (1e-6 if p.kind == "baseline" else 0.0))
        return out


_PRICE: dict = {}


def _top_targets(state: W.State, n: int):
    """The n cheapest outstanding targets by the builder's own price at ``state`` (the common yardstick)."""
    if state.state_key not in _PRICE:
        _, prices = W.builder_options(state)
        if len(_PRICE) > 20000:
            _PRICE.clear()
        _PRICE[state.state_key] = [t for c, t, st in prices if st is not None]
    return _PRICE[state.state_key][:n]


_LOOK: dict = {}


def lookahead_cost(state: W.State, plan: W.Plan, yard, K: int = W.BUILDER_K) -> int:
    """len(plan) + sum of the builder's prices (narrow beam) of the yardstick targets that are still
    outstanding after the plan is applied. A one-step joint estimate: it sees every intermediate the plan makes
    available to the other targets, not just the targets it covers. No teacher, no rollout."""
    key = (state.state_key, plan.plan_id, tuple(yard))
    if key in _LOOK:
        return _LOOK[key]
    succ = W.apply(state, plan)
    pool = W.builder_pool(succ, K)
    total = len(plan.writes)
    if not succ.done:
        if pool.dirty:
            pool.build()
        for t in yard:
            if t in succ.values:
                continue
            c, steps = plan_target(pool, t, width=2, depth=10, nprod=3)
            total += c if steps is not None else 30
    if len(_LOOK) > 50000:
        _LOOK.clear()
    _LOOK[key] = total
    return total


class JointChooser:
    """Joint selection over the same pool: minimise the plan's writes plus the re-priced cost of the other
    near-term targets given everything the plan leaves available (shared intermediates and future reuse)."""
    name = "w5_joint_chooser"

    def __init__(self, n_yard: int = 8):
        self.n_yard = n_yard

    def scores(self, state, plans):
        yard = _top_targets(state, self.n_yard)
        return [-float(lookahead_cost(state, p, yard)) + (1e-6 if p.kind == "baseline" else 0.0) for p in plans]
