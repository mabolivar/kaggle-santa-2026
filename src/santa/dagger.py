"""DAgger / AggreVaTe-style retraining of learned_v2's candidate ranker (report/dagger.md).

Learner pi: the Planner's first-step candidate ranking at a search node n under register set S.
  score(cand) = base(cand) + alpha * w . phi(cand)
  base  = learned_v2's score (c0 + sum of h-hat of the residual children; pair_oracle.DEFAULT_W)
  phi   = 19 scale-free candidate features (the DARP feature set, report/darp_imitation.md, minus the
          node constants that cancel inside one node) plus two sharing features:
            share = sum over new children c of log2(1 + #(remaining target t != n, s in S) with
                    t one step from c: t = c + s, c - s, s - c, c * s)
            nT    = number of children that are themselves remaining targets
  Only the top M candidates by base score are re-ranked (the rest keep base order), and only at
  nodes whose best base score is >= gate. w = 0 reproduces learned_v2 exactly.
  mu > 0 additionally adds mu * w . phi to the realised cost when choosing among explored
  candidates (otherwise the ranker acts only through beam membership and tie-breaks).

The labelling (hindsight from value_lns, look-ahead rollouts) and training live here too; the
scripts that run the DAgger loop are in the scratchpad (see report/dagger.md).
"""
from __future__ import annotations

import bisect
import json
import math
import os
from dataclasses import replace

import numpy as np

from .cheapest_next import tree_cost
from .io import Program, Puzzle
from .pair_oracle import DEFAULT_W, CostModel, FastPlanner, IncrementalP, features
from .solver import Machine

KINDS = ("add", "sub", "mul0", "mulr", "mulsub", "dbl", "inc")
FEAT = ("k_add", "k_sub", "k_mul0", "k_mulr", "k_mulsub", "k_dbl", "k_inc", "rad", "rad_reln",
        "nS", "nP", "nO", "nO_reln", "srel", "snear", "sdiv", "mrel", "share", "nT")
NF = len(FEAT)
_MODEL = CostModel(DEFAULT_W)
WEIGHTS_PATH = os.path.join(os.path.dirname(__file__), "dagger_weights.json")


