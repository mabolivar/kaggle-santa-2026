"""A1: forward depth-first search with backward information for helper ordering (owner comment
7857388132 on PR #1).

Two otherwise identical forward DFS arms on relaxed value sets, built on the forward Pulse
engine (`fwd_pulse._Engine`):
  - expensive `decide` disabled (no LB calls) and no fixed dive limit;
  - the same greedy seed and completion schedule (`completion_share` of elapsed CPU);
  - forced target closure: when a missing target is one write away, that write is the only child;
  - duplicate removal: a set S is expanded once (|S| = |S0| + g, so the first arrival has the
    same g);
  - safe bound g + n >= U only (n = missing targets, each needs its own write);
  - 48-register allocation and replay through `fwd_pulse_alloc.run(search=...)`.

The arms differ only in helper order:
  numeric   ascending value (the engine's own numerical tie-break)
  ranked    for each missing target t, the helpers x reachable in one write from S that make t
            one write away (t = x op a, a op x with a in S, or x op x; `one_step_inverse`).
            Key: more distinct targets unlocked first, then more reuse (number of (t, a, form)
            decompositions using x), then smaller value. Zero-hit helpers are kept, last.
            The index is computed once per state, and its CPU is charged to the arm.

The score never prunes. With the stack exhausted the search is complete on the relaxed model
(the result is then proved); otherwise L = min(U, min psi over the stack and the active state).
"""
from __future__ import annotations

from collections import Counter, defaultdict
from functools import partial
from math import isqrt

from .fwd_pulse import Result, _Cap, _Engine, _Node, _moves, _unroll


def inverse_counts(t, S, limit):
    """{h: number of decompositions} for every h not in S, 1 <= h <= limit, with t = h op a,
    a op h (a in S) or h op h, legal under the calculator rules. The key set equals
    `arithmetic.one_step_inverse(t, S, limit)`."""
    out = Counter()
    for a in S:
        for h in (t - a, a - t, t + a):
            if 1 <= h <= limit:
                out[h] += 1
        if t % a == 0:
            out[t // a] += 1
        if t * a <= limit:
            out[t * a] += 1
        if a % t == 0:
            out[a // t] += 1
    if t % 2 == 0:
        out[t // 2] += 1
    r = isqrt(t)
    if r * r == t:
        out[r] += 1
    for a in S:
        out.pop(a, None)
    out.pop(0, None)
    return out


def helper_rank(S, missing, candidates, limit):
    """Candidates sorted best first: (-distinct targets unlocked, -reuse, value)."""
    hits = defaultdict(set)
    reuse = Counter()
    cand = set(candidates)
    for t in missing:
        for h, k in inverse_counts(t, S, limit).items():
            if h in cand:
                hits[h].add(t)
                reuse[h] += k
    nonzero = {h: v for h, v in hits.items() if v}
    order = sorted(cand, key=lambda h: (-len(hits.get(h, ())), -reuse[h], h))
    return order, nonzero, reuse


class _DFS(_Engine):
    def __init__(self, starts, targets, limit, *, cap_s, ranked, completion_share=0.2,
                 on_incumbent=None, max_stack=3_000_000, completion=True):
        super().__init__(starts, targets, limit, cap_s=cap_s, dominance=False, canonical=False,
                         R=None, lb=False, completion=completion,
                         completion_share=completion_share, dive=1, decide_limits=None,
                         on_incumbent=on_incumbent, initial_U=None, forced=True,
                         max_queue=None)
        self.ranked = ranked
        self.max_stack = max_stack
        self.stack: list = []
        self.seen: set = set()
        self.st.update(dfs_pops=0, max_depth=0, max_stack=0, dup_cuts=0, rank_states=0,
                       zero_hit_states=0)

    def cur_L(self):
        L = self.U
        if self.active is not None and self.active < L:
            L = self.active
        for n in self.stack:
            if n.psi < L:
                L = n.psi
        return L

    def _push(self, node, key_psi=None):   # stack, not heap
        node.compact()
        self.stack.append(node)
        self.st["pushes"] += 1
        if len(self.stack) > self.st["max_stack"]:
            self.st["max_stack"] = len(self.stack)
        if self.max_stack is not None and len(self.stack) >= self.max_stack:
            raise _Cap("memory")

    def _order(self, node, mv):
        T = self.T
        hits = [r for r in mv if r in T]
        if hits:                               # forced target closure
            self.st["forced"] += 1
            return [min(hits)]
        if not self.ranked:
            return sorted(mv)
        self.st["rank_states"] += 1
        order, h, _ = helper_rank(node.S, T - node.S, mv, self.limit)
        if not h:
            self.st["zero_hit_states"] += 1
        return order

    def _expand_dfs(self, node):
        self.st["expansions"] += 1
        mv = _moves(node.vals, node.S, self.limit)
        kids = []
        for r in self._order(node, mv):
            self._check()
            write, _ = mv[r]
            self.st["generated"] += 1
            g2 = node.g + 1
            hit = r in self.T
            n2 = node.n - 1 if hit else node.n
            if n2 == 0:
                if g2 < self.U:
                    self._incumbent(_unroll((node.prefix, write)), "goal")
                continue
            psi = max(g2 + n2, node.psi)
            if psi >= self.U:
                self.st["prune_bound"] += 1
                continue
            smask = node.smask | self._b(r)
            if smask in self.seen:
                self.st["dup_cuts"] += 1
                continue
            self.seen.add(smask)
            kids.append(_Node(None, None, None, None, g2, n2, psi, (node.prefix, write), r,
                              self.next_id))
            self.next_id += 1
        for k in reversed(kids):               # best child on top of the stack
            self._push(k)

    def run(self) -> Result:
        S0, T = self.S0, self.T
        n0 = len(T - S0)
        if n0 == 0:
            self.U, self.best = 0, []
            self._note()
            return self._result()
        root = _Node(None, None, None, None, 0, n0, n0, None, None, self.next_id)
        self.next_id += 1
        self._fill(root)
        self.seen.add(root.smask)
        self.active = root.psi
        self._note()
        try:
            self._maybe_complete(root)          # shared greedy seed
            self.active = None
            self._push(root)
            while self.stack:
                self._check(force=True)
                node = self.stack.pop()
                self.st["pops"] += 1
                self.st["dfs_pops"] += 1
                if node.psi >= self.U:
                    self.st["prune_bound_pop"] += 1
                    continue
                self._fill(node)
                self.active = node.psi
                if node.g > self.st["max_depth"]:
                    self.st["max_depth"] = node.g
                if node.g > 0:
                    self._maybe_complete(node)
                if node.psi < self.U:
                    self._expand_dfs(node)
                self.active = None
        except _Cap as e:
            self.st["capped"] = True
            self.st["cap_reason"] = e.reason
        self.st["stack_empty"] = int(not self.stack and not self.st.get("capped"))
        return self._result()


def dfs_search(starts, targets, limit, *, cap_s=None, ranked=False, on_incumbent=None,
               completion_share=0.2, completion=True, max_stack=3_000_000, **_ignored) -> Result:
    """Forward DFS (A1). Signature compatible with `fwd_pulse_alloc.run(search=...)`."""
    return _DFS(starts, targets, limit, cap_s=cap_s, ranked=ranked, on_incumbent=on_incumbent,
                completion_share=completion_share, completion=completion,
                max_stack=max_stack).run()


search_numeric = partial(dfs_search, ranked=False)
search_ranked = partial(dfs_search, ranked=True)
