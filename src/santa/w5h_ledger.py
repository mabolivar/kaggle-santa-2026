"""Process-CPU ledger for lane H (append-only jsonl). Every script run registers here."""
from __future__ import annotations

import atexit
import json
import os
import time
from pathlib import Path

LEDGER = Path(__file__).resolve().parents[2] / "docs/plans/w5h_data/ledger.jsonl"
BUDGET_TOTAL = 1200.0
RESERVE = 240.0


def total_cpu() -> float:
    if not LEDGER.exists():
        return 0.0
    return sum(json.loads(l)["cpu_s"] for l in LEDGER.read_text().splitlines() if l.strip())


def register(label: str, extra: dict | None = None):
    """Call at process start; appends one row with this process's CPU at exit."""
    t0 = time.time()

    def _w():
        row = {"label": label, "cpu_s": round(time.process_time(), 3), "wall_s": round(time.time() - t0, 2),
               "pid": os.getpid(), **(extra or {})}
        with open(LEDGER, "a") as f:
            f.write(json.dumps(row) + "\n")
    atexit.register(_w)
