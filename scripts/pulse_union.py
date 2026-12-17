"""U2 driver. Subcommands: crosscheck | screen | exchange.  See docs/plans/pulse_union-results.md.

  taskset -c 0-2 python scripts/pulse_union.py crosscheck
  flock /home/user/wt/bench.lock taskset -c 3 python scripts/pulse_union.py screen --out submissions/pulse_union/screen.jsonl
  taskset -c 0-2 python scripts/pulse_union.py exchange --file /home/user/wt/exchange/u1_families_v1.jsonl --label u1
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from santa import pulse_union as U  # noqa: E402
from santa.pulse_types import Limits  # noqa: E402


def run_instance(obj, node_cap, cpu_cap, restart_floor=0.0, seed=0):
    """Returns a result row. Greedy arms get >= the exact arm's CPU (matched, charged both)."""
    fx = U.load_fixture(obj)
    p0, w0 = time.process_time(), time.perf_counter()
    opts = U.build_options(fx)
    t_build = time.process_time() - p0
    g1 = U.greedy_select(opts)
    ex = U.exact_select(opts, Limits.seconds(cpu_cap, max_nodes=node_cap), incumbent=g1)
    budget = max(ex.cpu_s, restart_floor)
    gr = U.greedy_restarts(opts, seed=seed, cpu_budget=budget)
    ga = U.greedy_all_orders(opts)
    row = {"id": fx.id, "n_goals": len(fx.D), "n_plans": len(fx.plans),
           "n_options": sum(len(v) for v in opts.per_goal.values()),
           "build_cpu": t_build, "status": ex.status, "exact_cost": ex.cost, "greedy_cost": g1.cost,
           "restart_cost": gr.cost, "restarts": gr.nodes, "nodes": ex.nodes, "exact_cpu": ex.cpu_s,
           "greedy_cpu": g1.cpu_s, "restart_cpu": gr.cpu_s, "allorders_cost": ga.cost, "allorders_cpu": ga.cpu_s, "best_lb": ex.best_lb, "reason": ex.reason,
           "wall": time.perf_counter() - w0}
    if ex.status in (U.OPTIMUM, U.FEASIBLE) and ex.choice:
        w = U.union_witness(fx, ex.choice)
        row["replay_writes"] = U.replay_union(fx, w)
        row["replay_ok"] = row["replay_writes"] == ex.cost
        wg = U.union_witness(fx, g1.choice)
        row["replay_greedy_ok"] = U.replay_union(fx, wg) == g1.cost
    return row


def gen_instances(n, k, size, seed, limit_choices=(20, 30), max_size=7, level_cap=6000):
    rng = random.Random(seed)
    out = []
    while len(out) < n:
        limit = rng.choice(limit_choices)
        S = sorted(rng.sample(range(2, min(limit, 9) + 1), rng.choice([1, 2])))
        cand = [v for v in range(3, limit + 1) if v not in S]
        goals = sorted(rng.sample(cand, size))
        mode = rng.choice(["shortest", "random"])
        obj, trunc = U.make_fixture(f"g{size}k{k}-{len(out)}-{mode}", S, limit, goals, k, mode, rng, max_size, level_cap)
        if len({p["goal"] for p in obj["plans"]}) < size:
            continue
        obj["meta"] = {"mode": mode, "truncated": trunc}
        out.append(obj)
    return out



def cmd_gen(a):
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w") as f:
        for size in (2, 3, 4):
            for k in (4, 8, 16):
                for obj in gen_instances(a.n, k, size, seed=1000 * size + k):
                    obj["meta"].update(size=size, K=k)
                    f.write(json.dumps(obj, separators=(",", ":")) + "\n")
    print("sha256", hashlib.sha256(out.read_bytes()).hexdigest())


