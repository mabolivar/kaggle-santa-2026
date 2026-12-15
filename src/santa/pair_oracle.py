"""Learned "pair oracle" experiments on top of v2 (cheapest-next).

See report/pair_oracle.md for the design and the measured results. Three ideas
are implemented, each switchable in `solve`:

(a) within-puzzle memory
    * `IncrementalP`: the one-step map P = {a op b : a, b in S} is kept across
      rounds and only extended with pairs that involve values new in S (valid
      because S only grows unless LRU evicts; on eviction it is rebuilt).
    * plan cache: the best plan ever found for each remaining target is kept
      and re-priced against the current S; the cheaper of cached / fresh wins.
(b)+(c) learned cost model
    * `CostModel`: ridge-free least-squares fit of the realised Planner cost of
      a value m (labels harvested from `Planner.memo`) on scale-free features
      of (m, S). `LearnedPlanner` uses it in place of the hand-written ranking
      heuristic `Planner.h`.
    * pricing="model": rank remaining targets by the learned cost, plan only
      the `top` best-ranked with the real Planner (time saving, (c)).

Nothing here is registered in policies.py; it is an experiment module.
"""
from __future__ import annotations

import bisect
import json
import math

from .cheapest_next import tree_cost
from .io import Program, Puzzle
from .solver import Machine, Planner


# --------------------------------------------------------------------------- #
# Features and the learned cost model
# --------------------------------------------------------------------------- #
DIVK = 48   # 48 = every S value below m (the definition the weights were fitted with)

# Weights fitted on practice slice P[2::4] (labels: realised Planner cost of
# expanded nodes, beam 6 / budget 3000), tuned on P[1::4], evaluated on P[0::4].
DEFAULT_W = [3.1766856742724006, 2.680483390522748, -0.08334879410289421, 1.7246724972754144,
             -1.5202436452353532, -0.7259701629945955, 2.819972291233329]
FEATURES = ("one", "rel", "rel2", "near", "div", "logS", "lbase")


def features(m: int, Sl: list, logbase: float) -> list:
    """Scale-free features of value m given the sorted register values Sl."""
    lm = math.log2(m + 1)
    rel = lm / logbase
    k = bisect.bisect_left(Sl, m)
    d = min(abs(m - Sl[k]) if k < len(Sl) else m, abs(m - Sl[k - 1]) if k else m)
    near = math.log2(d + 1) / max(1.0, lm)          # 0 = next to a value in S, 1 = far
    div = 0.0                  # largest divisor among the DIVK largest S values < m, in bits of m
    for s in reversed(Sl[max(0, k - DIVK):k]):
        if s >= 2 and m % s == 0:
            div = math.log2(s) / lm
            break
    return [1.0, rel, rel * rel, near, div, math.log2(len(Sl)), logbase / 64.0]


class CostModel:
    def __init__(self, w: list | None = None):
        self.w = w

    def fit(self, X: list, y: list) -> "CostModel":
        import numpy as np

        A, b = np.asarray(X, float), np.asarray(y, float)
        self.w = np.linalg.lstsq(A, b, rcond=None)[0].tolist()
        return self

    def predict_f(self, f: list) -> float:
        return sum(wi * fi for wi, fi in zip(self.w, f))

    def save(self, path) -> None:
        with open(path, "w") as fh:
            json.dump({"features": FEATURES, "w": self.w}, fh)

    @classmethod
    def load(cls, path) -> "CostModel":
        with open(path) as fh:
            return cls(json.load(fh)["w"])


# --------------------------------------------------------------------------- #
# Planner variants
# --------------------------------------------------------------------------- #
class IncrementalP:
    """One-step map kept across rounds (variant a)."""

    def __init__(self, limit: int):
        self.limit = limit
        self.S: set = set()
        self.P: dict = {}

    @staticmethod
    def _pairs(a, b, limit, out, S):
        if a > b:
            a, b = b, a
        for op, v in (("+", a + b), ("*", a * b)):
            if v <= limit and v not in S and v not in out:
                out[v] = (op, b, a, v)
        if b > a:
            v = b - a
            if v not in S and v not in out:
                out[v] = ("-", b, a, v)
            if b % a == 0:
                v = b // a
                if v not in S and v not in out:
                    out[v] = ("/", b, a, v)
        elif 1 not in S and 1 not in out:
            out[1] = ("/", a, a, 1)

    def update(self, S: set) -> dict:
        if not self.S <= S:          # a value was evicted: rebuild from scratch
            self.S, self.P = set(), {}
        new = sorted(S - self.S)
        if new:
            P = {v: n for v, n in self.P.items() if v not in S}
            old = sorted(self.S)
            for x in new:
                for a in old:
                    self._pairs(a, x, self.limit, P, S)
            for i, x in enumerate(new):
                for y in new[i:]:
                    self._pairs(x, y, self.limit, P, S)
            self.P, self.S = P, set(S)
        return self.P


