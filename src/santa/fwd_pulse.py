"""Forward Pulse over relaxed value sets (plan 2026-12-18-1617, units U1-U4).

Relaxed model (KTD2). A state is (S, A, g): S the frozenset of values held (starting values
included), A = T & S the targets produced, g the number of writes so far. A move is one write
r = x op y with x, y in S, legal under the calculator rules and the value limit, and r not in S
(rewriting a held value cannot change the state, so the move list stays complete, R3). There is
no register limit. The goal is T <= S. A relaxed program is the ordered list of writes
(op, x, y, r).

Public API
  ids_min_writes(starts, targets, limit, canonical=False, max_depth=10)   U1 reference search
  search(starts, targets, limit, ...) -> Result                           U2-U4 anytime engine

Pruning rules (R8), each sound on its own:
  bound      g + LB(state) >= U
  dominance  a kept state (S', A', g') with S' >= S, A' >= A, g' <= g (KTD4)
  canonical  two consecutive independent writes r1, r2 are kept only in the order r1 < r2
             (KTD3). Never combined with dominance: search() raises ValueError.

Lower bound (KTD5). LB = n + k + 1 where n = |T - S| and budgets 0..k were completely excluded
by helper_pulse.decide on Query(S, G, G) with G = T - S. Budgets are tested only up to the
allowance a = U - 1 - g - n. Complete exclusions are stored in a table keyed by S; a state
S' <= S with the same goal set inherits them. Interrupted answers are used for the current state
only (their fully excluded budgets) and never stored (R11). A feasible answer within the
allowance is an exact completion and becomes the incumbent.

Queue and global L (KTD6). A popped state is expanded depth-first for `dive` writes; the
frontier is paused in a heap keyed by (psi, -g, id). psi uses pathmax: a child's psi is at least
its parent's psi, which is valid because every completion through the child is a completion
through the parent. Paused states carry the cheap bound max(n, parent psi); the decide-backed LB
is computed when the state is popped (if it rises, the state is re-pushed). The popped state
stays "active" until its whole dive has been pushed or pruned, so

  L = min(U, psi of the active state, min psi in the heap)

is a valid lower bound on the relaxed optimum at every moment, including a cap that fires
inside a dive, a decide call or a completion. A state pruned by dominance is covered by its
dominator (which is open, expanded, or pruned by bound); a state pruned by bound has
g + LB >= U.

Memory and forced writes (U8). Queued states are compact: a parent link plus the new write;
S, its sorted values and its masks are rebuilt from the write chain when the state is popped.
A forced target write is applied when a missing target is one write away: that write is the
state's only child. This is exact: an optimal completion must write the target at some point,
and since its operands are already held, moving that write to the front keeps every other write
legal and the length unchanged. It depends only on S, so it is compatible with dominance; it is
disabled together with canonical order. `max_queue` stops the search when the heap holds that
many states, with the current U and a valid L (nothing is dropped), tagged cap_reason=memory.

Completion (KTD7). At pauses the popped state is completed greedily with target_pulse's
Constructor (starts = S, targets = T - S, generous register file); the physical program is
replayed into relaxed writes. Completions are gated so that their CPU stays within
`completion_share` of elapsed CPU. Completion never prunes.
"""
from __future__ import annotations

import bisect
import heapq
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from .arithmetic import pair_results
from .helper_pulse import decide
from .pulse_types import FEASIBLE, INFEASIBLE, Limits, Query

Write = tuple  # (op, x, y, r)

_DEFAULT_DECIDE_NODES = 2000
_LB_BUDGET_NO_U = 1          # decide allowance while no incumbent exists
_CAP_CHECK_EVERY = 64
_DEFAULT_MAX_QUEUE = 3_000_000  # heap entries; about 0.3 KB each when compact


