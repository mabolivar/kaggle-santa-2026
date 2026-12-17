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


def cmd_p96(a):
    """Post hoc: the solve()-style pool-96 retry for an alt arm, only on IDs where its pool-128 squeeze was
    not exact (as split_beam.solve does for K=(128, 96))."""
    P = {p.id: p for p in load_puzzles("data/puzzles.csv")}
    rows = load_rows(a.rows)
    ids = json.load(open(MANIFEST))["dev30_ids"]
    mode, k = a.arm.split("-")[1], int(a.arm.split("-K")[1])
    with open(a.rows, "a") as f:
        for pid in ids:
            r0 = rows[(pid, a.arm)]
            if r0.get("exact_fit") is not False or (pid, a.arm + "-p96") in rows:
                continue
            p = P[pid]
            st: dict = {}
            r = run_one(p, lambda: construct_alt(p, 96, nalt=k, mode=mode, window=WINDOW, stats=st))
            row = dict(id=pid, v18=r0["v18"], pool_K=96, window=WINDOW, arm=a.arm + "-p96", mode=mode, nalt=k,
                       **r, fallback=not r["ok"], stats=st)
            f.write(json.dumps(row) + "\n")
            f.flush()
            print(pid, r0["values"], r0["len"], "->", r.get("values"), r.get("len"), round(r["cpu"], 1), flush=True)


def solve_style(rows, pid, arm):
    """(len, cpu, sha): arm at pool 128; if its squeeze was not exact, also its pool-96 run; shorter wins."""
    r = rows[(pid, arm)]
    best, cpu = (r["len"], r["sha"]), r["cpu"]
    if r.get("exact_fit") is False:
        if arm == "control":
            x = [e for e in rows[(pid, "control-extra")]["extras"] if e.get("K") == 96 and "seed" not in e]
            if not x:
                return None
            x = x[0]
            cpu += x["cpu"]
            if x.get("len") is not None and x["len"] < best[0]:
                best = (x["len"], None)
        else:
            x = rows.get((pid, arm + "-p96"))
            if x is None:
                return None
            cpu += x["cpu"]
            if x.get("len") is not None and x["len"] < best[0]:
                best = (x["len"], x.get("sha"))
    return best[0], cpu, best[1]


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
        wall = f"{sum(r['wall'] for r in R):.0f}" if all(r.get("wall") is not None for r in R) else "not recorded"
        print(f"| {arm} | {len(R)} | {vs} | {ln} | {wtl('control')} | {wtl('control-extra')} | "
              f"{wtl('control', 'values')} | {nx} | {fb} | {cpu:.0f} | {wall} |")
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
    print("\nSplit by squeeze status (physical, vs control): both exact-fit / either non-exact")
    for arm in arms[1:]:
        out = []
        for both in (True, False):
            sel = [i for i in ids if (i, arm) in rows and bool(rows[(i, arm)].get("exact_fit")
                                                                 and rows[(i, "control")].get("exact_fit")) == both]
            d = [rows[(i, arm)]["len"] - rows[(i, "control")]["len"] for i in sel]
            out.append(f"{len(sel)} IDs {sum(x < 0 for x in d)}/{sum(x == 0 for x in d)}/{sum(x > 0 for x in d)} "
                       f"net {sum(d):+d}")
        print(f"- {arm}: " + "; ".join(out))
    report_solve_style(rows, ids)
    print("\nPer ID (virtual/physical):")
    print("| id | v18 | " + " | ".join(arms) + " |")
    print("|---|---|" + "---|" * len(arms))
    for i in ids:
        cells = []
        for arm in arms:
            r = rows.get((i, arm))
            cells.append("-" if r is None else f"{r['values']}/{r['len']}" + ("*" if r.get("fallback") else ""))
        print(f"| {i} | {rows[(i, 'control')]['v18']} | " + " | ".join(cells) + " |")


def report_solve_style(rows, ids):
    arms = sorted({arm[:-4] for (_, arm) in rows if arm.endswith("-p96")})
    if not arms:
        return
    print("\nPost hoc, solve()-style pool-96 retry on non-exact squeezes (control's pool-96 run taken from "
          "control-extra's first extra):")
    print("| arm | n | physical sum | vs control (same rule) W/T/L | CPU s |")
    print("|---|---|---|---|---|")
    base = {i: solve_style(rows, i, "control") for i in ids}
    print(f"| control | {len(ids)} | {sum(b[0] for b in base.values())} | - | {sum(b[1] for b in base.values()):.0f} |")
    for arm in arms:
        x = {i: solve_style(rows, i, arm) for i in ids}
        if any(v is None for v in x.values()):
            continue
        w = sum(x[i][0] < base[i][0] for i in ids)
        t = sum(x[i][0] == base[i][0] for i in ids)
        l_ = sum(x[i][0] > base[i][0] for i in ids)
        print(f"| {arm} | {len(ids)} | {sum(v[0] for v in x.values())} | {w}/{t}/{l_} | "
              f"{sum(v[1] for v in x.values()):.0f} |")


