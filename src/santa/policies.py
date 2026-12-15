"""Registry of solving policies.

A policy is any function ``Puzzle -> Program``. To add one, write the function
(e.g. in a new module) and register it below; ``scripts/solve.py`` runs every
registered policy on every puzzle, verifies each program, and keeps the
shortest valid one.
"""
from __future__ import annotations

from typing import Callable

from .io import Program, Puzzle
from .cheapest_next import solve as cheapest_next
from .solver import solve as greedy_radix

Policy = Callable[[Puzzle], Program]

POLICIES: dict[str, Policy] = {
    "v1_greedy_radix": lambda p: greedy_radix(p, budget=1000, beam=3),
    "v2_cheapest_next": lambda p: cheapest_next(p, budget=1000, score_budget=300, beam=3),
}
