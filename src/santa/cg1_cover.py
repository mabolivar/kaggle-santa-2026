"""CG-1 local physical cover with hub-guided joint proposals (practice screen only).

Owner comments 7872764699 (hybrid design), 7873188429 (directive), 7874255718 (11-ID amendment).

Window. A contiguous slice prog[s:e] of a valid parent program, 4..20 writes, with 4..10
obligations:
  slot (r, v)  register r is written in the window, read by the suffix before being rewritten,
               and its value at e differs from its value at s: v must be in r at the block end
               (exact changed live-out slot);
  hit t        target t whose every production in the parent lies inside the window (a
               transient hit, counted once).
Registers: L = slot registers; P (protected inputs) = defined registers outside L whose start
value is read in the window before being written or read by the suffix; X (scratch) = the rest.
A block reads only P values or its own writes, writes only X and its own slots, assumes X and
slots undefined at its start, and leaves every P register untouched. Blocks therefore
concatenate in any order, and the state of every live register at e is unchanged, so disjoint
windows are independent.

Master (per window). min H z + sum_p c_p x_p  s.t. z + sum_p a_ip x_p >= 1 for every obligation
i, z, x >= 0 (H = original window length, z = keep the window). Dual prices pi_i >= 0,
sum_i pi_i <= H, sum_i a_ip pi_i <= c_p; reduced cost of a block = writes - sum of covered pi.

Witnesses. (1) Incumbent cones: for every mask, the window's own writes needed by that mask
(shared writes counted once). (2) Pulse blocks: the exact U2 forward oracle
`helper_pulse.decide` (<= 2 paid helpers, CALL_S deadline per call) produces the mask's values
from the P values; slot values already present in P are copied with v*1 when 1 is in P.
Every witness is register-allocated inside X + its slots and simulated against a state where
X and L are undefined; failures are discarded (e.g. 98 destroying 100 with one scratch).

Generation order, identical in both arms up to the priced phase: singletons, then up to
N_PROPOSALS hub proposals (window values with fan-out >= 2 inside the window, and values the
window writes more than once: the mask of obligations whose incumbent cone contains them;
evaluated whatever their reduced cost), then the priced phase: the unevaluated mask with
|mask| >= 2 maximising sum pi - |mask| (|mask| = lower bound on its writes), ties by larger
mask then smaller integer, until BUDGET oracle calls or no mask can price negatively.
  fixed     pi_i = H / n for every obligation (uniform rewards)
  adaptive  pi = duals of the master LP over every witness found so far (HiGHS), re-solved
            after every oracle call.
Recovery: exact cover DP over all 2^n masks (superset closure + submask partition), keep the
window unless strictly shorter (ties keep the original interval). Every feasible witness is
archived, including nonnegative reduced costs.
"""
from __future__ import annotations

import time

from .helper_pulse import decide
from .io import Puzzle
from .pulse_types import FEASIBLE, Limits, Query
from .verify import check_program

