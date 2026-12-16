"""Column generation (Dantzig-Wolfe by target) over derivation trees. Prototype.

Design and results: report/column_generation.md.

Model
-----
S = starts, T = targets not in S, V = candidate values. A column (t, k) is a derivation tree
of target t grounded in S; U_k = its non-start values. Restricted master:

    min  sum_v z_v
    s.t. sum_k lam_tk = 1                    for t          (mu_t)
         sum_k a_vk lam_tk <= z_v            for t, v       (pi_tv >= 0)
         lam >= 0, 0 <= z <= 1

Rows (t, v) exist only for values used by a column of t (a missing row has dual 0). Values
with identical column incidence are aggregated into one weighted z (equivalent LP).

Pricing for t = cheapest derivation of t in the recipe hypergraph H (every recipe of every
pool program, every one-operation relation among the active values, and "1-new-value"
recipes v = a o w, w = b o c found by hash inversion against the pair table), with node cost
c_tv = pi_tv (row exists), 0 (v has a z column but no row for t), 1 (v not used by any column).
The label recursion label(v) = c_v + label(a) + label(b) (Knuth / Bellman on the hypergraph)
is a heuristic: it upper-bounds the set cost; the true reduced cost is computed on the
de-duplicated tree.

Integer master: CP-SAT (1 worker) over the generated columns, hinted with the incumbent.
Decoding merges the chosen trees one after the other, each in its own topological order,
first definition wins (acyclic by construction), then `path_relinking.realise` schedules the
closure into 48 registers and `check_program` verifies it.

`improve(puzzle, programs, time_limit)` never returns a program longer than the best valid
input and the result always passes `check_program`.
"""
from __future__ import annotations

import os
import time

import numpy as np

os.environ.setdefault("NUMBA_CACHE_DIR", os.path.join(os.path.expanduser("~"), ".cache", "santa_numba"))
import numba as nb  # noqa: E402

from .io import Program, Puzzle  # noqa: E402
from .path_relinking import closure, lift, realise  # noqa: E402
from .verify import check_program  # noqa: E402

_OPC = "+-*/"
_INF = 1e18


# --------------------------------------------------------------------------- #
# numba kernels
# --------------------------------------------------------------------------- #
@nb.njit(cache=True)
def _labels(ns, rv, ra, rb, c, D, best, use_max):
    """Bellman fixpoint of label(v) = c[v] + label(a) (+|max) label(b) over recipes.

    D must be initialised to 0 for the ns starts and _INF elsewhere. Strict improvement only,
    so the `best` pointers are acyclic."""
    nr = rv.shape[0]
    for _ in range(2000):
        changed = False
        for r in range(nr):
            a = ra[r]
            b = rb[r]
            da = D[a]
            db = D[b]
            if da >= 1e17 or db >= 1e17:
                continue
            v = rv[r]
            if use_max:
                nd = c[v] + (da if da > db else db)
            else:
                nd = c[v] + da + (db if a != b else 0.0)
            if nd < D[v] - 1e-9:
                D[v] = nd
                best[v] = r
                changed = True
        if not changed:
            break


