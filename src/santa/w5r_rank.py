"""R2.1 pairwise ranker: 12 coefficients, deterministic full-batch fit, lossless checkpoints (spec section 5)."""
from __future__ import annotations

import json
import math

import numpy as np

from .w5r_features import FEATURE_NAMES, FORMULA_VERSION, NF, H

STEPS = 400
LR = 0.003
L2 = 0.05


def _sigmoid_neg(m):
    """1/(1+exp(m)) evaluated stably for an array m."""
    out = np.empty_like(m)
    pos = m >= 0
    e = np.exp(-m[pos])
    out[pos] = e / (1.0 + e)
    out[~pos] = 1.0 / (1.0 + np.exp(m[~pos]))
    return out


class PairSet:
    """Strict pairs grouped by parent -> visit. Each pair: d = z(winner) - z(loser)."""

    def __init__(self, pairs, allowed_parents=None):
        """pairs: list of dicts {parent, round, visit, ids:(winner_action, loser_action), d: array}.
        allowed_parents: if given, any pair from another parent is a hard error (held-out rows never fit)."""
        if allowed_parents is not None:
            bad = sorted({p["parent"] for p in pairs} - set(allowed_parents))
            if bad:
                raise ValueError(f"held-out or unknown parents in the fit set: {bad}")
        pairs = sorted(pairs, key=lambda p: (p["parent"], p["round"], p["visit"], p["ids"][0], p["ids"][1]))
        self.pairs = pairs
        if not pairs:
            raise ValueError("zero informative pairs blocks the fit")
        self.D = np.stack([np.asarray(p["d"], dtype=np.float64) for p in pairs])
        if not np.all(np.isfinite(self.D)):
            raise ValueError("nonfinite pair features")
        groups: dict = {}
        for i, p in enumerate(pairs):
            groups.setdefault(p["parent"], {}).setdefault((p["round"], p["visit"]), []).append(i)
        npar = len(groups)
        wt = np.zeros(len(pairs))
        for par, vis in groups.items():
            for _, idx in vis.items():
                for i in idx:
                    wt[i] = 1.0 / len(idx) / len(vis) / npar
        self.wt = wt
        self.n_parents = npar
        self.n_visits = sum(len(v) for v in groups.values())

    def objective(self, w):
        m = self.D @ w
        return float(np.sum(self.wt * np.logaddexp(0.0, -m)) + L2 * float(w @ w))

    def grad(self, w):
        m = self.D @ w
        g = -(self.wt * _sigmoid_neg(m)) @ self.D
        return g + 2.0 * L2 * w          # 0.1 w, added once after averaging

    def hash(self):
        return H([[p["parent"], p["round"], p["visit"], list(p["ids"]), [float(x).hex() for x in p["d"]]]
                  for p in self.pairs])


def fit(ps: PairSet, steps=STEPS, lr=LR):
    w = np.zeros(NF)
    hist = [ps.objective(w)]
    for _ in range(steps):
        w = w - lr * ps.grad(w)
        hist.append(ps.objective(w))
        assert np.isfinite(w).all() and np.isfinite(hist[-1])
        assert hist[-1] <= hist[-2] + 1e-10, "objective increased"
    return w, hist


def save_checkpoint(path, w, scale, rounds, data_hash, config_hash, hist, code_sha, extra=None):
    ck = {"formula": FORMULA_VERSION, "feature_names": list(FEATURE_NAMES),
          "w_hex": [float(x).hex() for x in w], "scale_hex": [float(x).hex() for x in scale],
          "w": [float(x) for x in w], "scale": [float(x) for x in scale], "rounds": rounds,
          "data_hash": data_hash, "config_hash": config_hash, "code_sha": code_sha,
          "objective_first": hist[0], "objective_last": hist[-1], "objective_history": [float(h) for h in hist],
          "steps": STEPS, "lr": LR, "l2": L2}
    if extra:
        ck.update(extra)
    ck["checkpoint_hash"] = H({k: ck[k] for k in ("formula", "w_hex", "scale_hex", "rounds", "data_hash", "config_hash")})
    import os
    if os.path.exists(path):
        raise FileExistsError(path)
    with open(path, "w") as f:
        json.dump(ck, f, indent=1, sort_keys=True)
    return ck


def load_checkpoint(path):
    ck = json.load(open(path))
    w = np.array([float.fromhex(x) for x in ck["w_hex"]])
    scale = np.array([float.fromhex(x) for x in ck["scale_hex"]])
    if list(ck["feature_names"]) != list(FEATURE_NAMES) or ck["formula"] != FORMULA_VERSION:
        raise ValueError("incompatible checkpoint")
    return ck, w, scale