# ---------------------------------------------------------------------------------- moves
def _moves(vals, have, limit, last=None):
    """{r: (write, indep)} for every one-write result r not in `have`.

    vals is sorted(have). `indep` is True when some recipe of r does not read `last` (then r
    is computable before `last` was written). The witness write is the first recipe in the
    stable (x <= y, pair_results) order, preferring a recipe that does not read `last`."""
    out = {}
    n = len(vals)
    for i in range(n):
        x = vals[i]
        for j in range(i, n):
            y = vals[j]
            uses_last = last is not None and (x == last or y == last)
            for rec in pair_results(x, y, limit):
                r = rec.result
                if r in have:
                    continue
                cur = out.get(r)
                if cur is None:
                    out[r] = ((rec.op, rec.left, rec.right, r), not uses_last)
                elif not cur[1] and not uses_last:
                    out[r] = ((rec.op, rec.left, rec.right, r), True)
    return out


def _canonical_skip(r, last, indep) -> bool:
    """KTD3: the pair (last, r) is independent and out of order."""
    return last is not None and indep and r < last


# ---------------------------------------------------------------------------------- U1
def ids_min_writes(starts, targets, limit, canonical=False, max_depth=10, stats=None):
    """Minimum relaxed write count by plain iterative deepening (U1). The only cut is the
    trivial one: more missing targets than writes left. None if not found within max_depth.
    `stats` (optional dict) receives `expansions`."""
    S0 = frozenset(starts)
    T = frozenset(targets)
    st = stats if stats is not None else {}
    st.setdefault("expansions", 0)
    if T <= S0:
        return 0

    def dfs(have, missing, last, left):
        st["expansions"] += 1
        mv = _moves(sorted(have), have, limit, last if canonical else None)
        for r in sorted(mv):
            _, indep = mv[r]
            if canonical and _canonical_skip(r, last, indep):
                continue
            m2 = missing - 1 if r in T else missing
            if m2 == 0:
                return True
            if m2 > left - 1:
                continue
            have.add(r)
            ok = dfs(have, m2, r, left - 1)
            have.discard(r)
            if ok:
                return True
        return False

    n0 = len(T - S0)
    for d in range(n0, max_depth + 1):
        if dfs(set(S0), n0, None, d):
            return d
    return None


# ---------------------------------------------------------------------------------- U2
class DominanceStore:
    """Superset labels (KTD4). Labels live in buckets by |S| and A-mask; at most R labels per
    (|S|, A-mask) bucket (oldest evicted first; R=None unbounded). Eviction only weakens
    pruning. A new label replaces stored labels of the same set with g' >= g.

    In the relaxed model every write adds exactly one value, so |S| = |S0| + g along any path
    and S' >= S with g' <= g forces S' = S, g' = g: from one root, dominance reduces to
    duplicate detection of the same set reached in another order. The superset form is kept
    for states whose A holds targets produced and later overwritten (expert calls)."""

    def __init__(self, R: Optional[int] = 64):
        self.R = R
        self.buckets: dict = {}      # size -> {amask: [(smask, g, lid), ...]}
        self.sizes: list = []        # sorted sizes present
        self.min_g: dict = {}        # size -> smallest g ever stored there (skip test)
        self.n_labels = 0

    def dominated(self, smask: int, amask: int, size: int, g: int, exclude: int = -1) -> bool:
        for sz in reversed(self.sizes):
            if sz < size:
                break
            if self.min_g[sz] > g:
                continue
            for am, lst in self.buckets[sz].items():
                if am & amask != amask:
                    continue
                for sm, gg, lid in lst:
                    if gg <= g and sm & smask == smask and lid != exclude:
                        return True
        return False

    def insert(self, smask: int, amask: int, size: int, g: int, lid: int) -> None:
        b = self.buckets.get(size)
        if b is None:
            b = self.buckets[size] = {}
            bisect.insort(self.sizes, size)
            self.min_g[size] = g
        elif g < self.min_g[size]:
            self.min_g[size] = g
        lst = b.setdefault(amask, [])
        before = len(lst)
        # same size and S >= S' means S == S': drop same-set labels with g' >= g
        lst[:] = [e for e in lst if not (e[0] == smask and e[1] >= g)]
        lst.append((smask, g, lid))
        if self.R is not None and len(lst) > self.R:
            del lst[0: len(lst) - self.R]
        self.n_labels += len(lst) - before


