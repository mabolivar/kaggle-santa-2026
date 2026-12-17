"""R6: pairwise-ranking infrastructure for the schema-v1 training-example exchange (opt-in; solver untouched).

Pieces
------
* ``check_rows`` / ``QueryKey``: manifest split + leakage guard.
* ``certified_queries`` / ``empirical_queries``: same-state strict-preference pair construction.
  Lower scores win.  For preferred i over j: X = phi(j) - phi(i), b = base(j) - base(i),
  w = min(3, separation or observed gap), normalised within state, then puzzles are balanced.
  Certified (exact / restricted-exact) and empirical (observed rollout) supervision are separate code paths and
  never mix.  A fit is for ONE teacher, ONE task and ONE scope kind.
* ``Examples``: the single example set consumed by *both* models (identical pairs by construction).
* ``LinearRanker`` (control; ``dagger.fit``) and ``CatBoostRanker`` (frozen nonlinear challenger, PairLogit with
  explicit within-query pairs; optional import).  ``ExpansionRanker`` is the frozen fallback if catboost is
  unavailable (fixed expansion + the same logistic fit).
* ``evaluate``: top-choice regret, recall of an optimal action at beam width B, decisions changed.
* ``run_policy`` / ``ScoredAdapter``: run a scorer through ``rank_manifest.run_loop`` as a forced-action hook, with
  inference CPU accounted separately, verified physical length from ``pulse_sbalt.program_of``.

Nothing here is imported by solver defaults.  Never writes ``dagger_weights.json``.
"""
from __future__ import annotations

import json
import math
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Sequence

import numpy as np

from . import rank_manifest as rm

QUERY_KEYS = ("puzzle", "policy", "state", "task", "candidates", "teacher", "scope", "units", "continuation")
CERTIFIED = ("optimal", "bounded")
MAX_WEIGHT = 3.0
SPLIT_ALIAS = {"pilot_train": "train", "pilot_val": "val"}

# frozen challenger configuration (frozen before any validation; see docs/plans/rank_fit-results.md)
CATBOOST_PARAMS = dict(loss_function="PairLogit", iterations=100, depth=3, learning_rate=0.1, l2_leaf_reg=3.0,
                       random_seed=0, thread_count=1, allow_writing_files=False, verbose=False)
LINEAR_PARAMS = dict(lam=1.0, T=1.0)
SHARING_KEYS = ("share", "reuse", "fanout", "srel", "snear")
PRESSURE_KEYS = ("press", "live", "slot")


class SplitError(ValueError):
    pass


# ------------------------------------------------------------------------------------------ manifest guard
def load_manifest(path) -> dict:
    with open(path) as fh:
        return json.load(fh)


def puzzle_splits(manifest: dict) -> dict[str, str]:
    out = {}
    for name, alias in SPLIT_ALIAS.items():
        for p in manifest["splits"][name]:
            if p in out:
                raise SplitError(f"{p} in two splits")
            out[p] = alias
    return out


def check_rows(rows: Sequence[dict], manifest: dict) -> None:
    """Refuse rows that mismatch the manifest hash/split, and any puzzle appearing under two splits."""
    ps = puzzle_splits(manifest)
    seen: dict[str, set] = defaultdict(set)
    for r in rows:
        if r["manifest"] != manifest["manifest_hash"]:
            raise SplitError(f"row manifest {r['manifest']} != {manifest['manifest_hash']}")
        want = ps.get(r["puzzle"])
        if want is None:
            raise SplitError(f"puzzle {r['puzzle']} not in the pilot splits")
        if r["split"] != want:
            raise SplitError(f"puzzle {r['puzzle']}: row split {r['split']!r} != manifest {want!r}")
        seen[r["puzzle"]].add(r["split"])
    bad = [p for p, s in seen.items() if len(s) > 1]
    if bad:
        raise SplitError(f"train/val leakage for {bad}")


def _qkey(r: dict) -> tuple:
    return tuple(r[k] for k in QUERY_KEYS)


