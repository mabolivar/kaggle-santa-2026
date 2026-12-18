"""Shared data types for the Pulse experiments (plan units U1-U8).

A `Recipe` is a value-level definition `result = left op right`; a sequence of recipes is a
relaxed witness (unlimited registers), never a submission. Physical programs use the
`Instruction`/`Program` types of `santa.io` and travel in a `Candidate`.

Decision semantics (plan, "Shared interfaces"):
  status    feasible | infeasible | unknown, for the query at helper budget k
  scope     relaxed | restricted_dag | restricted_child | physical_window
  helper_lb certified lower bound on extra helpers (None when not applicable)
  recipes   replayable witness for a feasible answer (possibly empty)
  exhausted largest b such that every budget 0..b was completely excluded (-1 = none)
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, NamedTuple, Optional

from .io import Program

Values = frozenset  # frozenset[int]

FEASIBLE, INFEASIBLE, UNKNOWN = "feasible", "infeasible", "unknown"
RELAXED, RESTRICTED_DAG, RESTRICTED_CHILD, PHYSICAL_WINDOW = (
    "relaxed", "restricted_dag", "restricted_child", "physical_window")


class Recipe(NamedTuple):
    op: str
    left: int
    right: int
    result: int


@dataclass(frozen=True)
class Query:
    """Produce every value of `goals` from `starts`; values of `free` cost nothing beyond their
    own write (they are closed greedily), anything else is a paid helper. goals <= free."""
    starts: frozenset
    free: frozenset
    goals: frozenset
    limit: int

    def __post_init__(self):
        if not self.goals <= self.free:
            raise ValueError("goals must be a subset of free")
        for v in self.starts | self.free:
            if not (isinstance(v, int) and 1 <= v <= self.limit):
                raise ValueError(f"value {v!r} outside 1..{self.limit}")

    @property
    def n_writes(self) -> int:
        """Mandatory writes: distinct goals absent from the starts."""
        return len(self.goals - self.starts)


class BudgetExceeded(Exception):
    """Raised inside searches when the Limits allowance is used up (-> status unknown)."""


@dataclass
class Limits:
    """Absolute monotonic deadline, node allowance, memory allowance (bytes, advisory), seed and
    mode ('exact' explores every branch, 'heuristic' may omit branches and never proves)."""
    deadline: float = float("inf")
    max_nodes: int = 10**12
    max_bytes: int = 512 << 20
    seed: int = 1
    mode: str = "exact"
    nodes: int = 0

    @classmethod
    def seconds(cls, s: float, **kw) -> "Limits":
        return cls(deadline=time.monotonic() + s, **kw)

    def tick(self, n: int = 1) -> None:
        """Charge n expansions; check the clock every 256 expansions."""
        before = self.nodes
        self.nodes += n
        if self.nodes > self.max_nodes:
            raise BudgetExceeded("nodes")
        if (before >> 8) != (self.nodes >> 8) and time.monotonic() > self.deadline:
            raise BudgetExceeded("deadline")

    def check(self) -> None:
        if self.nodes > self.max_nodes:
            raise BudgetExceeded("nodes")
        if time.monotonic() > self.deadline:
            raise BudgetExceeded("deadline")

    def remaining(self) -> float:
        return self.deadline - time.monotonic()


@dataclass
class Decision:
    status: str
    scope: str
    k: int
    helper_lb: Optional[int]
    recipes: tuple = ()
    exhausted: int = -1
    reason: str = ""
    stats: dict = field(default_factory=dict)


@dataclass
class Candidate:
    program: Optional[Program]
    origin: str
    stats: dict = field(default_factory=dict)


def replay_recipes(starts, recipes, limit) -> set:
    """Independent check of a relaxed witness: every operand available, arithmetic exact and in
    range. Returns the final value set or raises ValueError."""
    have = set(starts)
    for r in recipes:
        op, x, y, z = r
        if x not in have or y not in have:
            raise ValueError(f"operand missing for {r}")
        if op == "+":
            v = x + y
        elif op == "-":
            v = x - y
        elif op == "*":
            v = x * y
        elif op == "/":
            if y == 0 or x % y:
                raise ValueError(f"inexact {r}")
            v = x // y
        else:
            raise ValueError(f"bad op {r}")
        if v != z or not (1 <= v <= limit):
            raise ValueError(f"bad result {r}")
        have.add(v)
    return have


def json_safe(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set, frozenset)):
        return [json_safe(v) for v in obj]
    return obj
