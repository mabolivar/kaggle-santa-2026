"""Fixed-window repair with the exact helper oracle (plan U3).

Window [lo, hi) of a verified program. The prefix [0, lo) is replayed unchanged; the suffix
[hi, n) is kept instruction for instruction up to a consistent renaming of registers (a
permutation applied to every register field of the suffix), which preserves its semantics.

Window contract (computed from the concrete trace):
  S  values held in registers at lo (the only values a physical window can read)
  E  live-in registers of the suffix (read before written) with their values at hi
  H  targets whose only hits lie inside the window
  D  values(E) | H                                    (obligations)
Lower bound on the window length (renaming contract, hence also for fixed exit slots):
  B = sum over v in values(E) of max(m_v - c_v, [v not in S]) + |H - values(E) - S|
      (m_v = #live-in slots requiring v, c_v = #registers holding v at lo)
  bound = B + h, h = certified helper lower bound of the relaxed query (S, D - S).
A window is *proved* (conditional on prefix and suffix) when bound == window length.

repair(puzzle, program, lo, hi, limits) -> (Candidate, Decision) asks the relaxed oracle for
the shorter budget w-1 (helpers k = w-1-B), schedules a witness into physical registers
(greedy dead-register allocation, then renaming of the suffix) and replays the whole program
with check_program. Any scheduling failure leaves the window open (never a proof).

improve(puzzle, program, time_limit, ...) scans windows, applies verified improvements and
re-analyses after every accepted edit.
"""
from __future__ import annotations

import random
import time
from collections import Counter

from .helper_pulse import decide
from .io import Program, Puzzle
from .pulse_types import (FEASIBLE, INFEASIBLE, PHYSICAL_WINDOW, UNKNOWN, Candidate, Decision,
                          Limits, Query)
from .verify import check_program