def _features(r: dict, nf: int | None):
    f = r.get("features")
    if f is None:
        return None
    if isinstance(f, dict):
        return None            # dict features need names; callers convert before (see rows_with_names)
    try:
        v = np.asarray(f, float)
    except (TypeError, ValueError):
        return None
    if v.ndim != 1 or not np.all(np.isfinite(v)) or (nf is not None and len(v) != nf):
        return None
    return v


def rows_with_names(rows: Sequence[dict], names: Sequence[str]) -> list[dict]:
    """Convert dict-valued features to lists in ``names`` order (missing key -> None -> row excluded)."""
    out = []
    for r in rows:
        f = r.get("features")
        if isinstance(f, dict):
            r = dict(r, features=[f.get(n) for n in names])
        out.append(r)
    return out


# ------------------------------------------------------------------------------------------ example sets
@dataclass
class Query:
    key: tuple
    puzzle: str
    actions: list            # unique action hashes participating (order = first appearance, then sorted)
    phi: np.ndarray          # (n, F)
    base: np.ndarray         # (n,)
    pairs: list              # (winner_idx, loser_idx, weight) in raw (un-normalised) gap units

    @property
    def state(self):
        return self.key[2]


@dataclass
class Examples:
    queries: list
    kind: str                # "certified" | "empirical"
    teacher: str
    task: str
    scope: str | None
    feature_names: list
    report: dict = field(default_factory=dict)
    # filled by finalize():
    X: np.ndarray | None = None
    b: np.ndarray | None = None
    w: np.ndarray | None = None
    pair_ids: list | None = None

    def finalize(self) -> "Examples":
        """Normalise weights within state (sum 1), then balance puzzles (each puzzle total 1)."""
        per_state = []
        for q in self.queries:
            tot = sum(g for _, _, g in q.pairs)
            per_state.append([g / tot for _, _, g in q.pairs] if tot > 0 else [])
        by_puz = defaultdict(float)
        for q, ws in zip(self.queries, per_state):
            by_puz[q.puzzle] += sum(ws)
        X, b, w, ids = [], [], [], []
        for q, ws in zip(self.queries, per_state):
            for (i, j, _), wt in zip(q.pairs, ws):
                X.append(q.phi[j] - q.phi[i])
                b.append(q.base[j] - q.base[i])
                w.append(wt / by_puz[q.puzzle])
                ids.append((q.key, q.actions[i], q.actions[j]))
        nf = len(self.feature_names)
        self.X = np.asarray(X, float).reshape(len(X), nf)
        self.b = np.asarray(b, float)
        self.w = np.asarray(w, float)
        self.pair_ids = ids
        return self

    @property
    def puzzles(self):
        return sorted({q.puzzle for q in self.queries})

    def pair_set(self):
        return sorted(self.pair_ids)


def _select(rows, teacher, task, scope, split, report):
    sel = []
    for r in rows:
        if r["teacher"] != teacher or r["task"] != task or r["split"] != split:
            continue
        if scope is not None and r["scope"] != scope:
            continue
        sel.append(r)
    scopes = sorted({r["scope"] for r in sel})
    if scope is None and len(scopes) > 1:
        raise ValueError(f"multiple scopes {scopes}; pass scope= (exact / restricted-exact / rollout never mix)")
    report["scopes"] = scopes
    return sel


def _group(sel, nf, report):
    """Group by query; drop rows with absent features; quarantine queries with conflicting duplicates."""
    qs: dict[tuple, dict] = defaultdict(dict)
    dropped = defaultdict(int)
    quarantined = set()
    for r in sel:
        phi = _features(r, nf)
        if phi is None:
            dropped["absent_features"] += 1
            continue
        k = _qkey(r)
        d = qs[k]
        a = r["action"]
        d.setdefault(a, []).append((r, phi))
    report["dropped_rows"] = dict(dropped)
    return qs, quarantined


