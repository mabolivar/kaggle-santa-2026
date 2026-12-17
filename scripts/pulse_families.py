"""U1 driver (opt-in research). Subcommands:
  tiny   coverage experiment + fixture v1 export          PYTHONPATH=src python3 scripts/pulse_families.py tiny
  real   bounded real-instance screen on dev30 (see --help)
"""
from __future__ import annotations

import argparse
from itertools import combinations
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


def real_fixture_rows(rid, p, S, x, y, gx, gy, variants):
    """Fixture v1 rows (retained lists) for one real pair; T = D = the pair."""
    bit, masks = pf.plan_masks({x: gx["plans"], y: gy["plans"]}, (x, y))
    T = sum(bit[v] for v in (x, y))
    inv = {b: v for v, b in bit.items()}
    rows = []
    for pol, K in variants:
        pl = []
        for g, G in ((x, gx), (y, gy)):
            lst = pf.retain(masks[g], bit[g], T, K, pol)
            for m in lst:
                P = {v for b, v in inv.items() if m & b}
                w = pf.witness_for_set(sorted(S), P, g, p.value_limit)
                if w is None:
                    raise AssertionError(("no witness", rid, g))
                pl.append((g, w))
        rows.append(pf.fixture_row(f"{rid}-{pol}{K}", p.value_limit, S, (x, y), (x, y), pl))
    return rows


def pick_pairs_start(p, rng):
    T = sorted(set(p.targets) - set(p.starting_values))
    fixed = [(T[0], T[1]), (T[0], T[2]), (T[1], T[2])] if len(T) >= 3 else []
    allp = [pr for pr in combinations(T, 2) if pr not in fixed]
    rnd = rng.sample(allp, min(3, len(allp)))
    return [("smallest", pr) for pr in fixed] + [("random", tuple(sorted(pr))) for pr in rnd]


def cmd_real(a):
    import random
    from itertools import combinations as comb
    from santa.io import load_puzzles, load_submission
    from santa.verify import check_program
    man = json.load(open(a.manifest))
    puzzles = {q.id: q for q in load_puzzles(ROOT / "data" / "puzzles.csv")}
    sub = load_submission(ROOT / "submissions" / "v18.csv")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    ids = man["dev30_ids"] if not a.ids else a.ids.split(",")
    rows, fixtures = [], []
    for pid in ids:
        p = puzzles[pid]
        prog = sub.get(pid)
        rng = random.Random(f"{man['seed']}:{pid}:{a.arm}")
        idrow = {"id": pid, "arm": a.arm, "v18_len": None if prog is None else len(prog)}
        try:
            check_program(p, prog)
            idrow["v18_valid"] = True
        except Exception as e:  # noqa: BLE001
            idrow["v18_valid"] = False
            idrow["v18_error"] = repr(e)[:100]
        c0 = time.process_time()
        w0 = time.perf_counter()
        pair_rows = []
        gens = {}

        def gen(S, g):
            key = (frozenset(S), g)
            if key not in gens:
                t = time.process_time()
                r = pf.gen_plans(S, g, p.value_limit, a.hmax, a.node_cap)
                r["cpu"] = time.process_time() - t
                gens[key] = r
            return gens[key]

        if a.arm == "start":
            S = frozenset(p.starting_values)
            for kind, (x, y) in pick_pairs_start(p, rng):
                gx, gy = gen(S, x), gen(S, y)
                r = {"id": pid, "arm": a.arm, "pair": [x, y], "pair_kind": kind, "S": sorted(S),
                     "bits": [x.bit_length(), y.bit_length()]}
                r.update(pf.score_pair(S, x, y, p.value_limit, gx, gy))
                r["gen"] = [{k: gx[k] for k in ("status", "nodes", "helpers_complete", "visited")},
                            {k: gy[k] for k in ("status", "nodes", "helpers_complete", "visited")}]
                pair_rows.append(r)
                if r["status"] == "ok":
                    fixtures += real_fixture_rows(f"real-start-{pid}-{x}-{y}", p, S, x, y, gx, gy,
                                                  [("helper_div", 16), ("shortest", 4)])
        else:
            par, order = pf.incumbent_dag(p, prog)
            T = set(p.targets) - set(p.starting_values)
            cand = []
            for x, y in comb(sorted(T), 2):
                R = pf.private_cone(par, x, y, T - {x, y}, set(p.starting_values))
                if a.rmin <= len(R) <= a.rmax:
                    cand.append((x, y, frozenset(R)))
            idrow["pair_candidates"] = len(cand)
            for x, y, R in rng.sample(cand, min(a.pairs, len(cand))):
                S = pf.boundary_pool(par, R, p.starting_values)
                gx, gy = gen(S, x), gen(S, y)
                r = {"id": pid, "arm": a.arm, "pair": [x, y], "S": sorted(S), "incumbent_R": len(R),
                     "bits": [x.bit_length(), y.bit_length()]}
                r.update(pf.score_pair(S, x, y, p.value_limit, gx, gy))
                r["gen"] = [{k: gx[k] for k in ("status", "nodes", "helpers_complete", "visited")},
                            {k: gy[k] for k in ("status", "nodes", "helpers_complete", "visited")}]
                pair_rows.append(r)
                if r["status"] == "ok":
                    fixtures += real_fixture_rows(f"real-cut-{pid}-{x}-{y}", p, S, x, y, gx, gy,
                                                  [("helper_div", 16), ("shortest", 4)])
        idrow["cpu_arm"] = round(time.process_time() - c0, 3)
        idrow["wall_arm"] = round(time.perf_counter() - w0, 3)
        idrow["overrun_2s"] = idrow["cpu_arm"] > 2.0
        rows.append({"kind": "id", **idrow})
        rows += [{"kind": "pair", **r} for r in pair_rows]
        print(pid, idrow["cpu_arm"], len(pair_rows), flush=True)
    path = out / f"real_{a.arm}.jsonl"
    atomic_write_lines(path, rows)
    atomic_write_lines(out / f"real_{a.arm}_fixture.jsonl", fixtures)
    print("rows", len(rows), "sha256", sha256(path))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("tiny")
    t.add_argument("--out", default=str(ROOT / "submissions" / "pulse_families"))
    t.add_argument("--fixture", default=None)
    t.set_defaults(fn=cmd_tiny)
    r = sub.add_parser("real")
    r.add_argument("--arm", choices=("start", "boundary"), required=True)
    r.add_argument("--manifest", default="/home/user/wt/manifest.json")
    r.add_argument("--out", default=str(ROOT / "submissions" / "pulse_families"))
    r.add_argument("--ids", default=None)
    r.add_argument("--hmax", type=int, default=3)
    r.add_argument("--node-cap", type=int, default=1500)
    r.add_argument("--rmin", type=int, default=4)
    r.add_argument("--rmax", type=int, default=8)
    r.add_argument("--pairs", type=int, default=4)
    r.set_defaults(fn=cmd_real)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
