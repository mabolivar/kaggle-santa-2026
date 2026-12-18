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
    """cands: value -> recipe; extra: retained off-menu actions. Returns (values list, feature matrix)."""
    if extra:
        cands = dict(cands)
        for v, r in extra.items():
            cands.setdefault(v, r)
    vals = list(cands)
    live = s.live
    rem = s.rem
    lim = s.limit
    LB = math.log2(lim + 1)
    rk = _reach_keys(live, rem, lim)
    n = len(vals)
    X = np.zeros((n, len(ARITH_FEAT)))
    if n == 0:
        return vals, X
    lv = np.array([math.log2(v) for v in vals])
    X[:, 0] = [1.0 if v in rem else 0.0 for v in vals]
    X[:, 1] = [0.0 if v in s.seen else 1.0 for v in vals]       # not a goal already seen (live values are off-menu)
    X[:, 2] = np.log2(1 + np.array([rk.get(v, 0) + (2 * v in rem) + (v * v in rem) for v in vals], dtype=float))
    if rem:
        rl = np.array([math.log2(t) for t in rem])
        ll = np.array([math.log2(x) for x in live])
        dt = np.min(np.abs(rl[:, None] - ll[None, :]), axis=1) if len(ll) else np.full(len(rl), 1e9)
        D = np.abs(lv[:, None] - rl[None, :])
        X[:, 3] = np.log2(1 + (D < dt[None, :]).sum(1))
        X[:, 6] = D.min(1) / LB
    X[:, 4] = lv / LB
    ops = [cands[v] for v in vals]
    X[:, 5] = [math.log2(max(a, b)) / LB for _, a, b in ops]
    for k, (op, a, b) in enumerate(ops):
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


# ----------------------------------------------------------------------------------------- candidates
FEAT = ARITH_FEAT + DEST_FEAT
BINARY = {"hit", "novel", "op_add", "op_mul", "op_sub", "op_div", "op_sq", "empty", "dup", "ovw", "ovw_operand",
          "ovw_seen"}
CONT = np.array([f not in BINARY for f in FEAT])
DEST_SHORT = 4


def dest_shortlist(s: State):
    """Destination rule. If an empty register exists, only the canonical lowest empty: it weakly dominates
    every overwrite (the overwritten register can serve as the empty one later, so any continuation of
    the overwrite state is available from the empty-write state at equal length). Otherwise the
    canonical duplicate copy (dominates any unique overwrite likewise) if one exists, else the
    DEST_SHORT unique values with the lowest (one-step target reach, bits, value): a deterministic
    state-only shortlist; an expert destination outside it is retained and logged as a menu miss."""
    dcs = dest_classes(s)
    if ("E",) in dcs:
        return [("E",)]
    if ("D",) in dcs:
        return [("D",)]
    rk = _reach_keys(s.live, s.rem, s.limit)
    ov = sorted((d for d in dcs if d[0] == "O"), key=lambda d: (rk.get(d[1], 0), d[1].bit_length(), d[1]))
    return ov[:DEST_SHORT]


OBS_FIELDS = ("regs", "rem", "seen", "limit")    # feature allowlist: the physical observation only


def observation(s: State) -> State:
    """Strip everything but the physical observation (ordered registers incl. empties, remaining targets,
    goals seen, limit). Prefix, cost, values-ever-held, and any certificate / proof field (optimal
    remaining, boundary position, expert result) never reach the features."""
    return State(s.regs, s.rem, s.seen, frozenset(), s.limit, ())


def candidates(s: State, extra=()):
    """Legal candidate writes (value, recipe, dest class) and their feature matrix (arith | dest).
    extra: (value, recipe, dest class) actions to retain if the menu misses them. Returns
    (cands, X, n_unassisted) where cands[:n_unassisted] is the unassisted menu."""
    s = observation(s)
    menu = arith_menu(s)
    dsh = dest_shortlist(s)
    cands = [(v, menu[v], d) for v in menu for d in dsh]
    n0 = len(cands)
    have = {(c[0], c[2]) for c in cands}
    for v, rec, d in extra:
        if (v, d) not in have:
            cands.append((v, rec, d))
            have.add((v, d))
    if not cands:
        return cands, np.zeros((0, len(FEAT))), 0
    vrec = {}
    for v, rec, _ in cands:
        vrec.setdefault(v, rec)
    vals, XA = arith_features(s, vrec)
    vi = {v: i for i, v in enumerate(vals)}
    X = np.zeros((len(cands), len(FEAT)))
    X[:, :len(ARITH_FEAT)] = XA[[vi[c[0]] for c in cands]]
    nA = len(ARITH_FEAT)
    base = {}
    for d in {c[2] for c in cands}:
        base[d] = dest_features(s, [d], ("+", 0, 0))[0]
    iop = nA + DEST_FEAT.index("ovw_operand")
    for k, (v, rec, d) in enumerate(cands):
        X[k, nA:] = base[d]
        if d[0] == "O" and d[1] in (rec[1], rec[2]):
            X[k, iop] = 1.0
    return cands, X, n0