def _phi_base(entries):
    phis = {tuple(p) for _, p in entries}
    bases = {r.get("base", 0.0) for r, _ in entries}
    if len(phis) > 1 or len(bases) > 1:
        return None
    return entries[0][1], float(bases.pop())


def certified_queries(rows: Sequence[dict], teacher: str, task: str, scope: str | None = None,
                      split: str = "train", min_sep: float = 0.0) -> Examples:
    """Certified supervision: pair i over j iff ``strict_preference`` (UB(i) < LB(j)); separation = LB(j)-UB(i).
    Unknown / observed / invalid / infeasible / tie rows never create pairs.  Duplicate rows of one action are
    merged by interval intersection (conflicting features or empty intersection quarantine the query)."""
    rep: dict = {"rows_in": len(rows)}
    sel = _select(rows, teacher, task, scope, split, rep)
    nf = None
    for r in sel:
        f = _features(r, None)
        if f is not None:
            nf = len(f)
            break
    groups, _ = _group(sel, nf, rep)
    queries, quar, nunk, nzero = [], 0, 0, 0
    for k, acts in sorted(groups.items(), key=lambda kv: repr(kv[0])):
        cert = {}
        bad = False
        for a, ents in acts.items():
            pb = _phi_base(ents)
            if pb is None:
                bad = True
                break
            ok = [r for r, _ in ents if r["status"] in CERTIFIED]
            nunk += len(ents) - len(ok)
            if not ok:
                continue
            lb = max((r["lb"] for r in ok if r["lb"] is not None), default=None)
            ub = min((r["ub"] for r in ok if r["ub"] is not None), default=None)
            if lb is not None and ub is not None and lb > ub:
                bad = True
                break
            cert[a] = (lb, ub, pb[0], pb[1], ok[0])
        if bad:
            quar += 1
            continue
        names = sorted(cert)
        pairs, idx = [], {a: n for n, a in enumerate(names)}
        for x in range(len(names)):
            for y in range(x + 1, len(names)):
                ra, rb = _merged(cert[names[x]]), _merged(cert[names[y]])
                s = rm.strict_preference(ra, rb)
                if s == 0:
                    nzero += 1
                    continue
                if s is None:
                    continue
                win, lose = (x, y) if s == -1 else (y, x)
                sep = cert[names[lose]][0] - cert[names[win]][1]
                if sep <= min_sep:
                    continue
                pairs.append((win, lose, min(MAX_WEIGHT, float(sep))))
        if not pairs:
            continue
        used = sorted({i for p in pairs for i in p[:2]})
        remap = {o: n for n, o in enumerate(used)}
        queries.append(Query(k, k[0], [names[i] for i in used],
                             np.stack([cert[names[i]][2] for i in used]),
                             np.asarray([cert[names[i]][3] for i in used]),
                             [(remap[i], remap[j], g) for i, j, g in pairs]))
    rep.update(queries_with_pairs=len(queries), quarantined_queries=quar, uncertified_rows=nunk,
               certified_ties=nzero, pairs=sum(len(q.pairs) for q in queries), puzzles=len({q.puzzle for q in queries}))
    return Examples(queries, "certified", teacher, task, scope, _names(nf), rep).finalize()


def _merged(t):
    lb, ub, _, _, r = t
    return dict(r, lb=lb, ub=ub)


