"""Loading puzzles and reading/writing submissions."""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path

csv.field_size_limit(10**8)


@dataclass(frozen=True)
class Puzzle:
    id: str
    starting_values: tuple[int, ...]
    targets: tuple[int, ...]
    value_limit: int
    registers: int = 48
    family: str | None = None
    design_tier: str | None = None
    lower_bound: int | None = None


Instruction = tuple[str, int, int, int]
Program = list[Instruction]


def load_puzzles(path: str | Path) -> list[Puzzle]:
    puzzles = []
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            puzzles.append(
                Puzzle(
                    id=row["id"],
                    starting_values=tuple(json.loads(row["starting_values"])),
                    targets=tuple(json.loads(row["targets"])),
                    value_limit=int(row["value_limit"]),
                    registers=int(row.get("registers") or 48),
                    family=row.get("family"),
                    design_tier=row.get("design_tier"),
                    lower_bound=int(row["lower_bound"]) if row.get("lower_bound") else None,
                )
            )
    return puzzles


def load_submission(path: str | Path) -> dict[str, Program]:
    out = {}
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            out[row["id"]] = [tuple(ins) for ins in json.loads(row["program"])]
    return out


def write_submission(path: str | Path, programs: dict[str, Program]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "program"])
        for pid in sorted(programs):
            cell = json.dumps([list(ins) for ins in programs[pid]], separators=(",", ":"))
            w.writerow([pid, cell])