class FastPlanner(Planner):
    """Planner that receives a precomputed P instead of rebuilding it."""

    def __init__(self, S, limit, budget=3000, beam=3, P=None, model=None):
        self.S, self.Sl, self.limit = S, sorted(S), limit
        self.budget, self.beam, self.memo = budget, beam, {}
        if P is None:
            Planner.__init__(self, S, limit, budget, beam)
        else:
            self.P = P
            self.logbase = math.log2(max(3, max(S)))
        self.model = model
        self._hc: dict = {}
        self._logS = math.log2(len(self.Sl))

    def h(self, m: int) -> float:
        if self.model is None:
            return Planner.h(self, m)
        if m in self.S:
            return 0.0
        if m in self.P:
            return 1.0
        v = self._hc.get(m)
        if v is None:
            v = max(2.0, self._fast(m))
            self._hc[m] = v
        return v

    def _fast(self, m: int) -> float:
        """features() . w, computing only the features with a non-zero weight."""
        w = self.model.w
        lm = math.log2(m + 1)
        rel = lm / self.logbase
        v = w[0] + w[1] * rel + w[2] * rel * rel + w[5] * self._logS + w[6] * self.logbase / 64.0
        Sl = self.Sl
        if w[3]:
            k = bisect.bisect_left(Sl, m)
            d = min(abs(m - Sl[k]) if k < len(Sl) else m, abs(m - Sl[k - 1]) if k else m)
            v += w[3] * math.log2(d + 1) / max(1.0, lm)
        if w[4]:
            k = bisect.bisect_left(Sl, m)
            for s in reversed(Sl[max(0, k - DIVK):k]):
                if s >= 2 and m % s == 0:
                    v += w[4] * math.log2(s) / lm
                    break
        return v


class RecordingPlanner(FastPlanner):
    """Records (features, realised cost) for nodes expanded with budget left."""

    def __init__(self, *a, sink=None, **kw):
        super().__init__(*a, **kw)
        self.sink = sink

    def _search(self, n, depth=0):
        fresh = n not in self.S and n not in self.P and n not in self.memo and self.budget > 0
        res = Planner._search(self, n, depth)
        if fresh and self.sink is not None:
            self.sink.append((features(n, self.Sl, self.logbase), res[0], Planner.h(self, n)))
        return res


# --------------------------------------------------------------------------- #
# Driver: v2 loop with switchable pieces
# --------------------------------------------------------------------------- #
def live_cost(node, S: set) -> int | None:
    """Cost of emitting `node` now; None if a leaf is no longer available."""
    seen: set = set()

    def rec(n):
        if isinstance(n, int):
            return 0 if n in S else None
        if n[3] in S or n[3] in seen:
            return 0
        seen.add(n[3])
        a, b = rec(n[1]), rec(n[2])
        return None if a is None or b is None else 1 + a + b

    return rec(node)


def solve(puzzle: Puzzle, budget: int = 1000, score_budget: int = 300, beam: int = 3,
          model: CostModel | None = None, incremental: bool = False, cache: bool = False,
          pricing: str = "planner", top: int = 3, stats: dict | None = None,
          sink: list | None = None) -> Program:
    m = Machine(puzzle)
    if max(puzzle.starting_values) < 2 and puzzle.value_limit >= 2:
        one = puzzle.starting_values[0]
        m.emit("+", one, one, set())
    limit = puzzle.value_limit
    inc = IncrementalP(limit) if incremental else None
    best_plan: dict = {}
    st = stats if stats is not None else {}

    def mk(S, b, P):
        if sink is not None:
            return RecordingPlanner(S, limit, budget=b, beam=beam, P=P, model=model, sink=sink)
        return FastPlanner(S, limit, budget=b, beam=beam, P=P, model=model)

    while m.remaining:
        S = m.values
        P = inc.update(S) if inc else None
        pricer = mk(S, score_budget, P)
        P = pricer.P
        rem = sorted(m.remaining)
        best_t, best_node, best_c = None, None, None
        if pricing == "model" and model is not None:
            quick = [t for t in rem if t in P]
            if quick:
                best_t = quick[0]
                best_node, best_c = P[best_t], 1
            else:
                ranked = sorted(rem, key=lambda t: (pricer.h(t), t))
                cand = ranked[:top]
                st["model_rounds"] = st.get("model_rounds", 0) + 1
                for t in cand:
                    node = pricer.plan(t)
                    c = tree_cost(node)
                    if best_c is None or c < best_c:
                        best_t, best_node, best_c = t, node, c
        else:
            for t in rem:
                node = pricer.plan(t)
                c = tree_cost(node)
                if cache and t in best_plan:
                    cc = live_cost(best_plan[t], S)
                    if cc is not None and cc < c:
                        node, c = best_plan[t], cc
                        st["cache_hits"] = st.get("cache_hits", 0) + 1
                    elif cc is None or c < cc:
                        best_plan[t] = node
                elif cache:
                    best_plan[t] = node
                if best_c is None or c < best_c:
                    best_t, best_node, best_c = t, node, c
                    if c <= 1:
                        break
        if best_c > 2:
            node = mk(S, budget, P).plan(best_t)
            if tree_cost(node) < best_c:
                best_node = node
                if cache:
                    best_plan[best_t] = node
        m.emit_tree(best_node)
    return m.program


def learned_v2(puzzle: Puzzle) -> Program:
    """v2 with the learned ranking heuristic (best variant in report/pair_oracle.md)."""
    return solve(puzzle, model=CostModel(DEFAULT_W), incremental=True)
