"""U1 driver (opt-in research). Subcommands:
  tiny   coverage experiment + fixture v1 export          PYTHONPATH=src python3 scripts/pulse_families.py tiny
  real   bounded real-instance screen on dev30 (see --help)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import resource
import sys
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa import pulse_families as pf  # noqa: E402


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def atomic_write_lines(path: Path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    n = 0
    with open(tmp, "w") as f:
        for r in rows:
            f.write(json.dumps(r, separators=(",", ":")) + "\n")
            n += 1
    os.replace(tmp, path)
    return n


def cmd_tiny(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tracemalloc.start()
    c0, w0 = time.process_time(), time.perf_counter()
    summary, rows = pf.evaluate_tiny()
    cpu, wall = time.process_time() - c0, time.perf_counter() - w0
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    summary.update(cpu_total=round(cpu, 3), wall_total=round(wall, 3), tracemalloc_peak_bytes=peak,
                   maxrss_kb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    p = out / "tiny_cases.jsonl"
    atomic_write_lines(p, rows)
    (out / "tiny_summary.json").write_text(json.dumps(summary, indent=1, sort_keys=True))
    print(json.dumps(summary, indent=1, sort_keys=True))
    print("cases", len(rows), "sha256", sha256(p))
    if a.fixture:
        fx = Path(a.fixture)
        n = atomic_write_lines(fx, pf.tiny_fixture_rows())
        print("fixture rows", n, fx, sha256(fx))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("tiny")
    t.add_argument("--out", default=str(ROOT / "submissions" / "pulse_families"))
    t.add_argument("--fixture", default=None)
    t.set_defaults(fn=cmd_tiny)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
