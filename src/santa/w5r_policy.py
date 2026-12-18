"""R2.1 deployment rule (spec section 6): choose the highest score strictly above 1e-12 else baseline."""
from __future__ import annotations

import hashlib
import json

import numpy as np

from .w5r_features import FEATURE_NAMES, H, action_id, raw_features, zfeatures

EPS = 1e-12


class Policy:
    def __init__(self, w, scale, name="policy", checkpoint_hash=None):
        self.w = np.asarray(w, dtype=np.float64)
        self.scale = np.asarray(scale, dtype=np.float64)
        self.name = name
        self.checkpoint_hash = checkpoint_hash

    def score_menu(self, state, menu, F=None):
        F = raw_features(state, menu) if F is None else F
        Z = zfeatures(F, self.scale)
        s = Z @ self.w
        s[0] = 0.0                                 # baseline score is identically zero
        return F, Z, s

    def decide(self, state, menu, F=None):
        """Return (index, detail). menu[0] is the baseline. Invalid features -> baseline plus an error string."""
        try:
            F, Z, s = self.score_menu(state, menu, F)
            if not np.all(np.isfinite(s)):
                raise ValueError("nonfinite scores")
        except Exception as e:                      # invalid features / incompatible checkpoint
            return 0, {"error": f"{type(e).__name__}: {e}", "scores": None}
        idx = 0
        if len(menu) > 1:
            top = float(np.max(s[1:]))
            if top > EPS:
                cand = [i for i in range(1, len(menu)) if s[i] >= top - EPS]
                idx = min(cand, key=lambda i: (menu[i].plan_id, action_id(menu[i])))
        contrib = (Z[idx] * self.w).tolist() if idx else [0.0] * len(self.w)
        return idx, {"scores": s.tolist(), "z": Z.tolist(), "features": F.tolist(), "contrib_chosen": contrib,
                     "error": None}


class Uniform:
    def __init__(self, seed):
        self.seed = seed
        self.name = f"uniform{seed}"

    def decide(self, state, menu, step):
        ids = [action_id(p) for p in menu]
        key = [H([self.seed, state.parent, step, a, "uniform"]) for a in ids]
        return min(range(len(menu)), key=lambda i: key[i]), {"error": None}