_F = {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b,
      "/": lambda a, b: a // b}


def trace(puzzle: Puzzle, program: Program):
    """Register snapshots before every instruction (plus final) and written values."""
    regs = [None] * puzzle.registers
    for i, v in enumerate(puzzle.starting_values):
        regs[i] = v
    snaps, vals = [], []
    for op, i, j, d in program:
        snaps.append(tuple(regs))
        v = _F[op](regs[i], regs[j])
        regs[d] = v
        vals.append(v)
    snaps.append(tuple(regs))
    return snaps, vals


class Window:
    __slots__ = ("lo", "hi", "S", "E", "H", "D", "B", "dup_ok", "regs_lo", "live")

    def __init__(self, puzzle, program, snaps, vals, lo, hi):
        self.lo, self.hi = lo, hi
        self.regs_lo = snaps[lo]
        self.S = frozenset(v for v in self.regs_lo if v is not None)
        written, live = set(), []
        for op, i, j, d in program[hi:]:
            for r in (i, j):
                if r not in written and r not in live:
                    live.append(r)
            written.add(d)
        self.live = live
        end = snaps[hi]
        self.E = {r: end[r] for r in live}
        tg = set(puzzle.targets) - set(puzzle.starting_values)
        other = set(vals[:lo]) | set(vals[hi:])
        self.H = frozenset(v for v in vals[lo:hi] if v in tg and v not in other)
        ev = Counter(self.E.values())
        held = Counter(v for v in self.regs_lo if v is not None)
        self.D = frozenset(ev) | self.H
        B = 0
        dup_ok = True
        for v, m in ev.items():
            need = max(m - held[v], 1 if v not in self.S else 0)
            B += need
            if m > 1 and need > (1 if v not in self.S else 0):
                dup_ok = False          # extra copies needed: relaxed witness cannot schedule
        B += len(self.H - frozenset(ev) - self.S)
        self.B = B
        self.dup_ok = dup_ok

    @property
    def w(self):
        return self.hi - self.lo

    def query(self, limit) -> Query:
        g = frozenset(self.D - self.S)
        return Query(self.S, g, g, limit)


def schedule(puzzle: Puzzle, program: Program, win: Window, recipes) -> Program | None:
    """Physical replacement for the window from a relaxed witness, or None.

    Allocates each new value to a register whose current value is no longer needed (not an
    operand of a later recipe, not an obligation still held only there), then renames the
    suffix so that live-in slots read the registers that hold their values."""
    regs = list(win.regs_lo)
    nreg = len(regs)
    need_exit = Counter(win.E.values())
    remaining_uses = Counter()
    for r in recipes:
        remaining_uses[r.left] += 1
        remaining_uses[r.right] += 1
    out = []

    def protected_count(v):
        return need_exit[v] + (1 if remaining_uses[v] > 0 else 0)

    for r in recipes:
        try:
            i = regs.index(r.left)
            j = regs.index(r.right)
        except ValueError:
            return None
        remaining_uses[r.left] -= 1
        remaining_uses[r.right] -= 1
        # choose destination: empty, else a value with more copies than protected, prefer
        # values never needed again
        held = Counter(x for x in regs if x is not None)
        dest = None
        for k in range(nreg):
            if regs[k] is None:
                dest = k
                break
        if dest is None:
            for k in range(nreg):
                v = regs[k]
                if held[v] > protected_count(v):
                    dest = k
                    break
        if dest is None:
            return None
        out.append((r.op, i, j, dest))
        regs[dest] = r.result
    # renaming: live-in slot s -> a register holding E[s] (distinct registers)
    used = set()
    pi = {}
    for s in win.live:
        v = win.E[s]
        k = next((k for k in range(nreg) if regs[k] == v and k not in used), None)
        if k is None:
            return None
        pi[s] = k
        used.add(k)
    free_src = [s for s in range(nreg) if s not in pi]
    free_dst = [k for k in range(nreg) if k not in used]
    for s, k in zip(free_src, free_dst):
        pi[s] = k
    suffix = [(op, pi[i], pi[j], pi[d]) for op, i, j, d in program[win.hi:]]
    return list(program[:win.lo]) + out + suffix


def repair(puzzle: Puzzle, program: Program, lo: int, hi: int, limits: Limits,
           snaps=None, vals=None, kmax: int | None = None):
    """Try to replace program[lo:hi] by fewer instructions. Returns (Candidate, Decision)."""
    if snaps is None:
        snaps, vals = trace(puzzle, program)
    win = Window(puzzle, program, snaps, vals, lo, hi)
    w = win.w
    st = {"lo": lo, "hi": hi, "w": w, "B": win.B}
    k = w - 1 - win.B
    st["k"] = k
    if k < 0:
        dec = Decision(INFEASIBLE, PHYSICAL_WINDOW, w - 1, None, (), w - 1,
                       "mandatory writes fill the window", st)
        return Candidate(None, "pulse_repair", st), dec
    if not win.dup_ok:
        return (Candidate(None, "pulse_repair", st),
                Decision(UNKNOWN, PHYSICAL_WINDOW, w - 1, None, (), -1, "duplicate exit values", st))
    if kmax is not None and k > kmax:
        return (Candidate(None, "pulse_repair", st),
                Decision(UNKNOWN, PHYSICAL_WINDOW, w - 1, None, (), -1, f"k={k} > kmax", st))
    q = win.query(puzzle.value_limit)
    rd = decide(q, k, limits)
    st.update(oracle_status=rd.status, helper_lb=rd.helper_lb, nodes=rd.stats.get("nodes"))
    if rd.status == INFEASIBLE:
        # relaxed exclusion of every budget <= k: window length >= B + k + 1 = w
        return (Candidate(None, "pulse_repair", st),
                Decision(INFEASIBLE, PHYSICAL_WINDOW, w - 1, None, (), w - 1,
                         "relaxed oracle excludes w-1 (window proved)", st))
    if rd.status == UNKNOWN:
        return (Candidate(None, "pulse_repair", st),
                Decision(UNKNOWN, PHYSICAL_WINDOW, w - 1, None, (), -1, rd.reason, st))
    prog = schedule(puzzle, program, win, rd.recipes)
    if prog is None:
        st["sched_fail"] = 1
        return (Candidate(None, "pulse_repair", st),
                Decision(UNKNOWN, PHYSICAL_WINDOW, w - 1, None, (), -1, "schedule failed", st))
    try:
        check_program(puzzle, prog)
    except Exception as e:  # never accept an unverified program
        st["replay_fail"] = repr(e)
        return (Candidate(None, "pulse_repair", st),
                Decision(UNKNOWN, PHYSICAL_WINDOW, w - 1, None, (), -1, "replay failed", st))
    st["new_w"] = len(prog) - (len(program) - w)
    return (Candidate(prog, "pulse_repair", st),
            Decision(FEASIBLE, PHYSICAL_WINDOW, w - 1, None, (), -1, "verified shorter window", st))


def improve(puzzle: Puzzle, program: Program, time_limit: float = 2.0, sizes=range(2, 25),
            kmax: int = 2, per_window: float = 0.5, seed: int = 1, stats: dict | None = None):
    """Scan windows (cheapest budgets first), apply verified improvements, restart the scan
    after each accepted edit. Returns a verified program never longer than the input."""
    t_end = time.monotonic() + time_limit
    best = [tuple(i) for i in program]
    check_program(puzzle, best)
    st = stats if stats is not None else {}
    for key in ("windows", "proved", "improved", "oracle_unknown", "sched_fail", "replay_fail",
                "dup_skip"):
        st.setdefault(key, 0)
    st.setdefault("by_k", {})
    rng = random.Random(seed)
    tried = set()   # (prefix fingerprint-free) window keys on the current program
    while time.monotonic() < t_end:
        snaps, vals = trace(puzzle, best)
        n = len(best)
        # candidate windows sorted by budget k, then random
        cands = []
        for w in sizes:
            for lo in range(0, n - w + 1):
                if (lo, lo + w) in tried:
                    continue
                win = Window(puzzle, best, snaps, vals, lo, lo + w)
                k = w - 1 - win.B
                if k < 0:
                    continue
                if k > kmax or not win.dup_ok:
                    continue
                cands.append((k, rng.random(), lo, lo + w))
        if not cands:
            break
        cands.sort()
        changed = False
        for k, _, lo, hi in cands:
            now = time.monotonic()
            if now >= t_end:
                break
            tried.add((lo, hi))
            lim = Limits(deadline=min(t_end, now + per_window))
            cand, dec = repair(puzzle, best, lo, hi, lim, snaps, vals, kmax)
            st["windows"] += 1
            bk = st["by_k"].setdefault(k, {"tried": 0, "proved": 0, "unknown": 0, "improved": 0,
                                           "seconds": 0.0})
            bk["tried"] += 1
            bk["seconds"] = round(bk["seconds"] + time.monotonic() - now, 3)
            if cand.program is not None and len(cand.program) < len(best):
                best = [tuple(i) for i in cand.program]
                st["improved"] = len(program) - len(best)
                bk["improved"] += 1
                changed = True
                tried = set()
                break
            if dec.status == INFEASIBLE:
                st["proved"] += 1
                bk["proved"] += 1
            elif dec.reason == "schedule failed":
                st["sched_fail"] += 1
            elif dec.reason == "replay failed":
                st["replay_fail"] += 1
                st.setdefault("replay_errors", []).append(cand.stats.get("replay_fail"))
            elif dec.reason == "duplicate exit values":
                st["dup_skip"] += 1
            else:
                st["oracle_unknown"] += 1
                bk["unknown"] += 1
        if not changed:
            break
    check_program(puzzle, best)
    return best
