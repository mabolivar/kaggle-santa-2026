"""w5_learn: Wave 5 student (L). Feature scorer, label -> example conversion, on-policy collector, matched arms.

Student protocol: ``scores(state, plans)``; uses only state/plan fields and the menu itself. No teacher calls, no
builder_options calls (inference CPU is charged in G3). numpy only (no torch import).

Frozen conventions (decided before any run):
* Roll-in mixture: one uniform per step, the expert acts iff u <= beta, the student acts if u > beta (w4_rank /
  imitation semantics). beta=1 is the expert roll-in, so DAgger(beta=1) == static learner; this is a test.
* Expert = the certified plan with the smallest regret_hi (ties: baseline first, then lowest menu index).
* Multi-label target: O = {plans whose lo <= min over the menu of hi}; plans strictly separated from the minimum
  are the negatives. Loss = -log sum_{i in O} softmax_i (ties are never broken).
* Certified label = proof EXACT, or BOUNDED, with scope relaxed_full | relaxed_group | physical_tiny. A menu is a usable
  example only if every plan in it is certified. Rollout labels (NOT_A_PROOF) are only usable as grade
  'rollout' for plumbing and never count for G2, practice fitting or the pairwise arm.
* Pairwise arm: pair (i,j) needs hi_i < lo_j; weight = lo_j - hi_i (certified minimum separation). If all weights
  are one magnitude the arm is reported as degenerate, not reweighted.
* Stress trajectories (chooser forced_stress) never enter fitting or G2 counts.
* Failure stages: generation (propose/menu check), transition (apply/complete/finish), proof (label call
  failed or label not certified), transfer (certified labels exist on expert/baseline-path states but not at
  states the student actually visits).
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from collections import Counter
from pathlib import Path

import numpy as np

from . import w5_contract as W
from . import w5_loop as LP

SCHEMA = "w5_learn.features.v1"
KINDS = W.KINDS
OPS = W.OPS
CERT_SCOPES = ("relaxed_full", "relaxed_group", "physical_tiny")
FEATURES = (
    ["n_writes", "n_writes_sq", "hits", "hit_frac", "all_done", "unused_frac", "chain_frac", "reuse_prefix_frac",
     "start_operand_frac", "max_bits", "mean_bits", "covers_n", "covers_overlap_base", "rem_after_frac",
     "rem_frac", "log_limit", "step_log", "n_vs_base", "hits_vs_base", "hitfrac_vs_base", "n_vs_menu",
     "hits_vs_menu", "hitfrac_vs_menu", "menu_size"]
    + [f"kind_{k}" for k in KINDS] + [f"op_{o}" for o in OPS])
NF = len(FEATURES)
FORBIDDEN = ("plan_id", "index", "meta", "label", "regret", "teacher")
assert not any(f in n for n in FEATURES for f in FORBIDDEN)
SCHEMA_HASH = hashlib.sha256((SCHEMA + "|" + ",".join(FEATURES)).encode()).hexdigest()[:16]


def _bits(x: int) -> int:
    return int(x).bit_length()


def plan_features(state: W.State, plan: W.Plan, base: W.Plan | None) -> list[float]:
    n = len(plan.writes)
    rem = set(state.remaining)
    vals = set(state.values)
    starts = set(state.starts)
    prefix_new = {w[3] for w in state.prefix}
    produced = [w[3] for w in plan.writes]
    hits = sum(1 for v in produced if v in rem)
    rem_after = len(rem - set(produced))
    # internal use: a produced value used by a later write of the plan, or a target (not wasted)
    used_later = set()
    for k, (_, a, b, _) in enumerate(plan.writes):
        used_later.update(x for x in (a, b) if x in produced[:k])
    unused = sum(1 for v in produced if v not in rem and v not in used_later)
    chain = sum(1 for (_, a, b, _) in plan.writes if a in produced or b in produced)
    operands = [x for w in plan.writes for x in (w[1], w[2])]
    reuse_prefix = sum(1 for x in operands if x in prefix_new)
    start_op = sum(1 for x in operands if x in starts)
    lim_bits = max(1, _bits(state.limit))
    bits = [_bits(v) / lim_bits for v in produced]
    cov = set(plan.covers)
    bcov = set(base.covers) if base is not None else set()
    f = [n / 6.0, (n / 6.0) ** 2, hits / 6.0, hits / n, float(rem_after == 0), unused / n, chain / n,
         reuse_prefix / max(1, len(operands)), start_op / max(1, len(operands)), max(bits), sum(bits) / n,
         len(cov) / 4.0, len(cov & bcov) / max(1, len(cov | bcov)), rem_after / max(1, len(state.targets)),
         len(rem) / max(1, len(state.targets)), math.log2(max(2, state.limit)) / 40.0,
         math.log1p(state.step) / 6.0]
    return f


def featurize(state: W.State, plans) -> np.ndarray:
    base = next((p for p in plans if p.kind == "baseline"), None)
    rows = [plan_features(state, p, base) for p in plans]
    base_row = next((r for p, r in zip(plans, rows) if p.kind == "baseline"), None)
    m = np.array(rows, dtype=float)
    # indices into base feature vector: 0 n/6, 2 hits/6, 3 hit_frac
    mean = m.mean(axis=0)
    out = []
    for p, r in zip(plans, rows):
        b = base_row if base_row is not None else mean
        out.append(r + [r[0] - b[0], r[2] - b[2], r[3] - b[3], r[0] - mean[0], r[2] - mean[2], r[3] - mean[3],
                        len(plans) / 8.0]
                   + [float(p.kind == k) for k in KINDS] + [float(sum(1 for w in p.writes if w[0] == o)) / len(p.writes)
                                                           for o in OPS])
    X = np.array(out, dtype=float)
    assert X.shape[1] == NF, (X.shape, NF)
    return X


# ----------------------------------------------------------------------------------------------------- scorer
class Net:
    """score = tanh(X W1 + b1) . w2 + X . wl  (hidden=0 -> linear only). numpy, Adam."""

    def __init__(self, seed: int = 0, hidden: int = 8, scale: float = 0.3):
        rng = np.random.default_rng(1000 + seed)
        self.hidden = hidden
        self.p = {"W1": rng.normal(0, scale, (NF, hidden)), "b1": np.zeros(hidden), "w2": rng.normal(0, scale, hidden),
                  "wl": rng.normal(0, scale, NF)}
        self.m = {k: np.zeros_like(v) for k, v in self.p.items()}
        self.v = {k: np.zeros_like(v) for k, v in self.p.items()}
        self.t = 0

    def forward(self, X):
        if self.hidden:
            H = np.tanh(X @ self.p["W1"] + self.p["b1"])
            return H @ self.p["w2"] + X @ self.p["wl"], H
        return X @ self.p["wl"], None

    def score(self, X):
        return self.forward(X)[0]

    def backward(self, X, H, ds):
        g = {"wl": X.T @ ds}
        if self.hidden:
            g["w2"] = H.T @ ds
            dH = np.outer(ds, self.p["w2"]) * (1 - H * H)
            g["W1"] = X.T @ dH
            g["b1"] = dH.sum(0)
        else:
            g.update(W1=np.zeros_like(self.p["W1"]), b1=np.zeros_like(self.p["b1"]), w2=np.zeros_like(self.p["w2"]))
        return g

    def adam(self, g, lr=0.02, b1=0.9, b2=0.999, eps=1e-8):
        self.t += 1
        for k in self.p:
            self.m[k] = b1 * self.m[k] + (1 - b1) * g[k]
            self.v[k] = b2 * self.v[k] + (1 - b2) * g[k] ** 2
            mh = self.m[k] / (1 - b1 ** self.t)
            vh = self.v[k] / (1 - b2 ** self.t)
            self.p[k] = self.p[k] - lr * mh / (np.sqrt(vh) + eps)

    def weights_hash(self) -> str:
        h = hashlib.sha256()
        for k in sorted(self.p):
            h.update(np.ascontiguousarray(self.p[k], dtype=np.float64).tobytes())
        return h.hexdigest()[:16]

    def save(self, path):
        Path(path).write_text(json.dumps({"schema": SCHEMA, "schema_hash": SCHEMA_HASH, "hidden": self.hidden,
                                          "p": {k: v.tolist() for k, v in self.p.items()}}))

    @classmethod
    def load(cls, path):
        d = json.loads(Path(path).read_text())
        assert d["schema_hash"] == SCHEMA_HASH, "feature schema mismatch"
        n = cls(0, d["hidden"])
        n.p = {k: np.array(v) for k, v in d["p"].items()}
        return n


class Student:
    """Student protocol implementation. Deterministic; ``name`` carries the weights hash."""

    def __init__(self, net: Net, tag: str = "w5_learn"):
        self.net = net
        self.name = f"{tag}:{net.weights_hash()}"

    def scores(self, state: W.State, plans) -> list[float]:
        return [float(x) for x in self.net.score(featurize(state, plans))]


def make_student(checkpoint_path=None, seed: int = 0, hidden: int = 8) -> Student:
    """Plug-in entry. No checkpoint: a deterministic seeded initial network (its choices are its own)."""
    if checkpoint_path:
        return Student(Net.load(checkpoint_path), tag="w5_learn.ckpt")
    return Student(Net(seed, hidden), tag=f"w5_learn.init{seed}")


# ----------------------------------------------------------------------------------------------------- labels
def certified(row: dict) -> bool:
    return (row["proof_status"] in ("EXACT", "BOUNDED") and row["scope"] in CERT_SCOPES
            and row["regret_lo"] is not None and row["regret_hi"] is not None)


def make_example(state: W.State, menu, rows, *, source: str, allow_rollout: bool = False):
    """(example | None, stage). stage in {'ok','proof'}; example carries X, lo, hi, optimal mask, pair list."""
    grade = None
    if all(certified(r) for r in rows):
        grade = "certified"
    elif allow_rollout and all(r["scope"] == "rollout" for r in rows):
        grade = "rollout"
    if grade is None:
        return None, "proof"
    lo = np.array([float(r["regret_lo"]) for r in rows])
    hi = np.array([float(r["regret_hi"]) for r in rows])
    opt = lo <= hi.min() + 1e-9
    pairs = []
    if grade == "certified":
        for i in range(len(rows)):
            for j in range(len(rows)):
                if hi[i] < lo[j] - 1e-9:
                    pairs.append((i, j, float(lo[j] - hi[i])))
    return {"parent": state.parent, "state_key": state.state_key, "content_key": state.content_key(),
            "step": state.step, "X": featurize(state, menu), "lo": lo, "hi": hi, "opt": opt, "pairs": pairs,
            "grade": grade, "source": source, "n": len(menu),
            "kinds": [p.kind for p in menu], "plan_ids": [p.plan_id for p in menu],
            "exact": all(r["proof_status"] == "EXACT" for r in rows)}, "ok"


def expert_index(menu, rows) -> int:
    big = 1 << 30
    return min(range(len(menu)), key=lambda k: (rows[k]["regret_hi"] if rows[k]["regret_hi"] is not None else big,
                                                menu[k].kind != "baseline", k))


# ----------------------------------------------------------------------------------------------------- loss/update
def example_grad(net: Net, ex, mode: str):
    X = ex["X"]
    s, H = net.forward(X)
    ds = np.zeros_like(s)
    if mode == "multilabel":
        if ex["opt"].all():
            return None
        p = np.exp(s - s.max())
        p /= p.sum()
        q = np.where(ex["opt"], p, 0.0)
        q /= q.sum()
        ds = p - q
        loss = -math.log(max(1e-12, float(p[ex["opt"]].sum())))
    elif mode == "pairwise":
        if not ex["pairs"]:
            return None
        loss = 0.0
        for i, j, w in ex["pairs"]:
            d = s[i] - s[j]
            sig = 1.0 / (1.0 + math.exp(d))
            ds[i] -= w * sig
            ds[j] += w * sig
            loss += w * math.log1p(math.exp(-d))
    else:
        raise ValueError(mode)
    return net.backward(X, H, ds), loss


def update(net: Net, data: list, rng, steps: int, batch: int, mode: str, lr: float = 0.02) -> dict:
    usable = [e for e in data if (e["pairs"] if mode == "pairwise" else not e["opt"].all())]
    if not usable:
        return {"steps": 0, "usable": 0, "loss": None}
    last = None
    for _ in range(steps):
        idx = rng.integers(0, len(usable), batch)
        acc, tot = None, 0.0
        for i in idx:
            r = example_grad(net, usable[i], mode)
            if r is None:
                continue
            g, l = r
            tot += l
            acc = g if acc is None else {k: acc[k] + g[k] for k in acc}
        if acc is not None:
            net.adam({k: v / batch for k, v in acc.items()}, lr=lr)
            last = tot / batch
    return {"steps": steps, "usable": len(usable), "loss": last}


def weight_spread(data: list) -> dict:
    ws = [w for e in data for (_, _, w) in e["pairs"]]
    c = Counter(round(w, 6) for w in ws)
    return {"pairs": len(ws), "distinct_magnitudes": len(c), "hist": dict(sorted(c.items())),
            "weighted_meaningful": len(c) > 1}


# ----------------------------------------------------------------------------------------------------- collector
class Collector:
    """Roll-in and labelling at the states a policy actually visits. Records are w5_contract records."""

    def __init__(self, gen, teacher_for, caps=None, allow_rollout=False):
        self.gen, self.teacher_for = gen, teacher_for
        self.caps = caps or {"menu_max": 8}
        self.allow_rollout = allow_rollout
        self.fail = Counter()                    # stage counters
        self.visited = Counter()                 # per source: states visited
        self.certified_states = Counter()        # per source
        self.label_cache: dict = {}
        self.label_cpu = 0.0
        self.queries = 0
        self.rows_student, self.rows_stress = [], []

    def _menu(self, state):
        try:
            return LP.checked_menu(self.gen, state, self.caps)
        except Exception as e:                    # generation stage
            self.fail["generation"] += 1
            self.fail["generation:" + type(e).__name__] += 1
            return None

    def _label(self, state, menu, root):
        key = (state.state_key, tuple(p.plan_id for p in menu))
        self.queries += 1
        if key in self.label_cache:
            return self.label_cache[key]
        t0 = time.process_time()
        try:
            rows = self.teacher_for(root.parent).label(state, menu, self.caps)
        except Exception as e:
            self.fail["proof"] += 1
            self.fail["proof:" + type(e).__name__] += 1
            rows = None
        self.label_cpu += time.process_time() - t0
        self.label_cache[key] = rows
        return rows

    def rollin(self, root: W.State, student, beta: float, rng, *, episode: str, max_queries: int, source: str,
               force_at: int | None = None, force_rule=None, expert_fallback: str = "student"):
        """Roll from ``root``. Every visited state with a menu is labelled (one query). Returns (examples, decisions,
        states). Expert acts iff u <= beta. ``force_at``: at that step execute a forced_stress deviation chosen by
        force_rule(menu, rows) -> index and mark that decision chooser='forced_stress'."""
        exs, decs, s, q = [], [], root, 0
        states = [root]
        while not s.done and q < max_queries:
            menu = self._menu(s)
            if menu is None:
                break
            rows = self._label(s, menu, root)
            q += 1
            self.visited[source] += 1
            ex, stage = (None, "proof")
            if rows is not None:
                ex, stage = make_example(s, menu, rows, source=source, allow_rollout=self.allow_rollout)
            if ex is None:
                self.fail["proof"] += 1
                self.fail[f"proof_uncertified:{source}"] += 1
            else:
                exs.append(ex)
                self.certified_states[source] += 1
            u = rng.uniform(0, 1)
            if force_at is not None and s.step == force_at and ex is not None and force_rule is not None:
                i = force_rule(menu, rows)
                chooser = "forced_stress"
            elif u <= beta and rows is not None and ex is not None:
                i, chooser = expert_index(menu, rows), "teacher"
            elif u <= beta and expert_fallback == "baseline":
                # expert drawn but this state is uncertified: the builder's own plan (disclosed reference policy)
                i, chooser = next(k for k, p in enumerate(menu) if p.kind == "baseline"), "baseline"
            else:
                try:
                    _, i, _, _ = LP.decide(self.gen, student, s, self.caps, episode=episode, trajectory=source)
                except Exception:
                    self.fail["generation"] += 1
                    break
                chooser = "student"
            try:
                succ = W.apply(s, menu[i])
            except Exception as e:
                self.fail["transition"] += 1
                self.fail["transition:" + type(e).__name__] += 1
                break
            rec = W.make_record("decision", parent=s.parent, episode=episode, trajectory=source, state_key=s.state_key,
                                content_key=s.content_key(), step=s.step, menu=[p.record() for p in menu],
                                chosen=menu[i].plan_id, chooser=chooser, successor_key=succ.state_key,
                                generator=self.gen.name, student=getattr(student, "name", None), cpu=0.0,
                                u=round(float(u), 6), beta=beta, expert=(menu[expert_index(menu, rows)].plan_id
                                                                         if rows is not None and ex is not None else None))
            decs.append(rec)
            (self.rows_stress if source == "stress" else self.rows_student).append(rec)
            s = succ
            states.append(s)
        return exs, decs, states
