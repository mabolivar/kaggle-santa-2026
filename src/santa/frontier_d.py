"""Lane D (frontier-dagger-v1): one-write-per-decision harness, exact residual labels, pairwise ranker.

Owner comment 7838862482 section D, recovery design 7838745938. Practice development only.

State      full ordered register tuple (None = empty), remaining (unseen) targets, goals seen (even if
           overwritten), values ever held, limit, prefix (instructions), cost = len(prefix).
           Mirrors verify.check_program exactly: remaining = targets - starts - every value produced.
Action     factored: arithmetic choice (result value v, canonical recipe with canonical commutative
           operands = lowest registers holding them) x destination class
           ('E' canonical lowest empty register, 'D' canonical duplicate copy, ('O', value) the unique
           register of a live value). Results already live are not on the menu (a no-op write never
           helps); an expert action off the menu is retained and counted as a coverage miss.
Residual   from the live values and the remaining targets only (no initial-state certificate is reused
           after a deviation): L = n + relaxed exact helper lower bound (helper_pulse.decide on
           Query(live, rem, rem)), U = feasible prefix-preserving suffix (relaxed witness scheduled
           onto the actual registers, verified by check_program on prefix + suffix). exact iff U == L.
Labels     state s with r(s) known exactly or bounds (Ls, Us); successor s_a: tie-optimal iff
           1 + U(s_a) == L(s); certified worse iff 1 + L(s_a) > U(s) (strict pair needs another
           action with 1 + U < 1 + L(s_a)); otherwise masked (never a negative).
No hindsight features: features use only the state (live values, remaining targets, limit, R).
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from .io import Puzzle
from .verify import check_program

OPS = ("+", "*", "-", "/")


def program_sha(prog) -> str:
    return hashlib.sha256(json.dumps([list(i) for i in prog], separators=(",", ":")).encode()).hexdigest()


# ----------------------------------------------------------------------------------------- state
@dataclass(frozen=True)
class State:
    regs: tuple
    rem: frozenset
    seen: frozenset
    ever: frozenset
    limit: int
    prefix: tuple = ()

    @property
    def cost(self) -> int:
        return len(self.prefix)

    @property
    def live(self) -> frozenset:
        return frozenset(v for v in self.regs if v is not None)

    @property
    def done(self) -> bool:
        return not self.rem

    def key(self):
        """Exact-state cache key: full ordered registers + remaining targets + limit."""
        return (self.regs, self.rem, self.limit)

    def log(self) -> dict:
        return dict(regs=list(self.regs), rem=sorted(self.rem), seen=sorted(self.seen), limit=self.limit,
                    prefix=[list(i) for i in self.prefix], cost=self.cost)


def initial_state(p: Puzzle) -> State:
    regs = [None] * p.registers
    for k, v in enumerate(p.starting_values):
        regs[k] = v
    T = frozenset(p.targets)
    S = frozenset(p.starting_values)
    return State(tuple(regs), T - S, T & S, S, p.value_limit, ())


def apply_ins(s: State, ins, targets: frozenset) -> State:
    op, i, j, d = ins
    a, b = s.regs[i], s.regs[j]
    if a is None or b is None:
        raise ValueError("undefined source")
    v = _ev(op, a, b)
    if v is None or v <= 0 or v > s.limit:
        raise ValueError(f"illegal result {op} {a} {b}")
    regs = list(s.regs)
    regs[d] = v
    hit = frozenset((v,)) & targets
    return State(tuple(regs), s.rem - {v}, s.seen | hit, s.ever | {v}, s.limit, s.prefix + (tuple(ins),))


def _ev(op, a, b):
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op == "*":
        return a * b
    if op == "/":
        return a // b if b and a % b == 0 else None
    return None


# ----------------------------------------------------------------------------------------- menu
def first_reg(regs) -> dict:
    out = {}
    for k, v in enumerate(regs):
        if v is not None and v not in out:
            out[v] = k
    return out


def arith_menu(s: State) -> dict:
    """result value -> canonical recipe (op, a, b) over live values; results already live dropped."""
    V = sorted(s.live)
    lim = s.limit
    live = set(V)
    out = {}
    n = len(V)
    for x in range(n):
        a = V[x]
        for y in range(x, n):
            b = V[y]
            for op, v in (("+", a + b), ("*", a * b), ("-", b - a), ("/", b // a if b % a == 0 else 0)):
                if 1 <= v <= lim and v not in live and v not in out:
                    out[v] = (op, a, b) if op in "+*" else (op, b, a)
    return out


def dest_classes(s: State):
    """Canonical destinations: ('E',) lowest empty, ('D',) lowest duplicate copy, ('O', v) unique reg."""
    out = []
    cnt = {}
    for v in s.regs:
        if v is not None:
            cnt[v] = cnt.get(v, 0) + 1
    if any(v is None for v in s.regs):
        out.append(("E",))
    if any(c > 1 for c in cnt.values()):
        out.append(("D",))
    for v in sorted(cnt):
        if cnt[v] == 1:
            out.append(("O", v))
    return out


def dest_reg(s: State, dc) -> int:
    if dc[0] == "E":
        return s.regs.index(None)
    if dc[0] == "D":
        seen = set()
        for k, v in enumerate(s.regs):
            if v is not None:
                if v in seen:
                    return k
                seen.add(v)
        raise ValueError("no duplicate")
    return s.regs.index(dc[1])


def dest_class_of(s: State, d: int):
    v = s.regs[d]
    if v is None:
        return ("E",)
    return ("D",) if s.regs.count(v) > 1 else ("O", v)


def make_ins(s: State, recipe, dc):
    op, a, b = recipe
    fr = first_reg(s.regs)
    return (op, fr[a], fr[b], dest_reg(s, dc))


def classify_ins(s: State, ins):
    """(value, recipe, dest class) of a legal instruction at s."""
    op, i, j, d = ins
    a, b = s.regs[i], s.regs[j]
    v = _ev(op, a, b)
    rec = (op, min(a, b), max(a, b)) if op in "+*" else (op, a, b)
    return v, rec, dest_class_of(s, d)


def canonicalize(p: Puzzle, prog):
    """Re-express a legal program with canonical operands and destinations. Returns the program and its
    states; the caller re-verifies the length with check_program."""
    T = frozenset(p.targets)
    s = initial_state(p)
    states, out = [s], []
    for ins in prog:
        v, rec, dc = classify_ins(s, ins)
        ci = make_ins(s, rec, dc)
        s = apply_ins(s, ci, T)
        out.append(ci)
        states.append(s)
    return out, states


# ----------------------------------------------------------------------------------------- features
ARITH_FEAT = ("hit", "novel", "reach", "reuse", "bits_v", "bits_op", "close", "op_add", "op_mul", "op_sub",
              "op_div", "op_sq")
DEST_FEAT = ("empty", "dup", "ovw", "press_ovw", "ovw_reach", "ovw_bits", "ovw_operand", "ovw_seen")


def _reach_keys(live, rem, lim):
    """Counter over values c such that some remaining target is one step from c with a live operand."""
    from collections import Counter
    c = Counter()
    for t in rem:
        for x in live:
            if t > x:
                c[t - x] += 1
            if x > t:
                c[x - t] += 1
            if t + x <= lim:
                c[t + x] += 1
            if x >= 2 and t % x == 0:
                c[t // x] += 1
            if t * x <= lim:
                c[t * x] += 1
            if t >= 2 and x % t == 0:
                c[x // t] += 1
    return c


def arith_features(s: State, cands: dict, extra=None):
    """cands: value -> recipe. Returns (values list, feature matrix)."""
    vals = list(cands)
    if extra:
        for v, r in extra.items():
            if v not in cands:
                vals.append(v)
                cands = dict(cands)
                cands[v] = r
    live = s.live
    rem = s.rem
    lim = s.limit
    LB = math.log2(lim + 1)
    rk = _reach_keys(live, rem, lim)
    rl = np.array(sorted(math.log2(t) for t in rem)) if rem else np.zeros(0)
    ll = np.array(sorted(math.log2(x) for x in live))
    if len(rl):
        dt = np.min(np.abs(rl[:, None] - ll[None, :]), axis=1) if len(ll) else np.full(len(rl), 1e9)
    X = np.zeros((len(vals), len(ARITH_FEAT)))
    for k, v in enumerate(vals):
        op, a, b = cands[v]
        lv = math.log2(v)
        X[k, 0] = 1.0 if v in rem else 0.0
        X[k, 1] = 0.0 if v in s.ever else 1.0
        cnt = rk.get(v, 0)
        # self-pairs v+v, v*v hitting a target
        cnt += (2 * v in rem) + (v * v in rem)
        X[k, 2] = math.log2(1 + cnt)
        if len(rl):
            d = np.abs(rl - lv)
            X[k, 3] = math.log2(1 + int(np.sum(d < dt)))
            X[k, 6] = float(np.min(d)) / LB
        X[k, 4] = lv / LB
        X[k, 5] = math.log2(max(a, b)) / LB
        X[k, 7 + OPS.index(op)] = 1.0
        X[k, 11] = 1.0 if a == b else 0.0
    return vals, X


def dest_features(s: State, dcs, recipe):
    op, a, b = recipe
    R = len(s.regs)
    press = sum(v is not None for v in s.regs) / R
    rk = None
    X = np.zeros((len(dcs), len(DEST_FEAT)))
    LB = math.log2(s.limit + 1)
    for k, dc in enumerate(dcs):
        if dc[0] == "E":
            X[k, 0] = 1
        elif dc[0] == "D":
            X[k, 1] = 1
        else:
            v = dc[1]
            if rk is None:
                rk = _reach_keys(s.live, s.rem, s.limit)
            X[k, 2] = 1
            X[k, 3] = press
            X[k, 4] = math.log2(1 + rk.get(v, 0))
            X[k, 5] = math.log2(v) / LB
            X[k, 6] = 1.0 if v in (a, b) else 0.0
            X[k, 7] = 1.0 if v in s.seen else 0.0
    return X


# ----------------------------------------------------------------------------------------- ranker
@dataclass
class Ranker:
    wa: np.ndarray
    wd: np.ndarray
    mu_a: np.ndarray
    sd_a: np.ndarray
    mu_d: np.ndarray
    sd_d: np.ndarray

    @staticmethod
    def default():
        na, nd = len(ARITH_FEAT), len(DEST_FEAT)
        wa = np.zeros(na)
        wa[0] = 1.0
        wd = np.zeros(nd)
        wd[0] = 1.0
        return Ranker(wa, wd, np.zeros(na), np.ones(na), np.zeros(nd), np.ones(nd))

    def score_a(self, X):
        return ((X - self.mu_a) / self.sd_a) @ self.wa

    def score_d(self, X):
        return ((X - self.mu_d) / self.sd_d) @ self.wd

    def to_json(self):
        return {k: getattr(self, k).tolist() for k in ("wa", "wd", "mu_a", "sd_a", "mu_d", "sd_d")} | dict(
            arith_feat=ARITH_FEAT, dest_feat=DEST_FEAT)

    @staticmethod
    def from_json(d):
        return Ranker(*(np.array(d[k], dtype=float) for k in ("wa", "wd", "mu_a", "sd_a", "mu_d", "sd_d")))


def propose(r: Ranker, s: State):
    """Learner proposal at s: (instruction, value, recipe, dest class, menu size). Deterministic ties:
    highest score, then smallest value; destination highest score, then canonical order."""
    menu = arith_menu(s)
    if not menu:
        return None
    vals, X = arith_features(s, menu)
    sc = r.score_a(X)
    k = min(range(len(vals)), key=lambda i: (-round(float(sc[i]), 12), vals[i]))
    v = vals[k]
    rec = menu[v]
    dcs = dest_classes(s)
    # never overwrite an operand-free... any class is legal; the ranker decides
    D = dest_features(s, dcs, rec)
    sd = r.score_d(D)
    j = min(range(len(dcs)), key=lambda i: (-round(float(sd[i]), 12), i))
    return make_ins(s, rec, dcs[j]), v, rec, dcs[j], len(vals)


def fit_ranker(groups_a, groups_d, l2=1e-2, iters=300, lr=0.5, scaling=None):
    """Pairwise logistic loss. groups_a: list of (X, pos_idx list, neg_idx list) per state; only
    (pos, certified-neg) pairs enter the loss (unknown alternatives masked; tied positives not
    contrasted). scaling: frozen (mu_a, sd_a, mu_d, sd_d) from training rows, computed here if None."""
    na, nd = len(ARITH_FEAT), len(DEST_FEAT)

    def stats(groups, n):
        rows = [g[0] for g in groups if len(g[0])]
        if not rows:
            return np.zeros(n), np.ones(n)
        A = np.vstack(rows)
        sd = A.std(0)
        sd[sd < 1e-9] = 1.0
        return A.mean(0), sd

    if scaling is None:
        mu_a, sd_a = stats(groups_a, na)
        mu_d, sd_d = stats(groups_d, nd)
    else:
        mu_a, sd_a, mu_d, sd_d = scaling

    def diffs(groups, mu, sd):
        D = []
        for X, P, N in groups:
            Z = (X - mu) / sd
            for p in P:
                for q in N:
                    D.append(Z[p] - Z[q])
        return np.array(D) if D else np.zeros((0, len(mu)))

    def solve(D, n, w0):
        w = w0.copy()
        if len(D) == 0:
            return w
        for _ in range(iters):
            m = D @ w
            g = -(D * (1 / (1 + np.exp(np.clip(m, -50, 50))))[:, None]).mean(0) + l2 * w
            w -= lr * g
        return w

    base = Ranker.default()
    Da = diffs(groups_a, mu_a, sd_a)
    Dd = diffs(groups_d, mu_d, sd_d)
    wa = solve(Da, na, np.zeros(na))
    wd = solve(Dd, nd, np.zeros(nd)) if len(Dd) else base.wd * 0 + np.eye(nd)[0]
    return Ranker(wa, wd, mu_a, sd_a, mu_d, sd_d), dict(pairs_a=len(Da), pairs_d=len(Dd))


# ----------------------------------------------------------------------------------------- scheduling
def schedule_suffix(s: State, recipes, targets: frozenset):
    """Physical prefix-preserving suffix for relaxed recipes (dependency order) from state s: operands
    from the lowest register holding them, destination = lowest empty, else evict the live value with
    no later use (then furthest next use is NOT allowed: a needed value is never evicted). Returns the
    instruction list or None when no dead register is available."""
    regs = list(s.regs)
    uses = {}
    for k, r in enumerate(recipes):
        for x in (r[1], r[2]):
            uses.setdefault(x, []).append(k)
    out = []
    cur = State(tuple(regs), s.rem, s.seen, s.ever, s.limit, s.prefix)
    for k, r in enumerate(recipes):
        op, x, y, z = r
        if z in cur.live:
            continue
        fr = first_reg(cur.regs)
        if x not in fr or y not in fr:
            return None
        if None in cur.regs:
            d = cur.regs.index(None)
        else:
            d = None
            cnt = {}
            for v in cur.regs:
                cnt[v] = cnt.get(v, 0) + 1
            for idx, v in enumerate(cur.regs):
                # a duplicate copy, or a value with no use after this instruction (operands are read
                # before the write, so an operand of instruction k may be its destination)
                if cnt[v] > 1 or not any(u > k for u in uses.get(v, [])):
                    d = idx
                    break
            if d is None:
                return None
        ins = (op, fr[x], fr[y], d)
        cur = apply_ins(cur, ins, targets)
        out.append(ins)
    return out


# ----------------------------------------------------------------------------------------- residual
@dataclass
class Residual:
    L: int
    U: Optional[int]
    exact: bool
    suffix: Optional[list]
    basis: str
    cpu_s: float
    exhausted: int
    stop: str
    checkpoints: dict = field(default_factory=dict)

    def to_json(self):
        return dict(L=self.L, U=self.U, exact=self.exact, suffix=self.suffix, basis=self.basis,
                    cpu_s=round(self.cpu_s, 4), exhausted=self.exhausted, stop=self.stop,
                    checkpoints=self.checkpoints)


class CpuLim:
    """helper_pulse Limits with a process-CPU cap and checkpoint snapshots."""

    def __init__(self, cap, checkpoints=(5.0, 30.0)):
        from .pulse_types import Limits
        self.inner = Limits()
        self.cap = cap
        self.c0 = time.process_time()
        self.cps = list(checkpoints)
        self.snap = {}
        self.state = {}

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def _poll(self):
        from .pulse_types import BudgetExceeded
        c = time.process_time() - self.c0
        while self.cps and c >= self.cps[0]:
            self.snap[str(self.cps.pop(0))] = dict(cpu_s=round(c, 3), exhausted=self.state.get("ex", -1))
        if c >= self.cap:
            raise BudgetExceeded("cpu_cap")

    def tick(self, n=1):
        self.inner.nodes += n
        if self.inner.nodes % 64 < n:
            self._poll()

    def check(self):
        self._poll()


def residual(p: Puzzle, s: State, cap=120.0, kmax=40, cache=None) -> Residual:
    """Exact-or-bounded residual from the exact state s (live values + remaining targets)."""
    from .arithmetic import close
    from .helper_pulse import _Found, _Search
    from .pulse_types import BudgetExceeded, Query
    if cache is not None and s.key() in cache:
        return cache[s.key()]
    c0 = time.process_time()
    T = frozenset(p.targets)
    if s.done:
        res = Residual(0, 0, True, [], "done", 0.0, -1, "done")
        if cache is not None:
            cache[s.key()] = res
        return res
    n = len(s.rem)
    q = Query(s.live, s.rem, s.rem, s.limit)
    lim = CpuLim(cap)
    sr = _Search(q, lim, None, {}, True)
    ex, recs, stop = -1, None, "exhausted_kmax"
    try:
        A, pre = close(q.starts, q.free, q.limit)
        for b in range(0, kmax + 1):
            sr.visit(A, b)
            ex = b
            lim.state["ex"] = ex
    except _Found as f:
        recs = tuple(pre) + tuple(f.recipes)
        stop = "relaxed_found"
    except BudgetExceeded as e:
        stop = str(e)
    except MemoryError:
        stop = "memory"
    L = n + ex + 1
    U, suf, basis = None, None, "relaxed_lb"
    if recs is not None:
        h = sum(1 for r in recs if r.result not in q.free)
        if ex == h - 1:
            L = n + h
        suf = schedule_suffix(s, recs, T)
        if suf is not None:
            full = list(s.prefix) + list(suf)
            check_program(p, full)
            # replay must also leave no target unseen: check_program raises otherwise
            U = len(suf)
            basis = "relaxed_pulse_L+scheduled_replay_U"
    if U is not None and U < L:
        raise RuntimeError("U < L: unsound")
    res = Residual(L, U, U is not None and U == L, suf, basis, time.process_time() - c0, ex, stop, lim.snap)
    if cache is not None:
        cache[s.key()] = res
    return res


# ----------------------------------------------------------------------------------------- physical BFS
def physical_bfs(starts, regs_n, targets, limit, max_depth=8):
    """Independent physical BFS (own arithmetic, own state model): a state is the sorted multiset of
    register contents (None counted) and the remaining targets; every ordered register pair, every op,
    every destination register (overwrites included). Returns the minimum number of writes or None."""
    T = frozenset(targets)
    r0 = list(starts) + [None] * (regs_n - len(starts))
    key0 = (tuple(sorted(r0, key=lambda x: (x is None, x or 0))), T - frozenset(starts))
    if not key0[1]:
        return 0
    seen = {key0}
    fr = deque([(key0, 0)])
    while fr:
        (regs, rem), dpt = fr.popleft()
        if dpt >= max_depth:
            continue
        for i in range(regs_n):
            a = regs[i]
            if a is None:
                continue
            for j in range(regs_n):
                b = regs[j]
                if b is None:
                    continue
                for op in "+-*/":
                    if op == "+":
                        v = a + b
                    elif op == "-":
                        v = a - b
                    elif op == "*":
                        v = a * b
                    else:
                        if b == 0 or a % b:
                            continue
                        v = a // b
                    if v < 1 or v > limit:
                        continue
                    nrem = rem - {v}
                    if not nrem:
                        return dpt + 1
                    for d in range(regs_n):
                        nr = list(regs)
                        nr[d] = v
                        k = (tuple(sorted(nr, key=lambda x: (x is None, x or 0))), nrem)
                        if k not in seen:
                            seen.add(k)
                            fr.append((k, dpt + 1))
    return None


def coin(parent: str, rnd: int, step: int, beta: float) -> bool:
    """Deterministic expert-execution coin."""
    h = hashlib.sha256(f"{parent}|{rnd}|{step}".encode()).digest()
    return int.from_bytes(h[:8], "big") / 2**64 < beta