def empirical_queries(rows: Sequence[dict], teacher: str, task: str, scope: str | None = None,
                      split: str = "train", min_gap: float = 0.0) -> Examples:
    """Empirical supervision from ``observed`` rollout rows (ub only).  Paired rollout seeds are aggregated first:
    gap(i,j) = mean over seeds common to both actions of ub(j) - ub(i); i preferred iff gap > min_gap.  Several
    rows of one (action, seed) are averaged.  Never a proof; kept in its own dataset."""
    rep: dict = {"rows_in": len(rows)}
    sel = [r for r in _select(rows, teacher, task, scope, split, rep)]
    nobs = sum(r["status"] == "observed" for r in sel)
    rep["non_observed_rows_ignored"] = len(sel) - nobs
    sel = [r for r in sel if r["status"] == "observed" and r["ub"] is not None]
    nf = None
    for r in sel:
        f = _features(r, None)
        if f is not None:
            nf = len(f)
            break
    groups, _ = _group(sel, nf, rep)
    queries, quar, nz = [], 0, 0
    for k, acts in sorted(groups.items(), key=lambda kv: repr(kv[0])):
        per = {}
        bad = False
        for a, ents in acts.items():
            pb = _phi_base(ents)
            if pb is None:
                bad = True
                break
            by_seed = defaultdict(list)
            for r, _ in ents:
                by_seed[r["seed"]].append(float(r["ub"]))
            per[a] = ({s: float(np.mean(v)) for s, v in by_seed.items()}, pb)
        if bad:
            quar += 1
            continue
        names = sorted(per)
        pairs = []
        for x in range(len(names)):
            for y in range(x + 1, len(names)):
                sx, sy = per[names[x]][0], per[names[y]][0]
                common = sorted(set(sx) & set(sy))
                if not common:
                    continue
                gap = float(np.mean([sy[s] - sx[s] for s in common]))      # >0: x better (lower length)
                if abs(gap) <= min_gap:
                    nz += 1
                    continue
                pairs.append((x, y, min(MAX_WEIGHT, gap)) if gap > 0 else (y, x, min(MAX_WEIGHT, -gap)))
        if not pairs:
            continue
        used = sorted({i for p in pairs for i in p[:2]})
        remap = {o: n for n, o in enumerate(used)}
        queries.append(Query(k, k[0], [names[i] for i in used],
                             np.stack([per[names[i]][1][0] for i in used]),
                             np.asarray([per[names[i]][1][1] for i in used]),
                             [(remap[i], remap[j], g) for i, j, g in pairs]))
    rep.update(queries_with_pairs=len(queries), quarantined_queries=quar, zero_gap_pairs=nz,
               pairs=sum(len(q.pairs) for q in queries), puzzles=len({q.puzzle for q in queries}))
    return Examples(queries, "empirical", teacher, task, scope, _names(nf), rep).finalize()


def _names(nf, names=None):
    return list(names) if names else [f"f{i}" for i in range(nf or 0)]


def with_names(ex: Examples, names: Sequence[str]) -> Examples:
    if len(names) != len(ex.feature_names):
        raise ValueError("feature name count mismatch")
    ex.feature_names = list(names)
    return ex


def feature_mask(names: Sequence[str], drop: Sequence[str] = ()) -> np.ndarray:
    """Boolean keep-mask: drop columns whose name contains any substring in ``drop`` (ablation switch).
    ``drop='sharing'`` / ``'pressure'`` expand to SHARING_KEYS / PRESSURE_KEYS."""
    keys = []
    for d in drop:
        keys += list(SHARING_KEYS) if d == "sharing" else list(PRESSURE_KEYS) if d == "pressure" else [d]
    return np.asarray([not any(k in n for k in keys) for n in names], bool)


# ------------------------------------------------------------------------------------------ models
class _Scaler:
    """Per-column scale from training candidates only (no centering: scores are used via differences)."""

    def __init__(self, ex: Examples, mask):
        allphi = np.concatenate([q.phi for q in ex.queries]) if ex.queries else np.zeros((1, len(mask)))
        s = allphi.std(0)
        self.s = np.where(s > 1e-12, s, 1.0)
        self.mask = mask