# ----------------------------------------------------------------------------------------- MLP policy
SEED = 20261218


class MLP:
    """Shared scorer: features -> 64 ReLU -> 32 ReLU -> 1 scalar per candidate write; masked softmax
    across the candidates of a state; greedy deterministic inference. Plain numpy (no torch offline)."""

    def __init__(self, nin=len(FEAT), seed=SEED):
        rng = np.random.default_rng(seed)
        self.p = dict(W1=rng.normal(0, math.sqrt(2 / nin), (nin, 64)), b1=np.zeros(64),
                      W2=rng.normal(0, math.sqrt(2 / 64), (64, 32)), b2=np.zeros(32),
                      W3=rng.normal(0, math.sqrt(1 / 32), (32, 1)), b3=np.zeros(1))
        self.mu = np.zeros(nin)
        self.sd = np.ones(nin)

    def norm(self, X):
        Z = X.copy()
        Z[:, CONT] = (X[:, CONT] - self.mu[CONT]) / self.sd[CONT]
        return Z

    def forward(self, X, keep=False):
        p = self.p
        Z = self.norm(X)
        H1 = np.maximum(Z @ p["W1"] + p["b1"], 0)
        H2 = np.maximum(H1 @ p["W2"] + p["b2"], 0)
        sc = (H2 @ p["W3"] + p["b3"])[:, 0]
        return (sc, (Z, H1, H2)) if keep else sc

    def backward(self, cache, g):
        p = self.p
        Z, H1, H2 = cache
        gr = {}
        gr["W3"] = H2.T @ g[:, None]
        gr["b3"] = np.array([g.sum()])
        d2 = (g[:, None] @ p["W3"].T) * (H2 > 0)
        gr["W2"] = H1.T @ d2
        gr["b2"] = d2.sum(0)
        d1 = (d2 @ p["W2"].T) * (H1 > 0)
        gr["W1"] = Z.T @ d1
        gr["b1"] = d1.sum(0)
        return gr

    def to_json(self):
        return dict(arch="mlp 64-32 relu, masked softmax", feat=FEAT, cont=CONT.tolist(), mu=self.mu.tolist(),
                    sd=self.sd.tolist(), **{k: v.tolist() for k, v in self.p.items()})

    @staticmethod
    def from_json(d):
        m = MLP()
        m.mu, m.sd = np.array(d["mu"]), np.array(d["sd"])
        m.p = {k: np.array(d[k]) for k in ("W1", "b1", "W2", "b2", "W3", "b3")}
        return m


def propose(net: MLP, s: State):
    """Greedy proposal: (instruction, value, recipe, dest class, menu size). Ties -> first candidate in
    canonical order (value insertion order of the menu, then destination shortlist order)."""
    cands, X, _ = candidates(s)
    if not cands:
        return None
    sc = net.forward(X)
    k = int(np.argmax(np.round(sc, 9)))
    v, rec, d = cands[k]
    return make_ins(s, rec, d), v, rec, d, len(cands)