# ---------------------------------------------------------------------------------- U3
class LBTable:
    """Complete exclusions keyed by S (as a bit mask), grouped by goal set (A-mask: T & S fixes
    T - S). `excluded(smask, amask)` returns the largest budget k completely excluded for S or
    for any stored superset with the same goals (-1 if none)."""

    def __init__(self):
        self.by_goals: dict = {}     # amask -> {smask: k}
        self.hits = 0

    def store(self, smask: int, amask: int, k: int) -> None:
        d = self.by_goals.setdefault(amask, {})
        if d.get(smask, -1) < k:
            d[smask] = k

    def excluded(self, smask: int, amask: int) -> int:
        d = self.by_goals.get(amask)
        if not d:
            return -1
        best = d.get(smask, -1)
        for sm, k in d.items():
            if k > best and sm & smask == smask:
                best = k
        if best >= 0:
            self.hits += 1
        return best


# ---------------------------------------------------------------------------------- U4
@dataclass
class Result:
    program: list = field(default_factory=list)
    U: Optional[int] = None
    L: int = 0
    tag: str = "best within T"
    stats: dict = field(default_factory=dict)
    trace: list = field(default_factory=list)


class _Cap(Exception):
    def __init__(self, reason="cpu"):
        super().__init__(reason)
        self.reason = reason


class _Node:
    """A search state. S, vals, smask and amask are filled only while the state is in use
    (popped or inside a dive); a queued state keeps them as None (U8)."""
    __slots__ = ("S", "vals", "smask", "amask", "g", "n", "psi", "prefix", "last", "lid",
                 "evaluated")

    def __init__(self, S, vals, smask, amask, g, n, psi, prefix, last, lid):
        self.S, self.vals, self.smask, self.amask = S, vals, smask, amask
        self.g, self.n, self.psi, self.prefix, self.last, self.lid = g, n, psi, prefix, last, lid
        self.evaluated = False

    def compact(self):
        self.S = self.vals = self.smask = self.amask = None


def _unroll(prefix) -> list:
    out = []
    while prefix is not None:
        prefix, w = prefix
        out.append(w)
    out.reverse()
    return out