def _pairs(A, L):
    """All one-operation results of sorted distinct values A: (val, op, ia, ib), ia >= ib."""
    n = len(A)
    i, j = np.triu_indices(n)
    x, y = A[j], A[i]
    vs, os_, as_, bs = [], [], [], []
    s = x + y
    m = s <= L
    vs.append(s[m]); os_.append(np.zeros(m.sum(), np.int8)); as_.append(j[m]); bs.append(i[m])
    d = x - y
    m = d > 0
    vs.append(d[m]); os_.append(np.ones(m.sum(), np.int8)); as_.append(j[m]); bs.append(i[m])
    m = y <= L // x
    vs.append(x[m] * y[m]); os_.append(np.full(m.sum(), 2, np.int8)); as_.append(j[m]); bs.append(i[m])
    m = (x % y) == 0
    vs.append(x[m] // y[m]); os_.append(np.full(m.sum(), 3, np.int8)); as_.append(j[m]); bs.append(i[m])
    return (np.concatenate(vs), np.concatenate(os_),
            np.concatenate(as_).astype(np.int32), np.concatenate(bs).astype(np.int32))


def _top_k(group, score, k):
    """Indices of the k lowest-score entries of each group."""
    o = np.lexsort((score, group))
    g = group[o]
    first = np.r_[True, g[1:] != g[:-1]]
    start = np.maximum.accumulate(np.where(first, np.arange(len(g)), 0))
    return o[(np.arange(len(g)) - start) < k]


# --------------------------------------------------------------------------- #
class _CG:
    def __init__(self, puzzle: Puzzle, programs, stats):
        self.p = puzzle
        self.L = puzzle.value_limit
        self.st = stats
        self.starts = set(puzzle.starting_values)
        self.roots = [t for t in puzzle.targets if t not in self.starts]
        self.vals: list[int] = []
        self.idx: dict[int, int] = {}
        for s in sorted(self.starts):
            self._vid(s)
        self.ns = len(self.vals)
        self.rec: list[tuple[int, int, int, int]] = []      # (v, op, a, b) as value ids
        self.recset: set[tuple[int, int, int, int]] = set()
        self._arr = None
        self.cols: list[list[tuple[frozenset, tuple]]] = [[] for _ in self.roots]
        self.colset: list[set] = [set() for _ in self.roots]
        self.pos_list = []
        self.prog_vals = []
        self.lifted = []
        # pool
        for prog in programs:
            defs, pos = lift(puzzle, prog)
            order = closure(defs, self.roots, self.starts, pos)
            if order is None:
                continue
            self.pos_list.append(pos)
            for v in order:
                op, a, b = defs[v]
                self._add_rec(v, _OPC.index(op), a, b)
            self.prog_vals.append(order)
            self._add_cones({v: defs[v] for v in order}, order)
            self.lifted.append(({v: defs[v] for v in order}, order, pos))
        self.n_seed_vals = len(self.vals)
        self.best_prog = list(programs[0])
        defs, pos = lift(puzzle, self.best_prog)
        order = closure(defs, self.roots, self.starts, pos)
        self.inc = {v: defs[v] for v in order}
        self.inc_order = order
        # (a') re-emit every lifted program: lifting drops dead code and duplicate values
        for d, o, ps in sorted(self.lifted, key=lambda x: len(x[1])):
            if len(o) >= len(self.best_prog):
                break
            prog = realise(puzzle, d, [ps])
            if prog is not None:
                self.best_prog, self.inc, self.inc_order = prog, d, o
                break
        stats["reemit"] = len(self.best_prog)
        self.PI = None
        self.mu = None
        self.z_rmp = None
        self.F: set[int] = set()                 # dive: value ids already paid
        self.fixT: dict[int, int] = {}           # dive: target index -> fixed column

    # ---- value / recipe registry ---------------------------------------- #
    def _vid(self, v):
        i = self.idx.get(v)
        if i is None:
            i = len(self.vals)
            self.idx[v] = i
            self.vals.append(v)
        return i

    def _add_rec(self, v, op, a, b):
        key = (self._vid(v), op, self._vid(a), self._vid(b))
        if key[0] < self.ns or key in self.recset:
            return False
        self.recset.add(key)
        self.rec.append(key)
        self._arr = None
        return True

    def _arrays(self):
        if self._arr is None:
            r = np.array(self.rec, dtype=np.int64).reshape(-1, 4)
            self._arr = (np.ascontiguousarray(r[:, 0]), np.ascontiguousarray(r[:, 2]),
                         np.ascontiguousarray(r[:, 3]))
        return self._arr

    # ---- columns ---------------------------------------------------------- #
    def _add_col(self, ti, order, defs):
        """order: topological list of values (tree of roots[ti]); defs: value -> (op, a, b)."""
        key = frozenset(self.idx[v] for v in order)
        if key in self.colset[ti]:
            return False
        self.colset[ti].add(key)
        self.cols[ti].append((key, tuple((v, defs[v]) for v in order)))
        return True

    def _add_cones(self, defs, order):
        """One column per target: its ancestor cone in a closed definition table."""
        n = 0
        for ti, t in enumerate(self.roots):
            need = set()
            stack = [t]
            while stack:
                x = stack.pop()
                if x in need or x in self.starts:
                    continue
                need.add(x)
                d = defs[x]
                stack.append(d[1])
                stack.append(d[2])
            n += self._add_col(ti, [v for v in order if v in need], defs)
        return n

    # ---- restricted master LP ------------------------------------------- #
    def _incidence(self, lp=False):
        cid = []                                   # global column id -> (ti, k)
        sig = {}
        F = self.F if lp else ()
        for ti, cl in enumerate(self.cols):
            if lp and ti in self.fixT:
                continue
            for k, (key, _) in enumerate(cl):
                j = len(cid)
                cid.append((ti, k))
                for v in key:
                    if v not in F:
                        sig.setdefault(v, []).append(j)
        groups = {}
        for v, s in sig.items():
            groups.setdefault(tuple(s), []).append(v)
        return cid, list(groups.items())

    def solve_lp(self):
        from scipy.optimize import linprog
        from scipy.sparse import coo_matrix
        cid, groups = self._incidence(lp=True)
        tmap = {}
        for ti, _ in cid:
            tmap.setdefault(ti, len(tmap))
        nc, ng, nt = len(cid), len(groups), len(tmap)
        rows, cols_, data = [], [], []
        rowinfo = []
        r = 0
        for g, (s, members) in enumerate(groups):
            by_t = {}
            for j in s:
                by_t.setdefault(cid[j][0], []).append(j)
            for ti, js in by_t.items():
                rows.extend([r] * (len(js) + 1))
                cols_.extend(js)
                cols_.append(nc + g)
                data.extend([1.0] * len(js))
                data.append(-1.0)
                rowinfo.append((ti, g))
                r += 1
        A_ub = coo_matrix((data, (rows, cols_)), shape=(r, nc + ng)).tocsr()
        A_eq = coo_matrix((np.ones(nc), ([tmap[c[0]] for c in cid], np.arange(nc))), shape=(nt, nc + ng)).tocsr()
        c = np.r_[np.zeros(nc), np.array([len(m) for _, m in groups], dtype=float)]
        res = linprog(c, A_ub=A_ub, b_ub=np.zeros(r), A_eq=A_eq, b_eq=np.ones(nt),
                      bounds=(0, 1), method="highs-ipm")
        if res.status != 0:
            raise RuntimeError(f"LP status {res.status}")
        nv = len(self.vals)
        PI = np.zeros((len(self.roots), nv))
        marg = -res.ineqlin.marginals
        for (ti, g), m in zip(rowinfo, marg):
            if m > 1e-12:
                mem = groups[g][1]
                PI[ti, mem] = m / len(mem)
        self.PI = PI
        self.mu = np.zeros(len(self.roots))
        for ti, r_ in tmap.items():
            self.mu[ti] = res.eqlin.marginals[r_]
        self.lam = {cid[j]: res.x[j] for j in range(nc) if res.x[j] > 1e-9}
        self.has_z = np.zeros(nv, dtype=bool)
        if self.F:
            self.has_z[list(self.F)] = True
        self.zl = np.zeros(nv)
        for g, (s, mem) in enumerate(groups):
            self.has_z[mem] = True
            self.zl[mem] = res.x[nc + g]
        if self.F:
            self.zl[list(self.F)] = 1.0
        self.z_rmp = float(res.fun) + len(self.F)
        self.st["lp_solves"] = self.st.get("lp_solves", 0) + 1
        return self.z_rmp

    # ---- pricing ---------------------------------------------------------- #
    def _tree(self, ti, c):
        """Cheapest derivation (tree-sum labels) of roots[ti] under node costs c.

        Returns (list of value ids in topological order, recipe id per value) or None."""
        rv, ra, rb = self._arrays()
        nv = len(self.vals)
        D = np.full(nv, _INF)
        D[:self.ns] = 0.0
        best = np.full(nv, -1, dtype=np.int64)
        _labels(self.ns, rv, ra, rb, c, D, best, False)
        t = self.idx[self.roots[ti]]
        if D[t] >= 1e17:
            return None
        out, seen = [], set()
        stack = [(t, 0)]
        while stack:
            v, ph = stack.pop()
            if ph:
                out.append(v)
                continue
            if v in seen or v < self.ns:
                continue
            seen.add(v)
            stack.append((v, 1))
            r = best[v]
            stack.append((ra[r], 0))
            stack.append((rb[r], 0))
        return out, best

    def _col_from_tree(self, ti, tree):
        out, best = tree
        defs = {}
        for v in out:
            _, op, a, b = self.rec[best[v]]
            defs[self.vals[v]] = (_OPC[op], self.vals[a], self.vals[b])
        return self._add_col(ti, [self.vals[v] for v in out], defs)

    def _cost_vec(self, ti):
        nv = len(self.vals)
        c = np.ones(nv)
        n0 = self.PI.shape[1]
        c[:n0] = np.where(self.has_z, self.PI[ti], 1.0)
        c[:self.ns] = 0.0
        return c

    def price(self, refine=True):
        """One pricing round over all targets. Returns number of columns added."""
        added = 0
        n0 = self.PI.shape[1]
        g = np.ones(len(self.vals))
        g[:n0] = 1.0 - self.zl
        for ti in range(len(self.roots)):
            if ti in self.fixT:
                continue
            c = self._cost_vec(ti)
            cp = c + 1e-4 * g + 1e-6
            tree = self._tree(ti, cp)
            if tree is None:
                continue
            rc = c[tree[0]].sum() - self.mu[ti]
            if rc < -1e-6:
                added += self._col_from_tree(ti, tree)
            if refine:                           # shared sub-trees are paid once: zero them, re-solve
                cp2 = cp.copy()
                cp2[tree[0]] *= 0.25
                tree2 = self._tree(ti, cp2)
                if tree2 is not None and c[tree2[0]].sum() - self.mu[ti] < -1e-6:
                    added += self._col_from_tree(ti, tree2)
        return added

    def price_primal(self):
        """Incumbent-guided columns: for target t, values the other targets need are free,
        everything else costs 1 (single-target regrow inside H; the master recombines them)."""
        added = 0
        nv = len(self.vals)
        for ti, t in enumerate(self.roots):
            keep = closure(self.inc, [r for r in self.roots if r != t], self.starts | {t})
            if keep is None:
                continue
            priv = len(self.inc) - len([v for v in keep if v != t])
            c = np.ones(nv)
            c[[self.idx[v] for v in keep if v != t]] = 1e-4
            c[:self.ns] = 0.0
            tree = self._tree(ti, c)
            if tree is not None and np.floor(c[tree[0]].sum() + 0.5) <= priv:
                added += self._col_from_tree(ti, tree)
        return added

    def cg(self, deadline, max_iter=40):
        z = self.solve_lp()
        it = 0
        while time.time() < deadline and it < max_iter:
            it += 1
            if not self.price():
                self.st["cg_converged"] = True
                break
            z = self.solve_lp()
        self.st["cg_iters"] = self.st.get("cg_iters", 0) + it
        return z

    def dive(self, deadline, rng=None, iters=2):
        """Diving with column generation: fix the column of largest lambda, mark its values
        paid (their rows vanish, so pricing sees them at cost 0), re-price, repeat."""
        self.F, self.fixT = set(), {}
        try:
            while len(self.fixT) < len(self.roots):
                if time.time() > deadline:
                    return None
                self.solve_lp()
                for _ in range(iters):
                    if not self.price(refine=False):
                        break
                    self.solve_lp()
                cand = []
                for (ti, k), x in self.lam.items():
                    extra = len(self.cols[ti][k][0] - self.F)
                    cand.append((-round(x, 6), extra, ti, k))
                cand.sort()
                # every column that became free is fixed at once
                free = [c for c in cand if c[1] == 0]
                if free:
                    for _, _, ti, k in free:
                        self.fixT.setdefault(ti, k)
                    continue
                pick = cand[0]
                if rng is not None and len(cand) > 1 and rng.random() < 0.5:
                    pick = cand[int(rng.integers(0, min(3, len(cand))))]
                _, _, ti, k = pick
                self.fixT[ti] = k
                self.F |= self.cols[ti][k][0]
            return list(self.fixT.items())
        finally:
            self.F, self.fixT = set(), {}

    # ---- bounds ----------------------------------------------------------- #
    def bounds(self):
        """(L_H, L_glob). L_H = sum_t max-recursion label of t under pi: a valid lower bound on
        the master LP over *all* trees of the current recipe graph H (not on the puzzle).
        L_glob = sum_t pi_tt: valid for the puzzle, since every tree of t contains t and
        new values may have dual 0."""
        rv, ra, rb = self._arrays()
        nv = len(self.vals)
        n0 = self.PI.shape[1]
        lh = lg = 0.0
        for ti, t in enumerate(self.roots):
            c = np.zeros(nv)
            c[:n0] = self.PI[ti]
            D = np.full(nv, _INF)
            D[:self.ns] = 0.0
            best = np.full(nv, -1, dtype=np.int64)
            _labels(self.ns, rv, ra, rb, c, D, best, True)
            lh += D[self.idx[t]]
            lg += self.PI[ti, self.idx[t]]
        return lh, lg

    # ---- integer master --------------------------------------------------- #
    def solve_ip(self, time_limit):
        from ortools.sat.python import cp_model
        cid, groups = self._incidence()
        m = cp_model.CpModel()
        lam = [m.NewBoolVar("") for _ in cid]
        by_t = [[] for _ in self.roots]
        for j, (ti, _) in enumerate(cid):
            by_t[ti].append(lam[j])
        for l in by_t:
            m.AddExactlyOne(l)
        zs, ws, zhint = [], [], []
        for s, mem in groups:
            if len(s) == 1:
                zs.append(lam[s[0]])             # private to one column
            else:
                z = m.NewBoolVar("")
                for j in s:
                    m.AddImplication(lam[j], z)
                zs.append(z)
                zhint.append((z, mem))
            ws.append(len(mem))
        m.Minimize(sum(w * z for w, z in zip(ws, zs)))
        inc_ids = {self.idx[v] for v in self.inc}
        hint = set()
        for ti in range(len(self.roots)):       # incumbent cones are always in the pool
            ks = [k for k, (key, _) in enumerate(self.cols[ti]) if key <= inc_ids]
            if ks:
                hint.add((ti, max(ks, key=lambda k: len(self.cols[ti][k][0]))))
        for j, tk in enumerate(cid):
            m.AddHint(lam[j], 1 if tk in hint else 0)
        hint_vals = set()
        for ti, k in hint:
            hint_vals |= self.cols[ti][k][0]
        for z, mem in zhint:
            m.AddHint(z, 1 if mem[0] in hint_vals else 0)
        s = cp_model.CpSolver()
        s.parameters.num_workers = 1
        s.parameters.max_time_in_seconds = max(0.5, time_limit)
        status = s.Solve(m)
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return None
        chosen = [cid[j] for j in range(len(cid)) if s.Value(lam[j])]
        self.st["ip_obj"] = int(round(s.ObjectiveValue()))
        self.st["ip_bound"] = float(s.BestObjectiveBound())
        self.st["ip_optimal"] = status == cp_model.OPTIMAL
        return chosen

    def decode(self, chosen):
        """Merge chosen trees (first definition wins, tree by tree) -> verified program or None."""
        best = None
        for order in (chosen, chosen[::-1], sorted(chosen, key=lambda tk: -len(self.cols[tk[0]][tk[1]][0]))):
            defs = {}
            for ti, k in order:
                for v, d in self.cols[ti][k][1]:
                    if v not in defs:
                        defs[v] = d
            need = closure(defs, self.roots, self.starts)
            if need is None:
                continue
            defs = {v: defs[v] for v in need}
            if best is not None and len(defs) >= len(best[0]):
                continue
            prog = realise(self.p, defs, self.pos_list)
            if prog is None:
                self.st["unsched"] = self.st.get("unsched", 0) + 1
                continue
            best = (defs, need, prog)
        return best

    def adopt(self, sol):
        defs, need, prog = sol
        self._add_cones(defs, need)              # GC'd cones: keeps the model equal to the true cost
        if len(prog) < len(self.best_prog):
            self.best_prog = prog
            self.inc = defs
            self.inc_order = need
            return True
        return False

    # ---- candidate generation (rows and columns of new values) ---------- #
    def expand(self, cap=1100, k_rel=12, k_new=3, smax=1.01):
        """Add to H: one-operation relations among the active values, and 1-new-value recipes
        v = a o w, w = b o c (a, b, c active, w not) for incumbent values v."""
        nv = len(self.vals)
        inc_ids = {self.idx[v] for v in self.inc}
        g = np.ones(nv)
        if self.PI is not None:
            n0 = self.PI.shape[1]
            g[:n0] = 1.0 - self.zl
        g[list(inc_ids)] = 0.0
        g[:self.ns] = 0.0
        act = np.argsort(g, kind="stable")[:cap]
        vals = np.array([self.vals[i] for i in act], dtype=np.int64)
        o = np.argsort(vals)
        A, ids = vals[o], act[o]                 # sorted values, their value ids
        ga = g[ids]
        n = len(A)
        pv, pop, pa, pb = _pairs(A, self.L)
        pos = np.minimum(np.searchsorted(A, pv), n - 1)
        inA = A[pos] == pv
        # relations among active values
        m = inA & (pos != pa) & (pos != pb) & (ids[pos] >= self.ns)
        rv_, ro, ra_, rb_ = pos[m], pop[m], pa[m], pb[m]
        added_rel = 0
        if len(rv_):
            sel = _top_k(rv_, ga[ra_] + ga[rb_], k_rel)
            for v, op, a, b in zip(rv_[sel], ro[sel], ra_[sel], rb_[sel]):
                added_rel += self._add_rec(int(A[v]), int(op), int(A[a]), int(A[b]))
        # P1 = new values, one recipe each (the one with the cheapest operands)
        m = ~inA
        pv, pop, pa, pb = pv[m], pop[m], pa[m], pb[m]
        o = np.lexsort((ga[pa] + ga[pb], pv))
        pv, pop, pa, pb = pv[o], pop[o], pa[o], pb[o]
        first = np.r_[True, pv[1:] != pv[:-1]]
        pv, pop, pa, pb = pv[first], pop[first], pa[first], pb[first]
        np1 = len(pv)
        rows = np.array([i for i in range(n) if int(ids[i]) in inc_ids], dtype=np.int64)
        H = [[], [], [], [], []]                 # v row, a, form, p1 position, score
        a = A[None, :]
        for lo in range(0, len(rows), 64):
            rr = rows[lo:lo + 64]
            v = A[rr][:, None]
            forms = (
                (v - a, v > a),                                    # v = a + w
                (v + a, (v + a) <= self.L),                        # v = w - a
                (a - v, a > v),                                    # v = a - w
                (v // a, (v % a) == 0),                            # v = a * w
                (v * np.where(a <= self.L // v, a, 1), a <= self.L // v),   # v = w / a
                (a // v, (a % v) == 0),                            # v = a / w
            )
            for f, (w, ok) in enumerate(forms):
                w = np.where(ok, w, 0)
                p = np.minimum(np.searchsorted(pv, w), np1 - 1)
                hit = ok & (pv[p] == w)
                vi, ai = np.nonzero(hit)
                if not len(vi):
                    continue
                ph = p[vi, ai]
                vrow = rr[vi]
                sc = ga[ai] + ga[pa[ph]] + ga[pb[ph]]
                keep = (sc <= smax) & (pa[ph] != vrow) & (pb[ph] != vrow) & (ai != vrow)
                H[0].append(vrow[keep]); H[1].append(ai[keep]); H[2].append(np.full(keep.sum(), f))
                H[3].append(ph[keep]); H[4].append(sc[keep])
        added_new = 0
        if H[0]:
            hv, ha, hf, hp, hs = (np.concatenate(x) for x in H)
            if len(hv):
                # prefer new values that serve several incumbent values
                cnt = np.bincount(hp, minlength=np1)[hp]
                sel = _top_k(hv, hs - 1e-3 * np.minimum(cnt, 50), k_new)
                for v, ai, f, p in zip(hv[sel], ha[sel], hf[sel], hp[sel]):
                    w = int(pv[p])
                    self._add_rec(w, int(pop[p]), int(A[pa[p]]), int(A[pb[p]]))
                    V, Aa = int(A[v]), int(A[ai])
                    if f == 0:
                        r = (V, 0, Aa, w)
                    elif f == 1:
                        r = (V, 1, w, Aa)
                    elif f == 2:
                        r = (V, 1, Aa, w)
                    elif f == 3:
                        r = (V, 2, Aa, w)
                    elif f == 4:
                        r = (V, 3, w, Aa)
                    else:
                        r = (V, 3, Aa, w)
                    added_new += self._add_rec(*r)
        self.st["relations"] = self.st.get("relations", 0) + added_rel
        self.st["new_recipes"] = self.st.get("new_recipes", 0) + added_new
        return added_rel + added_new


# --------------------------------------------------------------------------- #
def _valid(puzzle, prog):
    try:
        check_program(puzzle, prog)
        return True
    except Exception:
        return False


def _run(puzzle, pool, time_limit, mode, st, ip_share=0.3):
    t0 = time.time()
    end = t0 + time_limit
    cg = _CG(puzzle, pool, st)
    if not cg.roots:
        return cg.best_prog
    st["lifted"] = len(cg.inc)
    st["seed_cols"] = sum(len(c) for c in cg.cols)
    st["seed_vals"] = len(cg.vals) - cg.ns
    if mode == "seed":
        st["z_rmp"] = cg.solve_lp()
        chosen = cg.solve_ip(min(0.5 * time_limit, end - time.time()))
        if chosen:
            sol = cg.decode(chosen)
            if sol:
                cg.adopt(sol)
        return cg.best_prog
    rng = np.random.default_rng(1)
    k_new = 3 if mode == "full" else 0
    t_dive = t0 + (1.0 - ip_share) * time_limit
    dives = stale = 0
    tr = st.setdefault("trace", [])

    def root():
        cg.expand(k_new=k_new)
        cg.cg(min(t_dive, time.time() + 0.2 * time_limit))
        st["primal_cols"] = st.get("primal_cols", 0) + cg.price_primal()

    root()
    st["z_root0"] = cg.z_rmp
    while time.time() < t_dive and stale < 4:
        chosen = cg.dive(t_dive, rng if dives else None)
        if chosen is None:
            break
        dives += 1
        sol = cg.decode(chosen)
        st.setdefault("dive_vals", []).append(len(sol[0]) if sol else None)
        if sol and cg.adopt(sol):
            stale = 0
            tr.append((round(time.time() - t0, 1), "dive", len(cg.best_prog)))
            root()
        else:
            stale += 1
    st["dives"] = dives
    st["after_dive"] = len(cg.best_prog)
    left = end - time.time()
    if left > 1.0:
        chosen = cg.solve_ip(left - 0.5)
        if chosen:
            sol = cg.decode(chosen)
            if sol and cg.adopt(sol):
                tr.append((round(time.time() - t0, 1), "ip", len(cg.best_prog)))
    cg.solve_lp()
    st["z_rmp"] = cg.z_rmp
    st["L_H"], st["L_glob"] = cg.bounds()
    st["cols"] = sum(len(c) for c in cg.cols)
    st["vals"] = len(cg.vals) - cg.ns
    st["recipes"] = len(cg.rec)
    return cg.best_prog


def improve(puzzle: Puzzle, programs, time_limit: float = 60.0, stats: dict | None = None,
            mode: str = "full") -> Program:
    """Column generation over a pool of programs of one puzzle.

    mode: "seed"  = integer master over the per-program target cones only (recombination);
          "graph" = pricing over the pool's recipes and one-operation relations, no new values;
          "full"  = also 1-new-value recipes.
    Returns a verified program, never longer than the best valid input."""
    st = stats if stats is not None else {}
    t0 = time.time()
    if programs and programs[0] and isinstance(programs[0][0], str):
        programs = [programs]
    pool, seen = [], set()
    for pr in programs:
        pr = [tuple(i) for i in pr]
        if tuple(pr) not in seen and _valid(puzzle, pr):
            seen.add(tuple(pr))
            pool.append(pr)
    if not pool:
        raise ValueError(f"{puzzle.id}: no valid input program")
    pool.sort(key=len)
    best = pool[0]
    st["input"] = len(best)
    try:
        prog = _run(puzzle, pool, time_limit, mode, st)
        prog = [tuple(i) for i in prog]
        if len(prog) < len(best) and _valid(puzzle, prog):
            best = prog
    except Exception as e:                       # never fail the caller
        st["error"] = repr(e)
    st["best"] = len(best)
    st["seconds"] = round(time.time() - t0, 2)
    return best