# --------------------------------------------------------------------------- #
# Round context: remaining targets + one-step "sharing" index
# --------------------------------------------------------------------------- #
class Ctx:
    """Per-round context. share(c, n) = #(t, s, op) with t in rem \\ {n}, s in S and t one step
    from c (keys t - s, s - t, t + s <= limit, t / s), built lazily with numpy."""

    def __init__(self, S, rem, limit):
        self.S, self.rem, self.limit = S, set(rem), limit
        self._keys = None

    def _build(self):
        Sl = np.array(sorted(s for s in self.S if s < (1 << 62)), dtype=np.int64)
        T = np.array(sorted(self.rem), dtype=np.int64)
        if len(T) == 0 or len(Sl) == 0:
            self._keys, self._cnt = [], []
            return
        A = T[:, None] - Sl[None, :]
        parts = [A[A > 0], -A[A < 0]]
        B = T[:, None] + Sl[None, :]
        parts.append(B[(B <= self.limit) & (B > 0)])
        S2 = Sl[Sl >= 2]
        if len(S2):
            Q, R = np.divmod(T[:, None], S2[None, :])
            parts.append(Q[(R == 0) & (Q >= 1)])
        allv = np.concatenate(parts)
        k, c = np.unique(allv, return_counts=True)
        self._keys, self._cnt = k.tolist(), c.tolist()

    def share(self, c: int, n: int) -> int:
        if self._keys is None:
            self._build()
        k = bisect.bisect_left(self._keys, c)
        cnt = self._cnt[k] if k < len(self._keys) and self._keys[k] == c else 0
        if cnt and n in self.rem:                       # remove the trivial hits on the node itself
            S = self.S
            cnt -= (n > c and (n - c) in S) + ((c + n) in S) + (c > n and (c - n) in S) \
                + (n % c == 0 and n // c >= 2 and (n // c) in S)
        return max(0, cnt)


# --------------------------------------------------------------------------- #
# Policy planner
# --------------------------------------------------------------------------- #
class PolicyPlanner(FastPlanner):
    def __init__(self, S, limit, budget=3000, beam=3, P=None, pol=None, ctx=None, record=False):
        super().__init__(S, limit, budget=budget, beam=beam, P=P, model=_MODEL)
        pol = pol or {}
        w = pol.get("w")
        self.w = None if w is None or not any(w) else list(w)
        self.alpha = pol.get("alpha", 1.0)
        self.M = pol.get("M", 10)
        self.gate = pol.get("gate", 0.0)
        self.mu = pol.get("mu", 0.0)
        self.ctx = ctx
        self.choice = {} if record else None
        self._vt: dict = {}

    # ---- candidates (identical generation order / scores to Planner._search) ----
    def gen(self, n):
        cands = []
        h, limit, S, P = self.h, self.limit, self.S, self.P
        for a in self.Sl:
            if a < n:
                d = n - a
                if d <= n // 2 or d in S or d in P:
                    cands.append((1 + h(d), "add", a, d))
                if a >= 2:
                    q, r = divmod(n, a)
                    if q >= 2:
                        cands.append((h(q) + 1 + (0 if r == 0 else 1 + h(r)), "mul", a, (q, r)))
                        if r and a * (q + 1) <= limit:
                            s = a - r
                            cands.append((h(q + 1) + 2 + h(s), "mulsub", a, (q + 1, s)))
            elif a > n:
                d = a - n
                if d <= n // 2 or d in S or d in P:
                    cands.append((1 + h(d), "sub", a, d))
        if n % 2 == 0:
            cands.append((h(n // 2) + 1, "dbl", None, n // 2))
        elif n > 1:
            one = 0 if 1 in S else 1
            cands.append((h(n - 1) + 1 + one, "inc", None, n - 1))
        cands.sort(key=lambda c: c[0])
        return cands

    def _vtup(self, m, n):
        """(isS, isP, rel, near, div, share, isT) of value m as a child of node n."""
        key = (m, n) if self.ctx is not None else m
        v = self._vt.get(key)
        if v is None:
            if m in self.S:
                v = (1, 0, 0.0, 0.0, 0.0, 0, 0)
            else:
                isP = 1 if m in self.P else 0
                if isP:
                    rel = near = div = 0.0
                else:
                    f = features(m, self.Sl, self.logbase)
                    rel, near, div = f[1], f[3], f[4]
                sh = isT = 0
                if self.ctx is not None:
                    sh = math.log2(1 + self.ctx.share(m, n))
                    isT = 1 if (m != n and m in self.ctx.rem) else 0
                v = (0, isP, rel, near, div, sh, isT)
            self._vt[key] = v
        return v

    def phi(self, n, cand):
        _, kind, a, arg = cand
        if kind == "mul":
            q, r = arg
            kind, ch = ("mulr", [q, r]) if r else ("mul0", [q])
        elif kind == "mulsub":
            ch = list(arg)
        elif kind == "inc":
            ch = [arg, 1]
        else:
            ch = [arg]
        ln = math.log2(n + 1)
        reln = ln / self.logbase
        x = [0.0] * NF
        x[KINDS.index(kind)] = 1.0
        rad = math.log2(a) / ln if a else 0.0
        x[7], x[8] = rad, rad * reln
        mrel = 0.0
        for c in ch:
            isS, isP, rel, near, div, sh, isT = self._vtup(c, n)
            if isS:
                x[9] += 1
                continue
            if isP:
                x[10] += 1
            else:
                x[11] += 1
                x[13] += rel
                x[14] += near
                x[15] += div
                mrel = max(mrel, rel)
            x[17] += sh
            x[18] += isT
        x[12] = x[11] * reln
        x[16] = mrel
        return x

    def order(self, n, cands):
        """Candidates in policy order, and the residual term per position (for mu)."""
        w = self.w
        if w is None or len(cands) < 2 or cands[0][0] < self.gate:
            return cands, None
        top = cands[:self.M]
        al = self.alpha
        sc = []
        for i, c in enumerate(top):
            x = self.phi(n, c)
            r = al * sum(wi * xi for wi, xi in zip(w, x))
            sc.append((c[0] + r, i, r))
        sc.sort()
        return [top[i] for _, i, _ in sc] + cands[self.M:], [r for _, _, r in sc] + [0.0] * (len(cands) - len(top))

    def expand(self, n, cand, depth=0):
        _, kind, a, arg = cand
        if kind == "dbl":
            c, sub = self._search(arg, depth + 1)
            return c + 1, ("+", sub, sub, n)
        if kind == "inc":
            c, sub = self._search(arg, depth + 1)
            c1, n1 = self._search(1, depth + 1)
            return c + c1 + 1, ("+", sub, n1, n)
        if kind == "add":
            c, sub = self._search(arg, depth + 1)
            return c + 1, ("+", a, sub, n)
        if kind == "sub":
            c, sub = self._search(arg, depth + 1)
            return c + 1, ("-", a, sub, n)
        if kind == "mul":
            q, r = arg
            cq, nq = self._search(q, depth + 1)
            prod = ("*", nq, a, a * q) if r else ("*", nq, a, n)
            if r:
                cr, nr = self._search(r, depth + 1)
                return cq + cr + 2, ("+", prod, nr, n)
            return cq + 1, prod
        q, s = arg
        cq, nq = self._search(q, depth + 1)
        cs, ns = self._search(s, depth + 1)
        return cq + cs + 2, ("-", ("*", nq, a, a * q), ns, n)

    def _search(self, n, depth=0):
        if n in self.S:
            return 0, n
        if n in self.P:
            return 1, self.P[n]
        if n in self.memo:
            return self.memo[n]
        if depth > 200:
            raise RecursionError("search depth cap")
        self.budget -= 1
        cands, res = self.order(n, self.gen(n))
        k = self.beam if self.budget > 0 else 1
        best, bi, bkey = None, -1, None
        for i, cand in enumerate(cands[:k]):
            cost, node = self.expand(n, cand, depth)
            key = cost + (self.mu * res[i] if (self.mu and res is not None) else 0.0)
            if best is None or key < bkey:
                best, bi, bkey = (cost, node), i, key
        self.memo[n] = best
        if self.choice is not None:
            self.choice[n] = (cands[bi][1], cands[bi][2], cands[bi][3], bi)
        return best


# --------------------------------------------------------------------------- #
# Driver (learned_v2 loop: IncrementalP, full pricing, full-budget replan of the pick)
# --------------------------------------------------------------------------- #
def _snap(m: Machine):
    return (list(m.regs), dict(m.where), list(m.last_use), len(m.program), set(m.remaining), m.clock)


def restore(puzzle: Puzzle, snap, program) -> Machine:
    m = Machine(puzzle)
    regs, where, lu, k, rem, clock = snap
    m.regs, m.where, m.last_use = list(regs), dict(where), list(lu)
    m.program, m.remaining, m.clock = list(program[:k]), set(rem), clock
    return m


def tree_values(node, out=None):
    """Inner node values of a plan tree (post-order, distinct)."""
    if out is None:
        out = []
    if isinstance(node, int) or node[3] in out:
        return out
    tree_values(node[1], out)
    tree_values(node[2], out)
    if node[3] not in out:
        out.append(node[3])
    return out


def canon(node, built=None):
    """Make every value occur with one subtree, in emission (left-first DFS) order. A node whose
    value is already produced inside its own subtree (V = (V - 1) + 1 chains) is replaced by that
    inner production. Machine.emit_tree fails on such self-nested trees (KeyError in _emit)."""
    if built is None:
        built = {}
    if isinstance(node, int):
        return node
    v = node[3]
    if v in built:
        return built[v]
    l2 = canon(node[1], built)
    r2 = canon(node[2], built)
    if v in built:
        return built[v]
    out = node if (l2 is node[1] and r2 is node[2]) else (node[0], l2, r2, v)
    built[v] = out
    return out


def step(m: Machine, pol, inc: IncrementalP, budget=1000, score_budget=300, beam=3, rec=None,
         record=False):
    """One cheapest-next round with policy pol. Returns the emitted tree's cost."""
    limit = m.puzzle.value_limit
    S = m.values
    P = inc.update(S)
    ctx = Ctx(S, m.remaining, limit) if (record or (pol and pol.get("w") is not None)) else None
    pricer = PolicyPlanner(S, limit, budget=score_budget, beam=beam, P=P, pol=pol, ctx=ctx, record=record)
    best_t = best_node = best_c = None
    for t in sorted(m.remaining):
        node = pricer.plan(t)
        c = tree_cost(node)
        if best_c is None or c < best_c:
            best_t, best_node, best_c = t, node, c
            if c <= 1:
                break
    src = pricer
    if best_c > 2:
        full = PolicyPlanner(S, limit, budget=budget, beam=beam, P=P, pol=pol, ctx=ctx, record=record)
        node = full.plan(best_t)
        if tree_cost(node) < best_c:
            best_node, best_c, src = node, tree_cost(node), full
    if rec is not None:
        decs = []
        if record:
            for v in tree_values(best_node):
                if v not in S and v in src.choice:
                    decs.append((v, src.choice[v]))
        rec.append(dict(snap=_snap(m), t=best_t, tree=best_node, cost=best_c, decs=decs))
    m.emit_tree(canon(best_node))
    return best_c


def solve(puzzle: Puzzle, pol=None, rec=None, **kw) -> Program:
    m = Machine(puzzle)
    if max(puzzle.starting_values) < 2 and puzzle.value_limit >= 2:
        one = puzzle.starting_values[0]
        m.emit("+", one, one, set())
    inc = IncrementalP(puzzle.value_limit)
    while m.remaining:
        step(m, pol, inc, rec=rec, record=rec is not None, **kw)
    return m.program


def solve_vr(puzzle: Puzzle, pol=None, widths=(128, 96), trace=None) -> Program:
    """virtual_registers.solve_virtual with a recorded trace of the run whose program is returned.
    trace (dict) gets: R, vp, rec, vprog, exact."""
    from .path_relinking import lift
    from .verify import check_program
    from .virtual_registers import squeeze
    cands = []
    for R in widths:
        vp = replace(puzzle, registers=R)
        rec = [] if trace is not None else None
        info: dict = {}
        try:
            vprog = solve(vp, pol, rec)
            defs, pos = lift(vp, vprog)
            prog = squeeze(puzzle, defs, pos, info)
            if prog is None:
                continue
            check_program(puzzle, prog)
        except (Exception, RecursionError):   # noqa: BLE001
            continue
        if info.get("exact_fit"):
            if trace is not None:
                trace.update(R=R, vp=vp, rec=rec, vprog=vprog, exact=True)
            return prog
        cands.append((prog, R, vp, rec, vprog))
    rec = [] if trace is not None else None
    try:
        own = solve(puzzle, pol, rec)
    except (Exception, RecursionError):   # noqa: BLE001  never fail: fall back to learned_v2
        from .pair_oracle import learned_v2
        own, rec = learned_v2(puzzle), []
    best = min(cands, key=lambda c: len(c[0]), default=None)
    if best is not None and len(best[0]) < len(own):
        if trace is not None:
            trace.update(R=best[1], vp=best[2], rec=best[3], vprog=best[4], exact=False)
        return best[0]
    if trace is not None:
        trace.update(R=puzzle.registers, vp=puzzle, rec=rec, vprog=own, exact=False)
    return own


# --------------------------------------------------------------------------- #
# Offline features for a recorded decision
# --------------------------------------------------------------------------- #
def decision_planner(Sl, rem, limit, P=None):
    S = set(Sl)
    if P is None:
        P = IncrementalP(limit).update(S)
    return PolicyPlanner(S, limit, budget=1, P=P, ctx=Ctx(S, rem, limit))


def cand_key(c):
    return (c[1], c[2], c[3])


# --------------------------------------------------------------------------- #
# Policies (registered in policies.py)
# --------------------------------------------------------------------------- #
def load_pol(path: str = WEIGHTS_PATH, name: str | None = None) -> dict:
    with open(path) as fh:
        d = json.load(fh)
    d = d[name or d["selected"]]
    return dict(w=d["w"], alpha=d.get("alpha", 1.0), M=d.get("M", 10), gate=d.get("gate", 0.0),
                mu=d.get("mu", 0.0))


def learned_dagger(puzzle: Puzzle) -> Program:
    return solve(puzzle, load_pol())


def learned_dagger_vr128(puzzle: Puzzle, name: str | None = None) -> Program:
    """name: entry in dagger_weights.json (None = "selected", i.e. pi4)."""
    return solve_vr(puzzle, load_pol(name=name), (128, 96))


# --------------------------------------------------------------------------- #
# Labels (A): hindsight from value-set LNS
# --------------------------------------------------------------------------- #
def cand_parts(n, cand):
    """(top op as (op, x, y), children, intermediate values) of a candidate."""
    _, kind, a, arg = cand
    if kind == "add":
        return ("+", a, arg), [arg], []
    if kind == "sub":
        return ("-", a, arg), [arg], []
    if kind == "dbl":
        return ("+", arg, arg), [arg], []
    if kind == "inc":
        return ("+", arg, 1), [arg, 1], []
    if kind == "mul":
        q, r = arg
        if r:
            return ("+", a * q, r), [q, r], [a * q]
        return ("*", q, a), [q], []
    q, s = arg
    return ("-", a * q, s), [q, s], [a * q]


def _same_op(o1, o2):
    if o1[0] != o2[0]:
        return False
    if o1[0] in "+*":
        return {o1[1], o1[2]} == {o2[1], o2[2]} and sorted(o1[1:]) == sorted(o2[1:])
    return o1[1] == o2[1] and o1[2] == o2[2]


def value_set(puzzle, prog):
    from .path_relinking import closure, lift
    starts = set(puzzle.starting_values)
    defs, pos = lift(puzzle, prog)
    roots = [t for t in puzzle.targets if t not in starts]
    return defs, set(closure(defs, roots, starts) or [])


def hindsight(puzzle: Puzzle, trace: dict, prog: Program, improved: Program, Mfilter: int = 12):
    """Correction pairs from an LNS-improved program. Returns (labels, stats)."""
    _, V0 = value_set(puzzle, prog)
    defs1, V1 = value_set(puzzle, improved)
    removed = V0 - V1
    st = dict(decisions=0, n_kept=0, recipe_changed=0, removed_child=0, exact_match=0, labelled=0,
              out_of_M=0)
    out = []
    limit = trace["vp"].value_limit
    for r, R in enumerate(trace["rec"]):
        if not R["decs"]:
            continue
        S = set(R["snap"][1])
        rem = R["snap"][4]
        pl = None
        for n, (kind, a, arg, bi) in R["decs"]:
            st["decisions"] += 1
            if n not in V1:
                continue
            st["n_kept"] += 1
            if pl is None:
                pl = decision_planner(sorted(S), rem, limit)
            cands = pl.gen(n)
            keys = [cand_key(c) for c in cands]
            try:
                ci = keys.index((kind, a, arg))
            except ValueError:
                continue
            star = defs1.get(n)
            cons = []
            exact = []
            for c in cands:
                top, ch, mid = cand_parts(n, c)
                ex = star is not None and _same_op(top, star)
                new = [u for u in ch + mid if u not in S]
                cons.append(2 * ex + sum(1 if u in V1 else (-1 if u in removed else 0) for u in new))
                exact.append(ex)
            _, ch, mid = cand_parts(n, cands[ci])
            rem_child = any(u in removed for u in ch + mid if u not in S)
            changed = not exact[ci]
            st["recipe_changed"] += changed
            st["removed_child"] += rem_child
            if changed and any(exact):
                st["exact_match"] += 1
            if not (changed or rem_child):
                continue
            best = max(cons)
            if best <= cons[ci]:
                continue
            better = [i for i, c in enumerate(cons) if c == best]
            if max(better) >= Mfilter and min(better) >= Mfilter:
                st["out_of_M"] += 1
                continue
            better = [i for i in better if i < Mfilter]
            st["labelled"] += 1
            out.append(dict(r=r, n=n, chosen=ci, better=better, w=(1.0 if rem_child else 0.5) / len(better),
                            exact=any(exact[i] for i in better), gap=best - cons[ci]))
    return out, st


# --------------------------------------------------------------------------- #
# Labels (B): look-ahead rollouts
# --------------------------------------------------------------------------- #
def subst(node, n, sub):
    if isinstance(node, int):
        return node
    if node[3] == n:
        return sub
    l2, r2 = subst(node[1], n, sub), subst(node[2], n, sub)
    if l2 is node[1] and r2 is node[2]:
        return node
    return (node[0], l2, r2, node[3])


def bits_res(t, Sl):
    k = bisect.bisect_left(Sl, t)
    d = t
    if k < len(Sl):
        d = min(d, Sl[k] - t)
    if k:
        d = min(d, t - Sl[k - 1])
    return math.log2(1 + d)


def fit_ctg(trace):
    xs, ys = [], []
    for R in trace["rec"]:
        Sl = sorted(R["snap"][1])
        xs.append(bits_res(R["t"], Sl))
        ys.append(R["cost"])
    x, y = np.array(xs), np.array(ys, float)
    if len(x) >= 3 and x.std() > 0:
        k, c0 = np.polyfit(x, y, 1)
        if k > 0:
            return float(k), float(c0)
    return float(y.sum() / max(1e-9, x.sum())), 0.0


def ctg(m: Machine, kappa, c0):
    Sl = sorted(m.where)
    return sum(c0 + kappa * bits_res(t, Sl) for t in m.remaining)


def lookahead(trace: dict, r: int, n: int, pol, idx=None, kmax=8, H=4, kc=None):
    """Q-labels for the candidates at decision (round r, node n): forced first step at n inside
    the round's tree, emit, roll out H rounds with pol, + bit-count cost-to-go.
    Returns (cands in base order, {base index: L}, {base index: pol rank})."""
    vp, R = trace["vp"], trace["rec"][r]
    prog = trace["vprog"]
    kappa, c0 = kc if kc is not None else fit_ctg(trace)
    m0 = restore(vp, R["snap"], prog)
    S, limit = m0.values, vp.value_limit
    inc0 = IncrementalP(limit)
    P = inc0.update(S)
    ctx = Ctx(S, m0.remaining, limit)
    pl = PolicyPlanner(S, limit, budget=1, P=P, pol=pol, ctx=ctx)
    base = pl.gen(n)
    ordered, _ = pl.order(n, base)
    pos = {cand_key(c): i for i, c in enumerate(base)}
    rank = {pos[cand_key(c)]: j for j, c in enumerate(ordered)}
    sel = [pos[cand_key(c)] for c in ordered[:kmax]]
    for i in (idx or []):
        if i not in sel:
            sel.append(i)
    k0 = len(m0.program)
    L = {}
    for i in sel:
        fp = PolicyPlanner(S, limit, budget=1000, beam=3, P=P, pol=pol, ctx=ctx)
        try:
            _, sub = fp.expand(n, base[i])
            tree = subst(R["tree"], n, sub)
            m = restore(vp, R["snap"], prog)
            m.emit_tree(canon(tree))
            inc = IncrementalP(limit)
            inc.S, inc.P = set(inc0.S), dict(inc0.P)
            for _ in range(H):
                if not m.remaining:
                    break
                step(m, pol, inc)
            L[i] = len(m.program) - k0 + ctg(m, kappa, c0)
        except (AssertionError, RecursionError, RuntimeError):
            continue
    return base, L, rank


# --------------------------------------------------------------------------- #
# Training: pairwise logistic ranking loss on phi differences, base score as offset
# --------------------------------------------------------------------------- #
def fit(pairs_X, pairs_b, pairs_w, lam=1.0, T=1.0):
    """pairs: want score(i) < score(j); X = phi_j - phi_i, b = base_j - base_i.
    minimise sum w * log(1 + exp(-(b + X.w)/T)) + lam * |w|^2."""
    from scipy.optimize import minimize
    X, b, wt = np.asarray(pairs_X, float), np.asarray(pairs_b, float), np.asarray(pairs_w, float)
    wt = wt / wt.sum() * len(wt)

    def f(w):
        m = (b + X @ w) / T
        l = np.logaddexp(0, -m)
        s = -1.0 / (1.0 + np.exp(m))            # d l / d m
        g = X.T @ (wt * s) / T
        return (wt * l).sum() + lam * w @ w, g + 2 * lam * w

    r = minimize(f, np.zeros(X.shape[1]), jac=True, method="L-BFGS-B")
    return r.x.tolist()


def detlns_dagger_vr128(puzzle: Puzzle, time_limit: float = 30.0, seed: int = 0,
                        name: str | None = None) -> Program:
    """learned_dagger_vr128 construction + value-set LNS for the rest of time_limit (as grasp.det_lns)."""
    import time
    from .value_lns import improve
    from .verify import check_program
    t0 = time.time()
    prog = learned_dagger_vr128(puzzle, name)
    left = time_limit - (time.time() - t0)
    if left > 0.2:
        prog = improve(puzzle, prog, time_limit=left, seed=seed)
    check_program(puzzle, prog)
    return prog