class _Engine:
    def __init__(self, starts, targets, limit, *, cap_s, dominance, canonical, R, lb, completion,
                 completion_share, dive, decide_limits, on_incumbent, initial_U,
                 forced=True, max_queue=_DEFAULT_MAX_QUEUE):
        if canonical and dominance:
            raise ValueError("canonical order and dominance must not be enabled together (KTD3)")
        if dive < 1:
            raise ValueError("dive must be >= 1")
        if max_queue is not None and max_queue < 1:
            raise ValueError("max_queue must be >= 1 or None")
        self.t0 = time.process_time()
        self.S0 = frozenset(starts)
        self.T = frozenset(targets)
        self.limit = limit
        self.cap_s = cap_s
        self.dominance = dominance
        self.canonical = canonical
        self.use_lb = lb
        self.completion = completion
        self.share = completion_share
        self.dive = dive
        self.forced = forced and not canonical
        self.max_queue = max_queue
        self.decide_limits = decide_limits
        self.on_incumbent = on_incumbent
        self.U = float("inf") if initial_U is None else initial_U
        self.best: Optional[list] = None
        self.bit: dict = {}
        self.tbit = 0
        for t in sorted(self.T):
            self.tbit |= self._b(t)
        self.dom = DominanceStore(R) if dominance else None
        self.table = LBTable()
        self.dcache: dict = {}
        self.heap: list = []
        self.next_id = 0
        self.active: Optional[float] = None
        self.ticks = 0
        self.comp_cpu = 0.0
        self.comp_last = 0.0
        self.comp_first = None
        self.cb_cpu = 0.0             # CPU spent in on_incumbent (not billed to completion)
        self.trace: list = []
        self.last_UL = None
        self.st = dict(expansions=0, generated=0, pushes=0, pops=0, repushes=0,
                       prune_bound=0, prune_dominance=0, prune_canonical=0,
                       prune_bound_pop=0, prune_dominance_pop=0,
                       lb_calls=0, lb_table_hits=0, lb_infeasible=0, lb_feasible=0,
                       lb_unknown=0, lb_skipped=0, completion_calls=0, completion_cpu=0.0,
                       completion_fail=0, completion_first_cpu=0.0, incumbents=0,
                       incumbents_goal=0, incumbents_lb=0, incumbents_completion=0, cpu_s=0.0,
                       forced=0, max_heap=0)

    # ------------------------------------------------------------------ utilities
    def _b(self, v) -> int:
        b = self.bit.get(v)
        if b is None:
            b = self.bit[v] = 1 << len(self.bit)
        return b

    def _fill(self, node):
        """Rebuild S, vals and the masks of a compact state from its write chain."""
        if node.S is not None:
            return
        S = set(self.S0)
        prefix = node.prefix
        while prefix is not None:
            prefix, w = prefix
            S.add(w[3])
        smask = 0
        for v in S:
            smask |= self._b(v)
        node.S = frozenset(S)
        node.vals = sorted(S)
        node.smask = smask
        node.amask = smask & self.tbit

    def _push(self, node, key_psi):
        node.compact()
        heapq.heappush(self.heap, (key_psi, -node.g, node.lid, node))
        self.st["pushes"] += 1
        if len(self.heap) > self.st["max_heap"]:
            self.st["max_heap"] = len(self.heap)
        if self.max_queue is not None and len(self.heap) >= self.max_queue:
            raise _Cap("memory")

    def cpu(self) -> float:
        return time.process_time() - self.t0

    def _check(self, force=False):
        self.ticks += 1
        if self.cap_s is None:
            return
        if force or self.ticks % _CAP_CHECK_EVERY == 0:
            if self.cpu() > self.cap_s:
                raise _Cap()

    def _remaining(self) -> float:
        return float("inf") if self.cap_s is None else self.cap_s - self.cpu()

    def cur_L(self):
        L = self.U
        if self.active is not None and self.active < L:
            L = self.active
        if self.heap and self.heap[0][0] < L:
            L = self.heap[0][0]
        return L

    def _note(self):
        U = None if self.U == float("inf") else self.U
        L = self.cur_L()
        key = (U, L)
        if key != self.last_UL:
            self.last_UL = key
            self.trace.append((round(self.cpu(), 6), U, L))

    def _incumbent(self, prog, kind):
        if len(prog) >= self.U:
            return
        self.U = len(prog)
        self.best = list(prog)
        self.st["incumbents"] += 1
        self.st["incumbents_" + kind] += 1
        if self.on_incumbent is not None:
            c0 = time.process_time()
            self.on_incumbent(list(prog), self.U)
            self.cb_cpu += time.process_time() - c0
        self._note()

    def _replay_writes(self, have, writes):
        """Relaxed writes from (op, x, y, r) recipes, skipping results already held."""
        have = set(have)
        out = []
        for op, x, y, r in writes:
            if x not in have or y not in have:
                raise ValueError("operand missing")
            if r in have:
                continue
            have.add(r)
            out.append((op, x, y, r))
        return out, have

    # ------------------------------------------------------------------ lower bound
    def _decide_limits(self) -> Limits:
        dl = self.decide_limits
        if callable(dl):
            lim = dl()
        elif isinstance(dl, Limits):
            lim = Limits(deadline=dl.deadline, max_nodes=dl.max_nodes, max_bytes=dl.max_bytes,
                         seed=dl.seed, mode=dl.mode)
        elif isinstance(dl, dict):
            lim = Limits(**dl)
        else:
            lim = Limits(max_nodes=_DEFAULT_DECIDE_NODES)
        rem = self._remaining()
        if rem != float("inf"):
            lim.deadline = min(lim.deadline, time.monotonic() + max(0.0, rem))
        return lim

    def _lb_full(self, node) -> int:
        """Remaining-writes lower bound of `node` (KTD5). May raise the incumbent."""
        n = node.n
        if not self.use_lb:
            return n
        ex = self.table.excluded(node.smask, node.amask)
        if ex >= 0:
            self.st["lb_table_hits"] += 1
        lbv = n + ex + 1
        if self.U == float("inf"):
            a = _LB_BUDGET_NO_U
        else:
            a = int(self.U) - 1 - node.g - n
        if a < 0 or ex >= a:
            self.st["lb_skipped"] += 1
            return lbv
        goals = self.T - node.S
        q = Query(node.S, goals, goals, self.limit)
        self.st["lb_calls"] += 1
        d = decide(q, a, self._decide_limits(), cache=self.dcache)
        if d.status == INFEASIBLE:
            self.st["lb_infeasible"] += 1
            self.table.store(node.smask, node.amask, a)
            return n + a + 1
        if d.status == FEASIBLE:
            self.st["lb_feasible"] += 1
            if d.exhausted >= 0:
                self.table.store(node.smask, node.amask, d.exhausted)
            tail, have = self._replay_writes(node.S, [tuple(r) for r in d.recipes])
            if self.T <= have:
                self._incumbent(_unroll(node.prefix) + tail, "lb")
            return max(lbv, n + d.exhausted + 1)
        self.st["lb_unknown"] += 1            # interrupted: use, never store (R11)
        return max(lbv, n + d.exhausted + 1)

    # ------------------------------------------------------------------ completion
    def _maybe_complete(self, node):
        if not self.completion or node.n == 0:
            return
        if self.st["completion_calls"] > 0:
            if self.comp_cpu + self.comp_last > self.share * self.cpu():
                return
            if self._remaining() < 2 * self.comp_last:
                return
        c0 = time.process_time()
        cb0 = self.cb_cpu
        try:
            self._complete(node)
        finally:
            dt = time.process_time() - c0 - (self.cb_cpu - cb0)
            self.comp_cpu += dt
            self.comp_last = dt
            self.st["completion_calls"] += 1
            self.st["completion_cpu"] = self.comp_cpu
            if self.comp_first is None:
                self.comp_first = dt
                self.st["completion_first_cpu"] = dt

    def _complete(self, node):
        from .io import Puzzle
        from .target_pulse import Constructor
        starts = tuple(sorted(node.S))
        goals = tuple(sorted(self.T - node.S))
        p = Puzzle("fwd_completion", starts, goals, self.limit,
                   registers=max(48, len(starts) + 4 * len(goals) + 32))
        rem = self._remaining()
        deadline = None if rem == float("inf") else time.monotonic() + max(0.0, rem)
        try:
            c = Constructor(p, deadline=deadline)
            c.calibrate()
            phys = c.best
        except Exception:  # noqa: BLE001  completion is heuristic; failure gives no incumbent
            phys = None
        if not phys:
            self.st["completion_fail"] += 1
            return
        regs = list(starts) + [None] * (p.registers - len(starts))
        writes = []
        for op, i, j, d in phys:
            x, y = regs[i], regs[j]
            if op == "+":
                v = x + y
            elif op == "-":
                v = x - y
            elif op == "*":
                v = x * y
            else:
                v = x // y
            regs[d] = v
            writes.append((op, x, y, v))
        try:
            tail, have = self._replay_writes(node.S, writes)
        except ValueError:
            self.st["completion_fail"] += 1
            return
        if not self.T <= have:
            self.st["completion_fail"] += 1
            return
        self._incumbent(_unroll(node.prefix) + tail, "completion")

    # ------------------------------------------------------------------ expansion
    def _children(self, node, full) -> list:
        """Children surviving goal / canonical / bound / dominance, with cheap pathmax psi.
        Children are compact unless `full` (they are about to be used in a dive)."""
        self.st["expansions"] += 1
        T = self.T
        mv = _moves(node.vals, node.S, self.limit, node.last if self.canonical else None)
        kids = []
        order = sorted(mv)
        if self.forced:
            hits = [r for r in order if r in T]
            if hits:
                order = hits[:1]
                self.st["forced"] += 1
        for r in order:
            self._check()
            write, indep = mv[r]
            self.st["generated"] += 1
            if self.canonical and _canonical_skip(r, node.last, indep):
                self.st["prune_canonical"] += 1
                continue
            g2 = node.g + 1
            hit = r in T
            n2 = node.n - 1 if hit else node.n
            if n2 == 0:
                if g2 < self.U:
                    self._incumbent(_unroll((node.prefix, write)), "goal")
                continue
            psi = g2 + n2
            if node.psi > psi:
                psi = node.psi
            if psi >= self.U:
                self.st["prune_bound"] += 1
                continue
            b = self._b(r)
            smask = node.smask | b
            amask = node.amask | (b if hit else 0)
            size = len(node.vals) + 1
            if self.dom is not None:
                if self.dom.dominated(smask, amask, size, g2):
                    self.st["prune_dominance"] += 1
                    continue
                lid = self.next_id
                self.next_id += 1
                self.dom.insert(smask, amask, size, g2, lid)
            else:
                lid = self.next_id
                self.next_id += 1
            if full:
                S2 = node.S | {r}
                vals2 = list(node.vals)
                bisect.insort(vals2, r)
                kid = _Node(S2, vals2, smask, amask, g2, n2, psi, (node.prefix, write), r, lid)
            else:
                kid = _Node(None, None, None, None, g2, n2, psi, (node.prefix, write), r, lid)
            kids.append((hit, r, kid))
        return kids

    def _expand(self, node, depth):
        leaf = depth + 1 >= self.dive
        kids = self._children(node, full=not leaf)
        if leaf:
            for _, _, k in kids:
                if k.psi >= self.U:
                    self.st["prune_bound"] += 1
                    continue
                self._push(k, k.psi)
            return
        # inner dive level: full LB now (these states are expanded next), then order
        scored = []
        for hit, r, k in kids:
            self._check()
            if k.psi >= self.U:
                self.st["prune_bound"] += 1
                continue
            lbv = self._lb_full(k)
            k.evaluated = True
            if k.g + lbv > k.psi:
                k.psi = k.g + lbv
            if k.psi >= self.U:
                self.st["prune_bound"] += 1
                continue
            scored.append(((k.psi, -int(hit), r), k))
        scored.sort(key=lambda e: e[0])
        for _, k in scored:
            if k.psi >= self.U:
                self.st["prune_bound"] += 1
                continue
            if self.dom is not None and self.dom.dominated(k.smask, k.amask, len(k.vals), k.g,
                                                           exclude=k.lid):
                self.st["prune_dominance"] += 1
                continue
            self._expand(k, depth + 1)

    # ------------------------------------------------------------------ main loop
    def run(self) -> Result:
        S0, T = self.S0, self.T
        smask = 0
        for v in sorted(S0):
            smask |= self._b(v)
        amask = smask & self.tbit
        n0 = len(T - S0)
        if n0 == 0:
            self.U = 0
            self.best = []
            self._note()
            return self._result()
        root = _Node(S0, sorted(S0), smask, amask, 0, n0, n0, None, None, self.next_id)
        self.next_id += 1
        if self.dom is not None:
            self.dom.insert(smask, amask, len(S0), 0, root.lid)
        self.active = root.psi                        # L stays valid if a cap fires here
        self._note()
        try:
            self._maybe_complete(root)                # first incumbent before any LB call
            self.active = None
            self._push(root, root.psi)
            while self.heap:
                self._check(force=True)
                psi, _, _, node = heapq.heappop(self.heap)
                self._fill(node)
                self.active = psi
                self.st["pops"] += 1
                if psi >= self.U:
                    self.st["prune_bound_pop"] += 1
                    self.active = None
                    self._note()
                    continue
                if self.dom is not None and self.dom.dominated(node.smask, node.amask,
                                                               len(node.vals), node.g,
                                                               exclude=node.lid):
                    self.st["prune_dominance_pop"] += 1
                    self.active = None
                    self._note()
                    continue
                if not node.evaluated:
                    lbv = self._lb_full(node)
                    node.evaluated = True
                    if node.g + lbv > node.psi:
                        node.psi = node.g + lbv
                    if node.psi >= self.U:
                        self.st["prune_bound_pop"] += 1
                        self.active = None
                        self._note()
                        continue
                    if node.psi > psi:
                        self.st["repushes"] += 1
                        self.st["pushes"] -= 1        # a re-push is counted as repush only
                        self._push(node, node.psi)
                        self.active = None
                        self._note()
                        continue
                self.active = node.psi
                self._note()
                if node.g > 0:                        # root was completed before the loop
                    self._maybe_complete(node)
                if node.psi < self.U:
                    self._expand(node, 0)
                self.active = None
                self._note()
        except _Cap as e:
            self.st["capped"] = True
            self.st["cap_reason"] = e.reason
        return self._result()

    def _result(self) -> Result:
        L = self.cur_L()
        if L == float("inf"):                 # nothing reachable and no incumbent
            finite = [t[2] for t in self.trace if t[2] != float("inf")]
            L = finite[-1] if finite else len(self.T - self.S0)
        L = int(L)
        self._note()
        U = None if self.best is None else len(self.best)
        self.st["cpu_s"] = round(self.cpu(), 6)
        self.st["store_labels"] = self.dom.n_labels if self.dom is not None else 0
        self.st["callback_cpu"] = round(self.cb_cpu, 6)
        tag = "proved" if U is not None and U == L else "best within T"
        trace = [(c, u, (int(l) if l != float("inf") else L)) for c, u, l in self.trace]
        return Result(program=list(self.best) if self.best is not None else [], U=U, L=L,
                      tag=tag, stats=dict(self.st), trace=trace)