class LinearRanker:
    """Control: ``dagger.fit`` on scaled feature differences; score = base + phi . w (lower wins)."""
    name = "linear"

    def __init__(self, drop=(), **params):
        self.drop, self.params = tuple(drop), {**LINEAR_PARAMS, **params}

    def fit(self, ex: Examples):
        from .dagger import fit
        self.mask = feature_mask(ex.feature_names, self.drop)
        self.sc = _Scaler(ex, self.mask)
        X = ex.X[:, self.mask] / self.sc.s[self.mask]
        if len(X) == 0:
            raise ValueError("no training pairs")
        self.w = np.asarray(fit(X, ex.b, ex.w, **self.params))
        return self

    def raw_weights(self):
        """Weights in raw feature units over the full feature vector (0 for ablated columns)."""
        w = np.zeros(len(self.mask))
        w[self.mask] = self.w / self.sc.s[self.mask]
        return w

    def score(self, phi, base=None):
        phi = np.atleast_2d(np.asarray(phi, float))
        s = phi @ self.raw_weights()
        return s + (0.0 if base is None else np.asarray(base, float))


class ExpansionRanker(LinearRanker):
    """Frozen fallback challenger: fixed expansion [phi, phi^2, pairwise products] + the same logistic fit."""
    name = "expansion"

    @staticmethod
    def expand(M):
        M = np.atleast_2d(M)
        n = M.shape[1]
        cross = [M[:, i] * M[:, j] for i in range(n) for j in range(i + 1, n)]
        return np.column_stack([M, M ** 2] + cross) if cross else np.column_stack([M, M ** 2])

    def fit(self, ex: Examples):
        from .dagger import fit
        self.mask = feature_mask(ex.feature_names, self.drop)
        allphi = np.concatenate([q.phi for q in ex.queries])[:, self.mask]
        self.s = np.where(allphi.std(0) > 1e-12, allphi.std(0), 1.0)
        E = [(self.expand(q.phi[:, self.mask] / self.s)) for q in ex.queries]
        Xs, bs, ws = [], [], []
        k = 0
        for q, Eq in zip(ex.queries, E):
            for i, j, _ in q.pairs:
                Xs.append(Eq[j] - Eq[i])
        X = np.asarray(Xs)
        sd = X.std(0)
        self.es = np.where(sd > 1e-12, sd, 1.0)
        self.w = np.asarray(fit(X / self.es, ex.b, ex.w, **self.params))
        return self

    def score(self, phi, base=None):
        phi = np.atleast_2d(np.asarray(phi, float))[:, self.mask] / self.s
        s = (self.expand(phi) / self.es) @ self.w
        return s + (0.0 if base is None else np.asarray(base, float))


class CatBoostRanker:
    """Frozen nonlinear challenger: CatBoost PairLogit with explicit within-query pairs and a base offset.
    CatBoost ranks higher-is-better, so the model predicts p = -(score - base): baseline = -base and the
    preferred action is the winner.  score = base - f(phi)."""
    name = "catboost"

    def __init__(self, drop=(), **params):
        self.drop, self.params = tuple(drop), {**CATBOOST_PARAMS, **params}

    def fit(self, ex: Examples):
        from catboost import CatBoost, Pool     # optional dependency, imported only here
        self.mask = feature_mask(ex.feature_names, self.drop)
        data, base, gid, pairs, pw = [], [], [], [], []
        off = 0
        # per-pair weights: identical ex.w ordering as the linear fit
        k = 0
        for qi, q in enumerate(ex.queries):
            data.append(q.phi[:, self.mask])
            base.append(-q.base)
            gid += [qi] * len(q.actions)
            for i, j, _ in q.pairs:
                pairs.append((off + i, off + j))
                pw.append(ex.w[k])
                k += 1
            off += len(q.actions)
        if not pairs:
            raise ValueError("no training pairs")
        pool = Pool(np.concatenate(data), group_id=gid, pairs=pairs, pairs_weight=list(np.asarray(pw) * len(pw) / sum(pw)),
                    baseline=np.concatenate(base))
        self.model = CatBoost(self.params)
        self.model.fit(pool)
        return self

    def score(self, phi, base=None):
        phi = np.atleast_2d(np.asarray(phi, float))[:, self.mask]
        f = self.model.predict(phi, prediction_type="RawFormulaVal")
        return (0.0 if base is None else np.asarray(base, float)) - f