def cmd_wsens(a):
    """Unlocked, lengths only: alt-exact at other window sizes (not part of the declared w=3 grid)."""
    P = {p.id: p for p in load_puzzles("data/puzzles.csv")}
    ids = json.load(open(MANIFEST))["dev30_ids"]
    with open(a.out, "a") as out:
        for i in ids:
            for w in map(int, a.windows.split(",")):
                st: dict = {}
                pool = construct_alt(P[i], POOL_K, nalt=a.nalt, mode="exact", window=w, stats=st)
                prog, info = program_of(P[i], pool)
                out.write(json.dumps({"id": i, "arm": f"alt-exact-K{a.nalt}-w{w}", "window": w,
                                      "values": info["values"], "exact_fit": info["exact_fit"],
                                      "len": None if prog is None else len(prog), "stats": st}) + "\n")
                out.flush()


def cmd_diag(a):
    """Unlocked diagnostic on the alt-exact trajectory: write deltas of t's alternatives vs the anchor, and the
    window union with t pinned to its anchor minus the free optimum, both by an itertools brute force over raw
    value sets; the free optimum is checked against the selector's own result every round."""
    import collections
    import itertools
    import santa.pulse_sbalt as M
    P = {p.id: p for p in load_puzzles("data/puzzles.csv")}
    ids = json.load(open(MANIFEST))["dev30_ids"]
    H, gap, n, mism = collections.Counter(), collections.Counter(), [0], []
    orig = M.select_window

    def sel(fx_obj, order, mode, node_cap=200_000):
        n[0] += 1
        sets = collections.defaultdict(list)
        for p in fx_obj["plans"]:
            sets[p["goal"]].append(frozenset(s[0] for s in p["steps"]))
        t = order[0]
        for x in sets[t][1:]:
            H[len(x) - len(sets[t][0])] += 1
        free = min(len(frozenset().union(*c)) for c in itertools.product(*[sets[g] for g in order]))
        others = [sets[g] for g in order[1:]]
        pin = min(len(frozenset().union(sets[t][0], *c)) for c in itertools.product(*others)) if others \
            else len(sets[t][0])
        gap[pin - free] += 1
        opt, info = orig(fx_obj, order, mode, node_cap)
        if info["chosen"] != free:
            mism.append((fx_obj["D"], info["chosen"], free))
        return opt, info
    M.select_window = sel
    try:
        for i in ids:
            M.construct_alt(P[i], POOL_K, nalt=a.nalt, mode="exact", window=WINDOW)
    finally:
        M.select_window = orig
    res = {"ids": len(ids), "nalt": a.nalt, "rounds_with_selection": n[0],
           "t1_alt_minus_anchor_writes": dict(sorted(H.items())),
           "window_union_pinned_minus_free": dict(sorted(gap.items())),
           "selector_vs_bruteforce_mismatches": len(mism), "mismatch_examples": mism[:5]}
    Path(a.out).write_text(json.dumps(res) + "\n")
    print(json.dumps(res))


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
    r4 = sp.add_parser("p96")
    r4.add_argument("--rows", default="submissions/pulse_sbalt/rows.jsonl")
    r4.add_argument("--arm", default="alt-exact-K8")
    r5 = sp.add_parser("wsens")
    r5.add_argument("--nalt", type=int, default=8)
    r5.add_argument("--windows", default="2,4")
    r5.add_argument("--out", default="submissions/pulse_sbalt/window_sens.jsonl")
    r6 = sp.add_parser("diag")
    r6.add_argument("--nalt", type=int, default=16)
    r6.add_argument("--out", default="submissions/pulse_sbalt/diag.json")
    r3 = sp.add_parser("lns")
    r3.add_argument("--rows", default="submissions/pulse_sbalt/rows.jsonl")
    r3.add_argument("--ids", default="")
    r3.add_argument("--arms", default="control")
    r3.add_argument("--secs", type=float, default=10.0)
    r3.add_argument("--out", default="submissions/pulse_sbalt/lns.jsonl")
    a = ap.parse_args()
    {"run": cmd_run, "report": cmd_report, "lns": cmd_lns, "p96": cmd_p96, "wsens": cmd_wsens, "diag": cmd_diag}[a.cmd](a)


if __name__ == "__main__":
    main()
