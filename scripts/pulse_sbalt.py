"""U7 screen: split_beam alternatives + joint selection on dev30 (resumable JSONL, one row per (id, arm)).

  run    --ids a,b,c  --out rows.jsonl   control, alt arms, then control-extra, per ID, serially
  report --rows rows.jsonl              aggregate tables (markdown)
  lns    --rows rows.jsonl --arms control,<best> --secs 10    identical value_lns after two arms

Timed runs: flock /home/user/wt/bench.lock taskset -c 3 python3 scripts/pulse_sbalt.py run ...
CPU = process time of construction + squeeze + check_program (end to end, incl. alternative generation and
selection). Fallback (allocation or verification failure) keeps the control's program and charges its CPU too.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from santa.io import load_puzzles, load_submission  # noqa: E402
from santa.pulse_sbalt import construct_alt, program_of  # noqa: E402
from santa.split_beam import construct  # noqa: E402
from santa.verify import check_program  # noqa: E402

MANIFEST = "/home/user/wt/manifest.json"
POOL_K = 128
WINDOW = 3
ALT_ARMS = [(m, k) for m in ("greedy", "exact") for k in (4, 8, 16)]
EXTRA_LIST = [dict(K=96), dict(K=112), dict(K=144), dict(K=128, seed=1), dict(K=128, seed=2), dict(K=128, seed=3)]


def psha(prog):
    return hashlib.sha256(json.dumps([list(i) for i in prog], separators=(",", ":")).encode()).hexdigest()


def timed(fn):
    c0, w0 = time.process_time(), time.time()
    out = fn()
    return out, time.process_time() - c0, time.time() - w0


def run_one(p, build):
    """build() -> pool. Returns dict with values, len, exact_fit, program (or error)."""
    def go():
        pool = build()
        prog, info = program_of(p, pool)
        return pool, prog, info
    try:
        (pool, prog, info), cpu, wall = timed(go)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "err": repr(e)[:200], "cpu": None, "wall": None}
    r = {"ok": prog is not None, "values": info.get("values"), "exact_fit": info.get("exact_fit"),
         "planned": len(pool.defs), "cpu": cpu, "wall": wall}
    if prog is not None:
        r["len"] = len(prog)
        r["prog"] = [list(i) for i in prog]
        r["sha"] = psha(prog)
    else:
        r["err"] = "squeeze failed"
    return r


def cmd_run(a):
    P = {p.id: p for p in load_puzzles("data/puzzles.csv")}
    ids = a.ids.split(",") if a.ids else json.load(open(MANIFEST))["dev30_ids"]
    out = Path(a.out)
    done = set()
    if out.exists():
        for line in out.read_text().splitlines():
            r = json.loads(line)
            done.add((r["id"], r["arm"]))
    v18 = load_submission("submissions/v18.csv")
    with out.open("a") as f:
        def emit(row):
            f.write(json.dumps(row) + "\n")
            f.flush()
        for pid in ids:
            p = P[pid]
            rows = {}
            if out.exists():
                for line in out.read_text().splitlines():
                    r = json.loads(line)
                    if r["id"] == pid:
                        rows[r["arm"]] = r
            base = {"id": pid, "v18": len(v18[pid]), "pool_K": POOL_K, "window": WINDOW}
            if "control" not in rows:
                r = run_one(p, lambda: construct(p, POOL_K))
                if not r["ok"]:
                    raise SystemExit(f"{pid}: control failed {r}")
                rows["control"] = dict(base, arm="control", **r, fallback=False)
                emit(rows["control"])
            ctl = rows["control"]
            for mode, k in ALT_ARMS:
                arm = f"alt-{mode}-K{k}"
                if arm in rows:
                    continue
                st: dict = {}
                r = run_one(p, lambda: construct_alt(p, POOL_K, nalt=k, mode=mode, window=WINDOW, stats=st,
                                                     cpu_cap=a.cpu_cap))
                fb = not r["ok"]
                if fb:                       # keep control program, counted, charged control CPU too
                    r = dict(r, len=ctl["len"], prog=ctl["prog"], sha=ctl["sha"],
                             cpu=(r["cpu"] or a.cpu_cap or 0) + ctl["cpu"])
                rows[arm] = dict(base, arm=arm, mode=mode, nalt=k, **r, fallback=fb, stats=st)
                emit(rows[arm])
            if "control-extra" not in rows:
                need = max(rows[f"alt-{m}-K{k}"]["cpu"] for m, k in ALT_ARMS)
                cpu, best, used = ctl["cpu"], ctl, []
                for kw in EXTRA_LIST:
                    if cpu >= need:
                        break
                    r = run_one(p, lambda: construct(p, **kw))
                    cpu += r["cpu"] or 0
                    used.append(dict(kw, len=r.get("len"), values=r.get("values"), cpu=r["cpu"]))
                    if r["ok"] and r["len"] < best["len"]:
                        best = r
                row = dict(base, arm="control-extra", ok=True, values=best["values"], exact_fit=best["exact_fit"],
                           len=best["len"], prog=best["prog"], sha=best["sha"], cpu=cpu, need=need,
                           extras=used, fallback=False)
                emit(row)
            print(pid, {k: (v.get("values"), v.get("len"), round(v["cpu"], 1)) for k, v in rows.items()},
                  flush=True)


def load_rows(fn):
    rows = {}
    for line in Path(fn).read_text().splitlines():
        r = json.loads(line)
        rows[(r["id"], r["arm"])] = r
    return rows


def cmd_report(a):
    P = {p.id: p for p in load_puzzles("data/puzzles.csv")}
    rows = load_rows(a.rows)
    ids = [i for i in json.load(open(MANIFEST))["dev30_ids"] if (i, "control") in rows]
    arms = ["control"] + [f"alt-{m}-K{k}" for m, k in ALT_ARMS] + ["control-extra"]
    # re-verify every stored program
    bad = []
    for (pid, arm), r in rows.items():
        if r.get("prog") is not None:
            try:
                assert check_program(P[pid], [tuple(i) for i in r["prog"]]) == r["len"]
            except Exception as e:  # noqa: BLE001
                bad.append((pid, arm, repr(e)[:80]))
    print(f"IDs with rows: {len(ids)}; re-verification failures: {bad}\n")
    print("| arm | n | virtual sum | physical sum | vs control W/T/L (phys) | vs control-extra W/T/L | "
          "virtual vs control W/T/L | non-exact squeeze | fallback/invalid | CPU s | wall s |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for arm in arms:
        have = [i for i in ids if (i, arm) in rows]
        R = [rows[(i, arm)] for i in have]

        def wtl(other, key="len"):
            w = t = l = 0
            for i in have:
                if (i, other) not in rows:
                    continue
                x, y = rows[(i, arm)].get(key), rows[(i, other)].get(key)
                if x is None or y is None:
                    continue
                w += x < y
                t += x == y
                l += x > y
            return f"{w}/{t}/{l}"
        vs = sum(r["values"] or 0 for r in R)
        ln = sum(r["len"] for r in R)
        nx = sum(1 for r in R if r.get("exact_fit") is False)
        fb = sum(1 for r in R if r.get("fallback"))
        cpu = sum(r["cpu"] for r in R)
        wall = sum(r.get("wall") or 0 for r in R)
        print(f"| {arm} | {len(R)} | {vs} | {ln} | {wtl('control')} | {wtl('control-extra')} | "
              f"{wtl('control', 'values')} | {nx} | {fb} | {cpu:.0f} | {wall:.0f} |")
    print(f"\nv18 (information only) sum over the same IDs: {sum(rows[(i, 'control')]['v18'] for i in ids)}")
    print("\nFunnel per alt arm (IDs): any round with >1 distinct alternative -> any committed deviation from "
          "split_beam's plan -> virtual (values) < control -> allocation+verify OK -> physical < control")
    for m, k in ALT_ARMS:
        arm = f"alt-{m}-K{k}"
        R = [(i, rows[(i, arm)]) for i in ids if (i, arm) in rows]
        f1 = [i for i, r in R if r["stats"].get("rounds_multi", 0) > 0]
        f2 = [i for i in f1 if rows[(i, arm)]["stats"].get("rounds_dev", 0) > 0]
        f3 = [i for i in f2 if (rows[(i, arm)]["values"] or 10**9) < rows[(i, "control")]["values"]]
        f4 = [i for i in f3 if not rows[(i, arm)].get("fallback")]
        f5 = [i for i in f4 if rows[(i, arm)]["len"] < rows[(i, "control")]["len"]]
        dev = sum(r["stats"].get("rounds_dev", 0) for _, r in R)
        rnd = sum(r["stats"].get("rounds_alt", 0) for _, r in R)
        jg = sum(r["stats"].get("rounds_jointgain", 0) for _, r in R)
        ps = sum(r["stats"].get("proxy_saved", 0) for _, r in R)
        nopt = sum(r["stats"].get("nopts", 0) for _, r in R)
        mx = max([r["stats"].get("max_nodes", 0) for _, r in R] or [0])
        no = sum(r["stats"].get("not_optimal", 0) for _, r in R)
        print(f"- {arm}: {len(R)} -> {len(f1)} -> {len(f2)} -> {len(f3)} -> {len(f4)} -> {len(f5)}; rounds with "
              f"alternatives {rnd}, mean options for first target {nopt / max(1, rnd):.1f}, committed deviations "
              f"{dev}, rounds where joint < greedy on identical lists {jg} (proxy writes saved {ps}), "
              f"max nodes {mx}, non-optimal selections {no}")
    print("\nPer ID (virtual/physical):")
    print("| id | v18 | " + " | ".join(arms) + " |")
    print("|---|---|" + "---|" * len(arms))
    for i in ids:
        cells = []
        for arm in arms:
            r = rows.get((i, arm))
            cells.append("-" if r is None else f"{r['values']}/{r['len']}" + ("*" if r.get("fallback") else ""))
        print(f"| {i} | {rows[(i, 'control')]['v18']} | " + " | ".join(cells) + " |")


def cmd_lns(a):
    from santa.value_lns import improve
    P = {p.id: p for p in load_puzzles("data/puzzles.csv")}
    rows = load_rows(a.rows)
    ids = a.ids.split(",") if a.ids else json.load(open(MANIFEST))["dev30_ids"]
    out = Path(a.out)
    done = set()
    if out.exists():
        done = {(json.loads(l)["id"], json.loads(l)["arm"]) for l in out.read_text().splitlines()}
    with out.open("a") as f:
        for pid in ids:
            for arm in a.arms.split(","):
                if (pid, arm) in done or (pid, arm) not in rows:
                    continue
                prog = [tuple(i) for i in rows[(pid, arm)]["prog"]]
                (res), cpu, wall = timed(lambda: improve(P[pid], [prog], time_limit=a.secs, seed=0))
                n = check_program(P[pid], res)
                f.write(json.dumps({"id": pid, "arm": arm, "before": len(prog), "after": n, "cpu": cpu,
                                    "wall": wall, "sha": psha(res)}) + "\n")
                f.flush()
                print(pid, arm, len(prog), n, flush=True)


def main():
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("run")
    r.add_argument("--ids", default="")
    r.add_argument("--out", default="submissions/pulse_sbalt/rows.jsonl")
    r.add_argument("--cpu-cap", type=float, default=600.0)
    r2 = sp.add_parser("report")
    r2.add_argument("--rows", default="submissions/pulse_sbalt/rows.jsonl")
    r3 = sp.add_parser("lns")
    r3.add_argument("--rows", default="submissions/pulse_sbalt/rows.jsonl")
    r3.add_argument("--ids", default="")
    r3.add_argument("--arms", default="control")
    r3.add_argument("--secs", type=float, default=10.0)
    r3.add_argument("--out", default="submissions/pulse_sbalt/lns.jsonl")
    a = ap.parse_args()
    {"run": cmd_run, "report": cmd_report, "lns": cmd_lns}[a.cmd](a)


if __name__ == "__main__":
    main()
