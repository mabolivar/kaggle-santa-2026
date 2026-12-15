"""P7 polish: dead-instruction removal and a cheap redirect peephole.

Always returns a program that passes `check_program` and is no longer than
the input (otherwise the input is returned unchanged).
"""
from __future__ import annotations

from .io import Program, Puzzle
from .verify import check_program


def _trace(puzzle: Puzzle, program: Program):
    """Replay. Returns (first, defs, vals, before) or None if the replay breaks.

    first[s]  : step s is the first coverage of a target
    defs[s]   : (def step of operand i, def step of operand j); -1 = starting value
    before[s] : register contents before step s
    """
    nreg = puzzle.registers
    regs = [None] * nreg
    owner = [-1] * nreg
    for k, v in enumerate(puzzle.starting_values):
        regs[k] = v
    remaining = set(puzzle.targets) - set(puzzle.starting_values)
    first, defs, before = [], [], []
    for s, (op, i, j, d) in enumerate(program):
        a, b = regs[i], regs[j]
        if a is None or b is None:
            return None
        if op == "+":
            v = a + b
        elif op == "-":
            v = a - b
        elif op == "*":
            v = a * b
        else:
            if b == 0 or a % b:
                return None
            v = a // b
        before.append(list(regs))
        defs.append((owner[i], owner[j]))
        regs[d] = v
        owner[d] = s
        first.append(v in remaining)
        remaining.discard(v)
    return first, defs, before


def _dead_pass(puzzle: Puzzle, program: Program) -> Program:
    t = _trace(puzzle, program)
    if t is None:
        return program
    first, defs, _ = t
    need = list(first)
    for s in range(len(program) - 1, -1, -1):
        if need[s]:
            for x in defs[s]:
                if x >= 0:
                    need[x] = True
    return [ins for ins, n in zip(program, need) if n]


def _valid(puzzle, prog) -> bool:
    try:
        check_program(puzzle, prog)
        return True
    except Exception:
        return False


def remove_dead(puzzle: Puzzle, program: Program) -> Program:
    program = [tuple(x) for x in program]
    out = _dead_pass(puzzle, program)
    while len(out) < len(program):
        program, out = out, _dead_pass(puzzle, out)
    return program


def _redirect_once(puzzle: Program, program: Program):
    """Find one redundant instruction (value already in another register whose
    readers can all be redirected) and return the rewritten program, or None."""
    t = _trace(puzzle, program)
    if t is None:
        return None
    first, defs, before = t
    n = len(program)
    readers = [[] for _ in range(n)]
    for s, (da, db) in enumerate(defs):
        if da >= 0:
            readers[da].append(s)
        if db >= 0 and db != da:
            readers[db].append(s)
    for s in range(n):
        if first[s]:
            continue
        op, i, j, d = program[s]
        after = before[s + 1] if s + 1 < n else None
        if after is None:
            continue
        v = after[d]
        for r in range(len(after)):
            if r == d or after[r] != v:
                continue
            # register r holds v after step s; all readers must still see it
            ok = True
            for u in readers[s]:
                if before[u][r] != v:
                    ok = False
                    break
            if not ok:
                continue
            new = list(program)
            for u in readers[s]:
                o, a, b, dd = new[u]
                if defs[u][0] == s:
                    a = r
                if defs[u][1] == s:
                    b = r
                new[u] = (o, a, b, dd)
            del new[s]
            return new
    return None


def polish(puzzle: Puzzle, program: Program, max_redirects: int = 300) -> Program:
    orig = [tuple(x) for x in program]
    try:
        cur = remove_dead(puzzle, orig)
        for _ in range(max_redirects):
            cand = _redirect_once(puzzle, cur)
            if cand is None:
                break
            cand = remove_dead(puzzle, cand)
            if len(cand) < len(cur) and _valid(puzzle, cand):
                cur = cand
            else:
                break
        if len(cur) <= len(orig) and _valid(puzzle, cur):
            return cur
    except Exception:
        pass
    return program


def make_polished(policy_fn):
    return lambda p: polish(p, policy_fn(p))
