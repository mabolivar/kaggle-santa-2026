"""Plan with more registers than exist, then squeeze the plan into the real 48 (proof of concept).

Idea from the public notebooks (report/public_notebooks.md, "virtual registers"):
a forward policy only sees the <= 48 values it keeps in registers; planned with a
larger virtual register file it sees 2-3x more values, so every target gets
cheaper, and a separate allocator fits the value DAG into 48 registers afterwards,
re-computing a value only when it really was evicted.

`plan_virtual(puzzle, policy, R)` runs any `Puzzle -> Program` policy on a copy of
the puzzle with R registers, lifts the result to a definition table and calls
`squeeze`, which tries the exact last-use scheduler of `path_relinking.realise`
first and otherwise a farthest-next-use (Belady) allocator with rebuilds.
"""
from __future__ import annotations

from dataclasses import replace

from .io import Program, Puzzle
from .path_relinking import closure, kahn_order, lift, realise, target_order
from .verify import check_program


def belady(puzzle: Puzzle, defs, order) -> Program | None:
    """Emit `order` (topological list of needed values); when the register file is
    full, evict the value whose next use is farthest away and rebuild it on demand.

    Fallback only: on plans that hold 60+ values live (bd_search with a raised cap) it
    thrashes (243 -> 553-698 instructions on scored_0037). Forward-policy plans normally
    fit exactly and never reach it."""
    n = puzzle.registers
    starts = set(puzzle.starting_values)
    uses: dict[int, list] = {}
    for i in range(len(order) - 1, -1, -1):
        _, a, b = defs[order[i]]
        uses.setdefault(a, []).append(i)
        if a != b:
            uses.setdefault(b, []).append(i)
    bank = [None] * n
    where = {}
    keep = {x for _, a, b in defs.values() for x in (a, b) if x in starts}   # needed for rebuilds too
    for k, v in enumerate(puzzle.starting_values):
        if v not in where:
            bank[k] = v
            where[v] = k
    prog: Program = []

    def ensure(v, locked, depth=0):
        if v in where:
            return where[v]
        if v in starts or depth > 60:
            raise RuntimeError("cannot rebuild")
        op, a, b = defs[v]
        ra = ensure(a, locked, depth + 1)
        rb = ensure(b, locked | {ra}, depth + 1)
        ra = ensure(a, locked | {rb}, depth + 1)         # a may have been evicted while building b
        best, far = None, -1
        for r in range(n):
            old = bank[r]
            if old is None:
                best = r
                break
            if r in locked:
                continue
            nxt = uses[old][-1] if uses.get(old) else 1 << 30
            if old in keep:
                continue                                 # a starting value cannot be rebuilt
            if nxt > far:
                best, far = r, nxt
        if best is None:
            raise RuntimeError("register allocation failed")
        old = bank[best]
        if old is not None:
            del where[old]
        bank[best] = v
        where[v] = best
        prog.append((op, ra, rb, best))
        return best

    try:
        for i, v in enumerate(order):
            _, a, b = defs[v]
            ensure(v, frozenset())
            for x in {a, b}:
                if uses[x] and uses[x][-1] == i:
                    uses[x].pop()
    except (RuntimeError, RecursionError):
        return None
    return prog


def squeeze(puzzle: Puzzle, defs, pos, info: dict | None = None) -> Program | None:
    """Shortest valid 48-register program found for the definition table."""
    starts = set(puzzle.starting_values)
    roots = [t for t in puzzle.targets if t not in starts]
    needed = closure(defs, roots, starts, pos)
    if needed is None:
        return None
    nd = {v: defs[v] for v in needed}
    prog = realise(puzzle, nd, [pos])
    if info is not None:
        info["values"] = len(needed)
        info["exact_fit"] = prog is not None
    if prog is not None:
        return prog
    best = None
    for order in (kahn_order(nd, needed, starts, pos), closure(nd, target_order(puzzle, pos), starts, pos),
                  closure(nd, sorted(roots), starts)):
        p = belady(puzzle, nd, order)
        if p is None:
            continue
        try:
            check_program(puzzle, p)
        except Exception:
            continue
        if best is None or len(p) < len(best):
            best = p
    return best


def plan_virtual(puzzle: Puzzle, policy, R: int = 128, info: dict | None = None) -> Program | None:
    vp = replace(puzzle, registers=R)
    prog = policy(vp)
    defs, pos = lift(vp, prog)
    return squeeze(puzzle, defs, pos, info)


STATS: dict[str, int] = {"exact": 0, "belady": 0, "fallback": 0}   # per-process counters, for diagnostics


def solve_virtual(puzzle: Puzzle, policy, widths=(128, 96)) -> Program:
    """Robust wrapper: plan with each width in `widths` in turn, squeeze into puzzle.registers.

    Returns the first plan that fits exactly (no rebuilds). Wider plans sometimes hold
    more than 48 values live and only fit via the Belady fallback, which thrashes, so a
    narrower width is tried next. If none fits exactly, returns the shortest of the
    Belady programs and the policy's own program on the real puzzle. Every program
    returned by the squeeze is checked with `check_program`; the policy's own program
    is verified by the caller as usual."""
    if isinstance(widths, int):
        widths = (widths,)
    cands = []
    for R in widths:
        info: dict = {}
        try:
            prog = plan_virtual(puzzle, policy, R, info)
            if prog is None:
                continue
            check_program(puzzle, prog)
        except (Exception, RecursionError):   # noqa: BLE001  (a timeout is a BaseException and passes)
            continue
        if info.get("exact_fit"):
            STATS["exact"] += 1
            return prog
        cands.append(prog)
    own = policy(puzzle)
    best = min(cands, key=len, default=None)
    if best is not None and len(best) < len(own):
        STATS["belady"] += 1
        return best
    STATS["fallback"] += 1
    return own


def vr(policy, widths=(128, 96)):
    """`Puzzle -> Program` policy: `policy` planned with virtual registers (see solve_virtual)."""
    return lambda p: solve_virtual(p, policy, widths)