def search(starts, targets, limit, *, cap_s: float | None = None, dominance: bool = True,
           canonical: bool = False, R: int | None = 64, lb: bool = True, completion: bool = True,
           completion_share: float = 0.2, dive: int = 2, decide_limits=None,
           on_incumbent: Optional[Callable] = None, initial_U: int | None = None,
           forced: bool = True, max_queue: int | None = _DEFAULT_MAX_QUEUE) -> Result:
    """Anytime forward Pulse on the relaxed model (see module docstring).

    cap_s           hard cap on process CPU seconds; the best program so far and a valid L
                    are returned when it fires
    dominance/R     superset labels, at most R per (|S|, A-mask) bucket (None = unbounded)
    canonical       KTD3 order; ValueError together with dominance
    lb              decide-backed lower bound and table (else LB = missing targets)
    completion      greedy completion at pauses within `completion_share` of elapsed CPU
    dive            writes explored depth-first before pausing
    decide_limits   None (default node allowance), a dict of Limits kwargs, a Limits template
                    or a zero-argument callable returning a fresh Limits; the remaining cap is
                    always applied as a deadline
    on_incumbent    callback(program, U) on every strictly better relaxed program
    initial_U       length of a relaxed program known to exist (not returned); only programs
                    strictly shorter are searched for, and L may reach initial_U
    forced          forced target writes (U8); ignored when canonical is on
    max_queue       stop (capped, cap_reason=memory) when the heap holds this many states;
                    None = no limit
    """
    eng = _Engine(starts, targets, limit, cap_s=cap_s, dominance=dominance, canonical=canonical,
                  R=R, lb=lb, completion=completion, completion_share=completion_share,
                  dive=dive, decide_limits=decide_limits, on_incumbent=on_incumbent,
                  initial_U=initial_U, forced=forced, max_queue=max_queue)
    return eng.run()