def make_challenger(drop=()):
    """Frozen choice: CatBoost if importable else ExpansionRanker."""
    try:
        import catboost  # noqa: F401
        return CatBoostRanker(drop)
    except ImportError:
        return ExpansionRanker(drop)


# ------------------------------------------------------------------------------------------ evaluation
def labelled_queries(rows: Sequence[dict], teacher: str, task: str, scope: str | None = None,
                     split: str = "val", kind: str = "certified") -> list[dict]:
    """Per-query labelled candidate tables for evaluation: value = ub (certified: optimal/bounded; empirical:
    mean observed ub over seeds).  ``optimal_set``: certified: actions whose UB <= every other LB (so provably
    optimal among labelled); empirical: the argmin of the mean observed value (an estimate only)."""
    rep: dict = {}
    sel = _select(rows, teacher, task, scope, split, rep)
    nf = None
    for r in sel:
        f = _features(r, None)
        if f is not None:
            nf = len(f)
            break
    groups, _ = _group(sel, nf, rep)
    out = []
    for k, acts in sorted(groups.items(), key=lambda kv: repr(kv[0])):
        cand = []
        for a, ents in acts.items():
            pb = _phi_base(ents)
            if pb is None:
                continue
            if kind == "certified":
                ok = [r for r, _ in ents if r["status"] in CERTIFIED]
                if not ok:
                    continue
                lb = max((r["lb"] for r in ok if r["lb"] is not None), default=None)
                ub = min((r["ub"] for r in ok if r["ub"] is not None), default=None)
                cand.append((a, pb[0], pb[1], lb, ub))
            else:
                ok = [r for r, _ in ents if r["status"] == "observed" and r["ub"] is not None]
                if not ok:
                    continue
                v = float(np.mean([r["ub"] for r in ok]))
                cand.append((a, pb[0], pb[1], None, v))
        if len(cand) < 2:
            continue
        ubs = [c[4] for c in cand]
        best = min(ubs)
        if kind == "certified":
            opt = [c[0] for c in cand if c[4] == best and all(c2[3] is None or c2[3] >= best for c2 in cand if c2 is not c)]
        else:
            opt = [c[0] for c in cand if c[4] == best]
        out.append({"key": k, "puzzle": k[0], "actions": [c[0] for c in cand], "phi": np.stack([c[1] for c in cand]),
                    "base": np.asarray([c[2] for c in cand]), "value": np.asarray(ubs, float),
                    "optimal_set": set(opt)})
    return out


def evaluate(queries: Sequence[dict], scorer: Callable | None, beam: int = 3) -> dict:
    """scorer(phi, base) -> scores (lower wins); None = the base policy alone (argmin base).
    Reports per-puzzle means so a paired bootstrap over puzzles is possible.  Ties broken by candidate order."""
    per_puz = defaultdict(lambda: {"regret": [], "recall": [], "changed": []})
    for q in queries:
        s = q["base"] if scorer is None else np.asarray(scorer(q["phi"], q["base"]), float)
        order = np.argsort(s, kind="stable")
        top = order[0]
        regret = float(q["value"][top] - q["value"].min())
        recall = any(q["actions"][i] in q["optimal_set"] for i in order[:beam]) if q["optimal_set"] else None
        changed = int(top != np.argsort(q["base"], kind="stable")[0])
        d = per_puz[q["puzzle"]]
        d["regret"].append(regret)
        d["changed"].append(changed)
        if recall is not None:
            d["recall"].append(float(recall))
    pm = {p: {k: (float(np.mean(v)) if v else None) for k, v in d.items()} for p, d in per_puz.items()}

    def avg(key):
        v = [d[key] for d in pm.values() if d[key] is not None]
        return float(np.mean(v)) if v else None
    return {"n_queries": len(queries), "n_puzzles": len(pm), "regret": avg("regret"), f"recall@{beam}": avg("recall"),
            "decisions_changed": avg("changed"), "per_puzzle": pm}