def cmd_screen(a):
    """Solve a pre-generated instance file (generation time is NOT part of the measured arms)."""
    rows, out = [], Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    c0, w0 = time.process_time(), time.perf_counter()
    with open(out, "w") as f:
        for line in Path(a.instances).read_text().splitlines():
            obj = json.loads(line)
            m = obj.pop("meta")
            r = run_instance(obj, a.node_cap, a.cpu_cap, a.restart_floor)
            r.update(size=m["size"], K=m["K"], source="own", mode=m["mode"], truncated=m["truncated"])
            f.write(json.dumps(r) + "\n")
            rows.append(r)
    h = hashlib.sha256(out.read_bytes()).hexdigest()
    print("rows", len(rows), "cpu", time.process_time() - c0, "wall", time.perf_counter() - w0, "sha256", h)


def cmd_exchange(a):
    p = Path(a.file)
    if not p.exists():
        print("MISSING", p)
        return
    bad, rows = 0, []
    for i, line in enumerate(p.read_text().splitlines()):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
            r = run_instance(obj, a.node_cap, a.cpu_cap, a.restart_floor)
            r.update(source=a.label)
            rows.append(r)
        except (U.FixtureError, ValueError) as e:
            bad += 1
            rows.append({"line": i, "invalid": str(e), "source": a.label})
    out = Path(a.out or f"submissions/pulse_union/exchange_{a.label}.jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(r) + "\n" for r in rows))
    print("rows", len(rows), "invalid", bad, "sha256", hashlib.sha256(out.read_bytes()).hexdigest())


def cmd_report(a):
    import collections
    rows = [json.loads(l) for l in Path(a.rows).read_text().splitlines()]
    rows = [r for r in rows if "invalid" not in r]
    groups = collections.defaultdict(list)
    for r in rows:
        groups[(r.get("size", r["n_goals"]) if a.by_size else "all", r.get("K", "-") if a.by_size else "all")].append(r)
    print("group | n | exact-optimal | exact W vs greedy(fixed) W/T/L(gap) | vs restarts | vs allorders | nodes(max) | cpu exact/greedy/restart/allord (s)")
    for key in sorted(groups, key=str):
        g = groups[key]
        opt = sum(r["status"].startswith("exh") for r in g)
        def wtl(k):
            w = sum(r["exact_cost"] < r[k] for r in g)
            l = sum(r["exact_cost"] > r[k] for r in g)
            return f"{w}/{len(g) - w - l}/{l} (sum {sum(r[k] - r['exact_cost'] for r in g)})"
        print(key, len(g), opt, wtl("greedy_cost"), wtl("restart_cost"), wtl("allorders_cost"),
              sum(r["nodes"] for r in g), max(r["nodes"] for r in g),
              "%.3f/%.3f/%.3f/%.3f" % tuple(sum(r[k] for r in g) for k in ("exact_cpu", "greedy_cpu", "restart_cpu", "allorders_cpu")))
    bad = [r for r in rows if r.get("replay_ok") is False or r.get("replay_greedy_ok") is False]
    print("replay failures", len(bad), "timeouts", sum(not r["status"].startswith("exh") for r in rows))
    print("worst", max(rows, key=lambda r: r["greedy_cost"] - r["exact_cost"])["id"])


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    g = sp.add_parser("gen")
    g.add_argument("--n", type=int, default=100)
    g.add_argument("--out", default="submissions/pulse_union/instances.jsonl")
    g.set_defaults(f=cmd_gen)
    s = sp.add_parser("screen")
    s.add_argument("--instances", default="submissions/pulse_union/instances.jsonl")
    s.add_argument("--node-cap", type=int, default=200000)
    s.add_argument("--cpu-cap", type=float, default=2.0)
    s.add_argument("--restart-floor", type=float, default=0.0)
    s.add_argument("--out", default="submissions/pulse_union/screen.jsonl")
    s.set_defaults(f=cmd_screen)
    r = sp.add_parser("report")
    r.add_argument("rows")
    r.add_argument("--by-size", action="store_true")
    r.set_defaults(f=cmd_report)
    e = sp.add_parser("exchange")
    e.add_argument("--file", required=True)
    e.add_argument("--label", required=True)
    e.add_argument("--out")
    e.add_argument("--node-cap", type=int, default=200000)
    e.add_argument("--cpu-cap", type=float, default=2.0)
    e.add_argument("--restart-floor", type=float, default=0.0)
    e.set_defaults(f=cmd_exchange)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