def fit_mlp(groups, scaling=None, epochs=10, batch=32, lr=1e-3, wd=1e-4, pair_w=0.1, seed=SEED,
            n_updates=None):
    """groups: list of dict(parent, state, pos=[(v,dc)], neg=[(v,dc)], extra=[(v,rec,dc)]).
    Loss per state: -log sum_{optimal} softmax; + pair_w * mean logistic over proven strict pairs
    (optimal a, certified-worse b) in the batch (zero if none). AdamW; batches of 32 states sampled
    parent-uniformly; epochs * ceil(N/32) updates unless n_updates is given. Fresh init each fit."""
    net = MLP(seed=seed)
    rng = np.random.default_rng(seed)
    data = []
    for g in groups:
        cands, X, _ = candidates(g["state"], g.get("extra", ()))
        ix = {(c[0], c[2]): i for i, c in enumerate(cands)}
        P = sorted({ix[a] for a in g["pos"] if a in ix})
        N = sorted({ix[b] for b in g["neg"] if b in ix} - set(P))
        if P:
            data.append((g["parent"], X.astype(np.float32) if len(X) <= 4000 else None, g, P, N))
    if not data:
        return net, dict(states=0, updates=0)
    if scaling is None:
        A = np.vstack([d[1] if d[1] is not None else candidates(d[2]["state"], d[2].get("extra", ()))[1]
                       for d in data])
        mu, sd = A.mean(0), A.std(0)
        sd[sd < 1e-9] = 1.0
    else:
        mu, sd = scaling
    net.mu, net.sd = mu, sd
    by_parent = {}
    for i, d in enumerate(data):
        by_parent.setdefault(d[0], []).append(i)
    parents = sorted(by_parent)
    steps = n_updates if n_updates is not None else epochs * math.ceil(len(data) / batch)
    m = {k: np.zeros_like(v) for k, v in net.p.items()}
    v2 = {k: np.zeros_like(v) for k, v in net.p.items()}
    b1, b2, eps = 0.9, 0.999, 1e-8
    tot = 0.0
    for t in range(1, steps + 1):
        idx = [by_parent[parents[rng.integers(len(parents))]] for _ in range(batch)]
        idx = [ix_[rng.integers(len(ix_))] for ix_ in idx]
        grads = {k: np.zeros_like(v) for k, v in net.p.items()}
        npairs = sum(len(data[i][3]) * len(data[i][4]) for i in idx)
        lsum = 0.0
        for i in idx:
            _, X, g, P, N = data[i]
            if X is None:
                X = candidates(g["state"], g.get("extra", ()))[1]
            sc, cache = net.forward(X, keep=True)
            z = sc - sc.max()
            e = np.exp(z)
            pr = e / e.sum()
            pp = pr[P].sum()
            gs = pr.copy()
            gs[P] -= pr[P] / max(pp, 1e-300)
            lsum += -math.log(max(pp, 1e-300))
            if N and npairs:
                for a in P:
                    dlt = sc[a] - sc[N]
                    sg = 1 / (1 + np.exp(np.clip(dlt, -50, 50)))
                    lsum += pair_w * float(np.sum(np.log1p(np.exp(-np.clip(dlt, -50, 50))))) / npairs * batch
                    gs[a] -= pair_w * sg.sum() / npairs * batch
                    gs[N] += pair_w * sg / npairs * batch
            gr = net.backward(cache, gs / batch)
            for k in grads:
                grads[k] += gr[k]
        tot = lsum / batch
        for k in net.p:
            m[k] = b1 * m[k] + (1 - b1) * grads[k]
            v2[k] = b2 * v2[k] + (1 - b2) * grads[k] ** 2
            mh = m[k] / (1 - b1 ** t)
            vh = v2[k] / (1 - b2 ** t)
            net.p[k] -= lr * (mh / (np.sqrt(vh) + eps) + wd * net.p[k])
    return net, dict(states=len(data), parents=len(parents), updates=steps, last_batch_loss=round(tot, 4),
                     pairs=sum(len(d[3]) * len(d[4]) for d in data))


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
    if cache is not None and res.exact:
        cache[s.key()] = res          # only exact results: they do not depend on kmax or the cap
    return res


def cache_suffix(p: Puzzle, s: State, suffix, cache, basis):
    """Every state along an optimal suffix is exact with the remaining length (cache exact states only)."""
    T = frozenset(p.targets)
    m = len(suffix)
    for t, ins in enumerate(suffix):
        if s.key() not in cache:
            cache[s.key()] = Residual(m - t, m - t, True, list(suffix[t:]), basis, 0.0, -1, "suffix_of_exact")
        s = apply_ins(s, ins, T)
    if s.key() not in cache:
        cache[s.key()] = Residual(0, 0, True, [], "done", 0.0, -1, "done")
    return s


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