def paired_bootstrap(a: dict, b: dict, key: str = "regret", n: int = 2000, seed: int = 0) -> dict:
    """Bootstrap over puzzles of mean(a[key]) - mean(b[key]) (per-puzzle means; negative = a better for regret)."""
    ps = sorted(set(a["per_puzzle"]) & set(b["per_puzzle"]))
    d = np.asarray([a["per_puzzle"][p][key] - b["per_puzzle"][p][key] for p in ps
                    if a["per_puzzle"][p][key] is not None and b["per_puzzle"][p][key] is not None])
    if not len(d):
        return {"n": 0}
    rng = np.random.default_rng(seed)
    m = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(n)]
    return {"n": int(len(d)), "mean": float(d.mean()), "ci95": [float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))],
            "wins": int((d < 0).sum()), "ties": int((d == 0).sum()), "losses": int((d > 0).sum()),
            "largest_win": float(d.min()), "largest_loss": float(d.max())}


# ------------------------------------------------------------------------------------------ policy adapter
class ScoredAdapter:
    """Forced-action hook for ``rank_manifest.run_loop``.

    ``candidates(dec) -> (actions, phi, base)`` where each action is a forced dict (``{"steps":..}`` or
    ``{"defs":..}``) -- supplied by the teacher/feature code, not invented here.  The scorer picks the lowest
    score; any exception, empty set or non-finite score returns None (the original fallback runs).
    Candidate generation and scoring CPU are accumulated separately (``cpu_cand`` / ``cpu_score``)."""

    def __init__(self, candidates: Callable, scorer: Callable, max_decisions: int | None = None):
        self.candidates, self.scorer, self.max_decisions = candidates, scorer, max_decisions
        self.cpu_cand = self.cpu_score = 0.0
        self.n = self.changed = self.fallback = 0
        self.log: list = []

    def __call__(self, dec):
        if self.max_decisions is not None and dec.index >= self.max_decisions:
            return None
        self.n += 1
        t0 = time.process_time()
        try:
            actions, phi, base = self.candidates(dec)
        except Exception:
            self.fallback += 1
            return None
        t1 = time.process_time()
        self.cpu_cand += t1 - t0
        try:
            s = np.asarray(self.scorer(np.asarray(phi, float), np.asarray(base, float)), float)
            if len(s) != len(actions) or not len(s) or not np.all(np.isfinite(s)):
                raise ValueError("bad scores")
            k = int(np.argmin(s))
        except Exception:
            self.fallback += 1
            self.cpu_score += time.process_time() - t1
            return None
        self.cpu_score += time.process_time() - t1
        bk = int(np.argmin(base))
        self.changed += int(k != bk)
        self.log.append({"index": dec.index, "state": rm.state_hash(dec.pool, dec.rem), "pick": k, "base_pick": bk,
                         "n": len(actions)})
        return actions[k]


def run_policy(puzzle, adapter: Callable | None, **loop_kwargs) -> dict:
    """Run the loop with ``adapter`` as hook and measure verified physical length.  Returns lengths, validity and
    CPU (total loop CPU includes the hook; adapter CPU split is on the adapter).  ``adapter=None`` is the control."""
    from .pulse_sbalt import program_of
    t0 = time.process_time()
    pool, _, _ = rm.run_loop(puzzle, hook=adapter, **loop_kwargs)
    cpu = time.process_time() - t0
    virtual = len(pool.defs)
    try:
        prog, info = program_of(puzzle, pool)
    except Exception as e:                       # InvalidProgram etc.: counted invalid, never dropped
        return {"puzzle": puzzle.id, "virtual": virtual, "physical": None, "valid": False, "error": str(e)[:200],
                "cpu_s": cpu}
    return {"puzzle": puzzle.id, "virtual": virtual, "physical": None if prog is None else len(prog),
            "valid": prog is not None, "cpu_s": cpu,
            "cpu_cand": getattr(adapter, "cpu_cand", 0.0), "cpu_score": getattr(adapter, "cpu_score", 0.0)}