OPS = {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b,
       "/": lambda a, b: a // b}

MIN_OBL, MAX_OBL = 4, 10
MIN_LEN, MAX_LEN = 4, 20
BUDGET = 40          # oracle calls per window, both arms
K_HELPERS = 2
CALL_S = 0.05
N_PROPOSALS = 8
EPS = 1e-9


def _states(p: Puzzle, prog):
    regs = [None] * p.registers
    for k, v in enumerate(p.starting_values):
        regs[k] = v
    out = [tuple(regs)]
    for op, i, j, d in prog:
        regs[d] = OPS[op](regs[i], regs[j])
        out.append(tuple(regs))
    return out


def _live(prog, nreg):
    """live[e] = registers read by prog[e:] before being written."""
    live = [set() for _ in range(len(prog) + 1)]
    for e in range(len(prog) - 1, -1, -1):
        op, i, j, d = prog[e]
        s = set(live[e + 1])
        s.discard(d)
        s.add(i)
        s.add(j)
        live[e] = s
    return live


class Window:
    pass


def analyse(p: Puzzle, prog, states, live, prod, s, e):
    w = Window()
    w.s, w.e, w.H = s, e, e - s
    rs, re_ = states[s], states[e]
    W = {ins[3] for ins in prog[s:e]}
    rbw, wr = set(), set()
    for op, i, j, d in prog[s:e]:
        for r in (i, j):
            if r not in wr:
                rbw.add(r)
        wr.add(d)
    w.slots = [(r, re_[r]) for r in sorted(W & live[e]) if re_[r] != rs[r]]
    L = {r for r, _ in w.slots}
    starts = set(p.starting_values)
    w.hits = sorted(t for t in set(p.targets) - starts
                    if prod.get(t) and all(s <= k < e for k in prod[t]))
    w.P = [r for r in range(p.registers)
           if r not in L and rs[r] is not None and (r in rbw or r in live[e])]
    w.X = [r for r in range(p.registers) if r not in L and r not in w.P]
    w.L = L
    w.obl = [("slot", r, v) for r, v in w.slots] + [("hit", None, t) for t in w.hits]
    w.n = len(w.obl)
    w.vin = {}
    for r in w.P:
        w.vin.setdefault(rs[r], r)
    w.rs, w.re = rs, re_
    w.live_e = live[e]
    return w


def count_obl(p, prog, states, live, prod, s, e):
    W = {ins[3] for ins in prog[s:e]}
    n = sum(1 for r in W & live[e] if states[e][r] != states[s][r])
    starts = set(p.starting_values)
    n += sum(1 for t in set(p.targets) - starts
             if prod.get(t) and all(s <= k < e for k in prod[t]))
    return n


def tile(p: Puzzle, prog):
    """Frozen window rule: from s = 0, the longest e in [s+4, s+20] with 4..10 obligations;
    otherwise advance s by one. Windows are disjoint."""
    states = _states(p, prog)
    live = _live(prog, p.registers)
    prod = {}
    for k in range(len(prog)):
        prod.setdefault(states[k + 1][prog[k][3]], []).append(k)
    out, s, Ln = [], 0, len(prog)
    while s + MIN_LEN <= Ln:
        best = None
        for e in range(min(s + MAX_LEN, Ln), s + MIN_LEN - 1, -1):
            if MIN_OBL <= count_obl(p, prog, states, live, prod, s, e) <= MAX_OBL:
                best = e
                break
        if best is None:
            s += 1
            continue
        out.append(analyse(p, prog, states, live, prod, s, best))
        s = best
    return out, states


# ------------------------------------------------------------------ witnesses
def _cone(prog, states, w, mask):
    """Incumbent writes needed by the obligations in mask -> recipes (v, op, a, b) or None."""
    need = []
    for b in range(w.n):
        if mask >> b & 1:
            kind, r, v = w.obl[b]
            if kind == "slot":
                q = max(k for k in range(w.s, w.e) if prog[k][3] == r)
            else:
                q = next(k for k in range(w.s, w.e) if states[k + 1][prog[k][3]] == v)
            need.append(q)
    got, stack = set(), list(need)
    while stack:
        q = stack.pop()
        if q in got:
            continue
        got.add(q)
        op, i, j, d = prog[q]
        for r in (i, j):
            src = next((k for k in range(q - 1, w.s - 1, -1) if prog[k][3] == r), None)
            if src is None:
                if r not in w.P:
                    return None
            else:
                stack.append(src)
    out = []
    for q in sorted(got):
        op, i, j, d = prog[q]
        out.append((states[q + 1][d], op, states[q][i], states[q][j]))
    return out


def _alloc(w, recipes, mask):
    """Register-allocate recipes inside X + slots(mask). Returns instructions or None."""
    slot_of = {}
    for b in range(w.n):
        if mask >> b & 1 and w.obl[b][0] == "slot":
            _, r, v = w.obl[b]
            if v in slot_of:
                return None
            slot_of[v] = r
    T = len(recipes)
    producer = {}
    src_idx = []
    last = [None] * T
    for t, (v, op, a, b) in enumerate(recipes):
        ops = []
        for x in (a, b):
            if x in producer:
                ops.append(producer[x])
                last[producer[x]] = t
            elif x in w.vin:
                ops.append(None)
            else:
                return None
        src_idx.append(ops)
        producer[v] = t
    slot_def = {}
    for v, r in slot_of.items():
        if v not in producer:
            return None
        slot_def[r] = producer[v]
        last[producer[v]] = 10 ** 9
    for t in range(T):
        if last[t] is None:
            last[t] = t
    pool = list(w.X) + [r for r in slot_def]
    occ = {r: None for r in pool}
    reg_of = [None] * T
    ins = []
    for t, (v, op, a, b) in enumerate(recipes):
        regs = []
        for x, si in zip((a, b), src_idx[t]):
            regs.append(w.vin[x] if si is None else reg_of[si])
        if slot_of.get(v) is not None and slot_def[slot_of[v]] == t:
            cand = [slot_of[v]]
        else:
            cand = list(w.X) + [r for r in slot_def if slot_def[r] > t and last[t] <= slot_def[r]]
        dest = None
        for r in cand:
            o = occ[r]
            if o is None or last[o] <= t:
                dest = r
                break
        if dest is None:
            return None
        occ[dest] = t
        reg_of[t] = dest
        ins.append((op, regs[0], regs[1], dest))
    return ins


def _simulate(p, w, ins, mask):
    """Run the block from the window start with X and L undefined; check isolation."""
    regs = list(w.rs)
    for r in list(w.X) + list(w.L):
        regs[r] = None
    seen = set()
    lim = p.value_limit
    for op, i, j, d in ins:
        a, b = regs[i], regs[j]
        if a is None or b is None or d in w.P:
            return False
        if op == "/" and (b == 0 or a % b):
            return False
        v = OPS[op](a, b)
        if v <= 0 or v > lim:
            return False
        regs[d] = v
        seen.add(v)
    for b in range(w.n):
        if mask >> b & 1:
            kind, r, v = w.obl[b]
            if kind == "slot" and regs[r] != v:
                return False
            if kind == "hit" and v not in seen:
                return False
    return all(regs[r] == w.rs[r] for r in w.P)


def _oracle_block(p, w, mask, stats):
    goals, copies = set(), []
    for b in range(w.n):
        if mask >> b & 1:
            kind, r, v = w.obl[b]
            if kind == "slot" and v in w.vin:
                if 1 not in w.vin:
                    return None
                copies.append((v, "*", v, 1))
            else:
                goals.add(v)
    recipes = []
    if goals:
        q = Query(frozenset(w.vin), frozenset(goals), frozenset(goals), p.value_limit)
        d = decide(q, K_HELPERS, Limits(deadline=time.monotonic() + CALL_S))
        stats["oracle_calls"] += 1
        if d.status != FEASIBLE:
            stats["oracle_" + str(d.status)] = stats.get("oracle_" + str(d.status), 0) + 1
            return None
        recipes = [(x.result, x.op, x.left, x.right) for x in d.recipes]
    else:
        stats["oracle_calls"] += 1
    # a copy must not shadow a produced value: copies read the input register directly
    recipes = recipes + copies
    return recipes


# ------------------------------------------------------------------ master
def duals(wit, H, n):
    """Cover LP min H z + sum c x, z + sum a x >= 1. Returns (pi, value)."""
    import numpy as np
    from scipy.optimize import linprog
    masks = list(wit)
    c = [H] + [wit[m][0] for m in masks]
    A = np.zeros((n, len(c)))
    A[:, 0] = 1.0
    for k, m in enumerate(masks):
        for b in range(n):
            if m >> b & 1:
                A[b, k + 1] = 1.0
    res = linprog(c, A_ub=-A, b_ub=-np.ones(n), bounds=[(0, None)] * len(c), method="highs")
    pi = [max(0.0, -x) for x in res.ineqlin.marginals]
    return pi, res.fun


def cover_dp(wit, n):
    full = (1 << n) - 1
    INF = 10 ** 9
    best = [INF] * (full + 1)
    arg = [None] * (full + 1)
    for m, (c, ins) in wit.items():
        if c < best[m]:
            best[m], arg[m] = c, m
    for b in range(n):                      # superset closure: a block covers any submask
        for m in range(full + 1):
            if not m >> b & 1:
                sup = m | (1 << b)
                if best[sup] < best[m]:
                    best[m], arg[m] = best[sup], arg[sup]
    dp = [INF] * (full + 1)
    ch = [None] * (full + 1)
    dp[0] = 0
    for m in range(1, full + 1):
        low = m & -m                         # the block covering the lowest bit
        sub = m
        while sub:
            if sub & low and best[sub] < INF and dp[m ^ sub] + best[sub] < dp[m]:
                dp[m], ch[m] = dp[m ^ sub] + best[sub], sub
            sub = (sub - 1) & m
    pieces, m = [], full
    while m and ch[m] is not None:
        pieces.append(arg[ch[m]])
        m ^= ch[m]
    return dp[full], pieces


def _proposals(prog, states, w):
    """Hub proposals: obligations whose incumbent cone contains a window value with fan-out >= 2
    inside the window, or a value the window writes more than once."""
    vals = {}
    for k in range(w.s, w.e):
        vals.setdefault(states[k + 1][prog[k][3]], []).append(k)
    uses = {}
    for k in range(w.s, w.e):
        op, i, j, d = prog[k]
        for r in (i, j):
            src = next((q for q in range(k - 1, w.s - 1, -1) if prog[q][3] == r), None)
            if src is not None:
                uses.setdefault(src, set()).add(k)
    hubs = [v for v, ks in vals.items() if len(ks) > 1 or sum(len(uses.get(q, ())) for q in ks) >= 2]
    out = []
    for h in sorted(hubs):
        m = 0
        for b in range(w.n):
            cone = _cone(prog, states, w, 1 << b)
            if cone and any(x[0] == h for x in cone):
                m |= 1 << b
        if bin(m).count("1") >= 2 and m not in out:
            out.append(m)
    return out[:N_PROPOSALS]


def solve_window(p, prog, states, w, arm, cpu_end, stats):
    n, H = w.n, w.H
    full = (1 << n) - 1
    wit = {}

    def add(mask, recipes, src):
        if recipes is None:
            return
        ins = _alloc(w, recipes, mask)
        if ins is None or not _simulate(p, w, ins, mask):
            stats["alloc_or_sim_fail"] += 1
            return
        stats["feasible_" + src] += 1
        if mask not in wit or len(ins) < wit[mask][0]:
            wit[mask] = (len(ins), ins)

    for m in range(1, full + 1):
        add(m, _cone(prog, states, w, m), "cone")
    evaluated, calls = set(), [0]

    def ev(m):
        if m in evaluated or calls[0] >= BUDGET or time.process_time() > cpu_end:
            return
        evaluated.add(m)
        calls[0] += 1
        add(m, _oracle_block(p, w, m, stats), "oracle")

    for b in range(n):
        ev(1 << b)
    props = _proposals(prog, states, w)
    stats["proposals"] += len(props)
    for m in props:
        ev(m)
    pc = [bin(m).count("1") for m in range(full + 1)]
    while calls[0] < BUDGET and time.process_time() <= cpu_end:
        if arm == "fixed":
            pi = [H / n] * n
        else:
            pi, _ = duals(wit, H, n)
            stats["lp_solves"] += 1
        bm, bs = None, EPS
        for m in range(1, full + 1):
            if pc[m] < 2 or m in evaluated:
                continue
            sc = sum(pi[b] for b in range(n) if m >> b & 1) - pc[m]
            if sc > bs + EPS or (abs(sc - bs) <= EPS and bm is not None and
                                 (pc[m], -m) > (pc[bm], -bm)):
                bm, bs = m, sc
        if bm is None:
            stats["priced_out"] += 1
            break
        ev(bm)
    stats["masks_evaluated"] += len(evaluated)
    stats["feasible_masks"] += len(wit)
    cost, pieces = cover_dp(wit, n)
    if cost >= H:
        return None
    ins = []
    for m in pieces:
        ins.extend(wit[m][1])
    if len(ins) != cost:
        return None
    return ins


def improve(puzzle: Puzzle, program, time_limit: float, arm: str, stats: dict | None = None):
    """Run every frozen window of `program` in order until `time_limit` process CPU-s; apply the
    accepted disjoint replacements. Returns a verified program never longer than the input."""
    assert arm in ("fixed", "adaptive")
    stats = stats if stats is not None else {}
    for k in ("oracle_calls", "alloc_or_sim_fail", "feasible_cone", "feasible_oracle", "proposals",
              "lp_solves", "priced_out", "masks_evaluated", "feasible_masks", "windows_attempted",
              "windows_improved", "writes_saved"):
        stats.setdefault(k, 0)
    t_end = time.process_time() + time_limit
    prog = [tuple(i) for i in program]
    base = check_program(puzzle, prog)
    wins, states = tile(puzzle, prog)
    stats["windows"] = len(wins)
    stats["reach"] = round(sum(w.H for w in wins) / max(1, len(prog)), 4)
    repl = {}
    for w in wins:
        if time.process_time() > t_end:
            break
        stats["windows_attempted"] += 1
        ins = solve_window(puzzle, prog, states, w, arm, t_end, stats)
        if ins is not None:
            repl[w.s] = (w.e, ins)
            stats["windows_improved"] += 1
            stats["writes_saved"] += w.H - len(ins)
    out, k = [], 0
    while k < len(prog):
        if k in repl:
            e, ins = repl[k]
            out.extend(ins)
            k = e
        else:
            out.append(prog[k])
            k += 1
    n = check_program(puzzle, out)
    if n > base:
        raise AssertionError("longer than input")
    return out
