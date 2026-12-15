"""Exact re-implementation of the competition's calculator rules.

Any program that passes `check_program` should be accepted by Kaggle; if any
puzzle fails, the whole submission is rejected, so always verify before
submitting.
"""
from __future__ import annotations

import json

from .io import Program, Puzzle

MAX_INSTRUCTIONS = 4096
MAX_CELL_BYTES = 131_072
OPS = ("+", "-", "*", "/")


class InvalidProgram(ValueError):
    pass


def check_program(puzzle: Puzzle, program: Program) -> int:
    """Replay `program` on `puzzle`. Returns instruction count or raises."""
    if len(program) > MAX_INSTRUCTIONS:
        raise InvalidProgram(f"{puzzle.id}: {len(program)} > {MAX_INSTRUCTIONS} instructions")
    cell = json.dumps([list(i) for i in program], separators=(",", ":"))
    if len(cell.encode()) > MAX_CELL_BYTES:
        raise InvalidProgram(f"{puzzle.id}: program cell too large")

    nreg = puzzle.registers
    regs: list[int | None] = [None] * nreg
    for k, v in enumerate(puzzle.starting_values):
        regs[k] = v
    remaining = set(puzzle.targets) - set(puzzle.starting_values)
    limit = puzzle.value_limit

    for step, ins in enumerate(program):
        if len(ins) != 4:
            raise InvalidProgram(f"{puzzle.id} step {step}: malformed {ins}")
        op, i, j, d = ins
        if op not in OPS:
            raise InvalidProgram(f"{puzzle.id} step {step}: bad op {op!r}")
        for r in (i, j, d):
            if type(r) is not int or not (0 <= r < nreg):
                raise InvalidProgram(f"{puzzle.id} step {step}: bad register {r!r}")
        a, b = regs[i], regs[j]
        if a is None or b is None:
            raise InvalidProgram(f"{puzzle.id} step {step}: undefined source")
        if op == "+":
            v = a + b
        elif op == "-":
            v = a - b
        elif op == "*":
            v = a * b
        else:
            if a % b:
                raise InvalidProgram(f"{puzzle.id} step {step}: inexact division {a}/{b}")
            v = a // b
        if v <= 0:
            raise InvalidProgram(f"{puzzle.id} step {step}: non-positive result {v}")
        if v > limit:
            raise InvalidProgram(f"{puzzle.id} step {step}: {v} exceeds value_limit {limit}")
        regs[d] = v
        remaining.discard(v)

    if remaining:
        raise InvalidProgram(f"{puzzle.id}: {len(remaining)} targets never produced")
    return len(program)


def score_submission(puzzles: list[Puzzle], programs: dict[str, Program]) -> int:
    ids = {p.id for p in puzzles}
    missing = ids - programs.keys()
    extra = programs.keys() - ids
    if missing or extra:
        raise InvalidProgram(f"missing={sorted(missing)[:5]} extra={sorted(extra)[:5]}")
    return sum(check_program(p, programs[p.id]) for p in puzzles)
