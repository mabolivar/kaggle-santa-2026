#!/usr/bin/env python3
"""R1 baseline controls (stem rank_baseline). Resumable, manifest-driven.

  smoke                                   deterministic seconds-scale check (no data needed beyond practice tiny)
  run     --arm anchor|exact --K 128|96 [--only-nonexact] [--ids a,b] [--cap-min 30]
                                          one timed construction+squeeze+verify per (puzzle, arm, K); appends rows
  extra   --arm anchor|exact --budget-from exact
                                          extra-compute anchor attempts (U7 control-extra order) while cumulative CPU
                                          is below the exact arm's cond96 CPU for that puzzle
  export  --out <jsonl>                   per-puzzle control rows (arms x rules), replay-verified, + .sha256
  states  --out <jsonl>                   deterministic state collector (hook run on the anchor trajectory) checked
                                          against /home/user/wt2/exchange/r0_states.jsonl
  pi7     [--ids ...] [--instrument]      explicit pi7 inference (+ instrumented vs plain comparison)
  fit-smoke                               tiny collection + fit -> new weights file (never dagger_weights.json)

Timed runs: flock /home/user/wt2/bench2.lock taskset -c 2 python3 scripts/rank_baseline.py run ...
Env: OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa import rank_baseline as rb  # noqa: E402
from santa import rank_manifest as rm  # noqa: E402
from santa.io import load_puzzles  # noqa: E402

MANIFEST = os.environ.get("RANK_MANIFEST", "/home/user/wt2/rank_manifest.json")
OUT = ROOT / "submissions" / "rank_baseline"
EXCHANGE = Path("/home/user/wt2/exchange")
R0_STATES = EXCHANGE / "r0_states.jsonl"


def manifest():
    return json.load(open(MANIFEST))


def pilot(m=None):
    m = m or manifest()
    prac = {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}
    out = [(i, "train", prac[i]) for i in m["splits"]["pilot_train"]] + \
          [(i, "val", prac[i]) for i in m["splits"]["pilot_val"]]
    return [(pid, sp, p) for pid, sp, p in out]


def read_jsonl(path):
    rows = []
    if os.path.exists(path):
        with open(path) as fh:
            for line in fh:
                if line.strip():
                    rows.append(json.loads(line))
    return rows


def append(path, row):
    with open(path, "a") as fh:
        fh.write(json.dumps(row) + "\n")
        fh.flush()


def all_timed_rows():
    rows = []
    for f in sorted(glob.glob(str(OUT / "rows_*.jsonl"))):
        rows += read_jsonl(f)
    return rows


def spent_cpu_s():
    return sum((r.get("cpu") or 0) + (r.get("instrumented_cpu_uncharged") or 0) for r in all_timed_rows())


def key(r):
    return (r["puzzle"], r["arm"], r["K"], r.get("seed"))


# ----------------------------------------------------------------------------------------------- run
def cmd_run(a):
    OUT.mkdir(parents=True, exist_ok=True)
    m = manifest()
    out = OUT / f"rows_{a.arm}.jsonl"
    done = {key(r) for r in read_jsonl(out)}
    have = {key(r): r for r in all_timed_rows()}
    ids = set(a.ids.split(",")) if a.ids else None
    for pid, sp, p in pilot(m):
        if ids and pid not in ids:
            continue
        k = (pid, a.arm, a.K, None)
        if k in done:
            continue
        if a.only_nonexact:
            b = have.get((pid, a.arm, 128, None))
            if b is None or b.get("exact_fit") is True:
                continue
        if spent_cpu_s() > a.cap_min * 60:
            print(f"CAP: spent {spent_cpu_s():.0f}s > {a.cap_min} min; stopping before {pid}", flush=True)
            return
        r = rb.run_control(p, a.arm, a.K)
        r.update(puzzle=pid, split=sp, arm=a.arm, K=a.K, seed=None, manifest=m["manifest_hash"], family=p.family)
        append(out, r)
        print(pid, a.arm, a.K, r.get("virtual"), r.get("physical"), r.get("exact_fit"), f"{r['cpu']:.1f}s",
              flush=True)


def cond96_cpu(rows, pid, arm):
    base = rows.get((pid, arm, 128, None))
    if base is None:
        return None
    c = base["cpu"]
    if base.get("exact_fit") is not True:
        r96 = rows.get((pid, arm, 96, None))
        if r96 is None:
            return None
        c += r96["cpu"]
    return c


def cmd_extra(a):
    """Extra-compute anchor: U7's control-extra order, run while the anchor's cumulative CPU (128 + cond96 retry +
    extras) is below the exact arm's cond96 CPU for that puzzle. Extras are stored as arm='anchor' rows with
    _extra=True; the K=96 extra is the same run as the cond96/both retry and is reused, not rerun."""
    OUT.mkdir(parents=True, exist_ok=True)
    m = manifest()
    out = OUT / "rows_anchor_extra.jsonl"
    done = {key(r) for r in read_jsonl(out)}
    rows = {key(r): r for r in all_timed_rows()}
    for pid, sp, p in pilot(m):
        cap = cond96_cpu(rows, pid, "exact")
        cum = cond96_cpu(rows, pid, "anchor")
        if cap is None or cum is None:
            continue
        for e in rb.EXTRA_LIST:
            k = (pid, "anchor", e["K"], e.get("seed"))
            if k in rows:                      # includes K=96 retry rows
                if e["K"] == 96 and e.get("seed") is None and (pid, "anchor", 96, None) in rows and \
                        rows[(pid, "anchor", 128, None)].get("exact_fit") is True:
                    cum += rows[k]["cpu"]      # an existing both-run counts as the first extra
                continue
            if cum >= cap:
                break
            if spent_cpu_s() > a.cap_min * 60:
                print(f"CAP reached before {pid} {e}", flush=True)
                return
            r = rb.run_control(p, "anchor", e["K"], e.get("seed"))
            r.update(puzzle=pid, split=sp, arm="anchor", K=e["K"], seed=e.get("seed"), _extra=True,
                     manifest=m["manifest_hash"], family=p.family)
            append(out, r)
            rows[key(r)] = r
            cum += r["cpu"]
            print(pid, e, r.get("physical"), f"{r['cpu']:.1f}s cum {cum:.1f}/{cap:.1f}", flush=True)


# --------------------------------------------------------------------------------------------- export
def cmd_export(a):
    m = manifest()
    rows = {key(r): r for r in all_timed_rows()}
    puz = {pid: p for pid, _, p in pilot(m)}
    split = {pid: sp for pid, sp, _ in pilot(m)}
    out_rows, bad = [], []
    for pid in puz:
        for arm in ("anchor", "exact"):
            runs = [r for k, r in rows.items() if k[0] == pid and k[1] == arm]
            if not any(r["K"] == 128 and r.get("seed") is None for r in runs):
                continue
            for rule in ("k128", "cond96", "both") + (("extra",) if arm == "anchor" else ()):
                if rule == "both" and not any(r["K"] == 96 and r.get("seed") is None for r in runs):
                    continue
                if rule == "cond96":
                    b = next(r for r in runs if r["K"] == 128 and r.get("seed") is None)
                    if b.get("exact_fit") is not True and not any(r["K"] == 96 and r.get("seed") is None
                                                                  for r in runs):
                        continue
                c = rb.combine(runs, rule)
                if c is None:
                    continue
                prog = next(r["prog"] for r in runs if r["K"] == c["K_used"][0] and r.get("seed") == c["K_used"][1])
                ok = rb.replay_ok(puz[pid], prog)
                if not ok:
                    bad.append((pid, arm, rule))
                row = dict(v=1, manifest=m["manifest_hash"], puzzle=pid, split=split[pid], arm=arm, rule=rule,
                           K_path=c["K_path"], K_used=c["K_used"], virtual=c["virtual"], physical=c["physical"],
                           exact_fit=c["exact_fit"], cpu_build=round(c["cpu_build"], 3),
                           cpu_squeeze=round(c["cpu_squeeze"], 3), cpu=round(c["cpu"], 3), n_runs=c["n_runs"],
                           program_sha=c["sha"], verified=ok, enters_lns="shorter valid program of the K_path")
                out_rows.append(row)
    out = Path(a.out)
    tmp = out.with_suffix(".tmp")
    with open(tmp, "w") as fh:
        for r in out_rows:
            fh.write(json.dumps(r, sort_keys=True) + "\n")
    os.replace(tmp, out)
    Path(str(out) + ".sha256").write_text(f"{rb.file_sha(out)}  {out.name}\n")
    print(f"wrote {len(out_rows)} rows to {out}; replay failures: {bad}")
    # full programs for the entering rows are in rows_*.jsonl (gitignored)


def cmd_report(a):
    """Summed lengths, CPU, paired W/T/L, bootstrap over puzzles (seed 0), largest win/loss, from an export file."""
    import random
    rows = read_jsonl(a.controls)
    by = {}
    for r in rows:
        by.setdefault((r["arm"], r["rule"]), {})[r["puzzle"]] = r
    def tot(k, f):
        return sum(f(r) for r in by[k].values())
    print("| arm/rule | n | virtual | physical | alloc | CPU s |")
    for k in sorted(by):
        print(f"| {k[0]}/{k[1]} | {len(by[k])} | {tot(k, lambda r: r['virtual'])} | {tot(k, lambda r: r['physical'])} | "
              f"{tot(k, lambda r: r['physical']-r['virtual'])} | {tot(k, lambda r: r['cpu']):.0f} |")
    rng = random.Random(0)
    for A, B in [(("exact", "cond96"), ("anchor", "cond96")), (("exact", "k128"), ("anchor", "k128")),
                 (("anchor", "extra"), ("anchor", "cond96")), (("exact", "both"), ("anchor", "both")),
                 (("exact", "cond96"), ("anchor", "extra"))]:
        if A not in by or B not in by:
            continue
        ids = sorted(set(by[A]) & set(by[B]))
        d = {i: by[A][i]["physical"] - by[B][i]["physical"] for i in ids}
        dv = {i: by[A][i]["virtual"] - by[B][i]["virtual"] for i in ids}
        W = sum(v < 0 for v in d.values()); L = sum(v > 0 for v in d.values())
        bs = sorted(sum(d[rng.choice(ids)] for _ in ids) for _ in range(2000))
        big = max(d, key=lambda i: -d[i]); lo = max(d, key=lambda i: d[i])
        tot_d = sum(d.values())
        print(f"{A} - {B}: n={len(ids)} dPhysical={tot_d:+d} dVirtual={sum(dv.values()):+d} W/T/L={W}/{len(ids)-W-L}/{L} "
              f"CI95=[{bs[50]},{bs[1949]}] best {big} {d[big]:+d} worst {lo} {d[lo]:+d} "
              f"drop-best={tot_d-d[big]:+d} dCPU={sum(by[A][i]['cpu']-by[B][i]['cpu'] for i in ids):+.0f}")


# --------------------------------------------------------------------------------------------- states
def cmd_states(a):
    """Deterministic collector: one hooked anchor run per puzzle (no forcing), recording every decision's state
    hash; samples pilot_state_indices(D); compares with r0_states.jsonl; also checks the hooked run's defs equal
    the unmodified split_beam.construct and replays the program. Untimed (no CPU is reported)."""
    from santa.pulse_sbalt import program_of
    from santa.split_beam import construct
    m = manifest()
    ref = {r["puzzle"]: r for r in read_jsonl(R0_STATES)}
    out = Path(a.out)
    done = {r["puzzle"] for r in read_jsonl(out)}
    ids = set(a.ids.split(",")) if a.ids else None
    for pid, sp, p in pilot(m):
        if pid in done or (ids and pid not in ids):
            continue
        hashes: list = []
        pool, _, _ = rm.run_loop(p, K=128, nalt=1,
                                 hook=lambda d: hashes.append(rm.state_hash(d.pool, d.rem)) and None)
        D = len(hashes)
        idx = rm.pilot_state_indices(D)
        defs = [[v, *d] for v, d in sorted(pool.defs.items(), key=lambda kv: pool.pos[kv[0]])]
        plain = construct(p, 128)
        plain_defs = [[v, *d] for v, d in sorted(plain.defs.items(), key=lambda kv: plain.pos[kv[0]])]
        prog, info = program_of(p, pool)
        row = dict(puzzle=pid, split=sp, D=D, indices=idx, states=[hashes[i] for i in idx],
                   recipes=[dict(puzzle=pid, trajectory="anchor", K=128, decision=i) for i in idx],
                   virtual=len(pool.defs), physical=len(prog), defs_sha=rm.chash(defs),
                   hooked_equals_plain=(defs == plain_defs), manifest=m["manifest_hash"])
        r0 = ref.get(pid)
        row["r0_match"] = None if r0 is None else (r0["D"] == D and r0["indices"] == idx and r0["states"] ==
                                                   row["states"] and r0["virtual"] == row["virtual"] and
                                                   r0["physical"] == row["physical"])
        append(out, row)
        print(pid, D, row["virtual"], row["physical"], "equal_plain", row["hooked_equals_plain"], "r0", row["r0_match"],
              flush=True)


# ------------------------------------------------------------------------------------------------- pi7
def cmd_pi7(a):
    OUT.mkdir(parents=True, exist_ok=True)
    m = manifest()
    out = OUT / "rows_pi7.jsonl"
    done = {r["puzzle"] for r in read_jsonl(out)}
    pol = rb.load_pi7()
    ids = set(a.ids.split(",")) if a.ids else None
    for pid, sp, p in pilot(m):
        if pid in done or (ids and pid not in ids):
            continue
        if spent_cpu_s() > a.cap_min * 60:
            print("CAP", flush=True)
            return
        r = rb.run_pi7(p, pol)
        r.update(puzzle=pid, split=sp, arm="pi7", K=None, seed=None, manifest=m["manifest_hash"])
        if a.instrument:   # instrumented (trace recording) run must give the same program; its CPU is NOT charged
            tr: dict = {}
            r2 = rb.run_pi7(p, pol, trace=tr)
            r["instrumented_same_program"] = r2["sha"] == r["sha"]
            r["instrumented_cpu_uncharged"] = r2["cpu"]
        append(out, r)
        print(pid, r["physical"], f"{r['cpu']:.1f}s", r.get("instrumented_same_program"), flush=True)


# --------------------------------------------------------------------------------------------- fit smoke
def cmd_fit_smoke(a):
    from santa import dagger
    prac = load_puzzles(ROOT / "data/practice_puzzles.csv")
    small = [p for p in prac if p.family != "tiny" and max(p.targets) < 2 ** 20][:a.n] or prac[:a.n]
    pol = rb.load_pi7()
    recs = []
    for p in small:
        r, s = rb.collect_puzzle(p, pol, rnd=0, nroot=2, nrand=2, kmax=3, kx=1, H=2)
        print(s, flush=True)
        recs += r
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w") as fh:
        for r in recs:
            fh.write(json.dumps(r) + "\n")
    w = rb.fit_records(recs, lam=1.0)
    rb.write_weights(a.weights, "smoke", w, 1.0, len(recs))
    print("records", len(recs), "w", dict(zip(dagger.FEAT, [round(x, 3) for x in w])))


def smoke(_a):
    import numpy as np
    from santa import dagger
    X = [[1.0, 0.0], [0.0, 1.0]]
    b = [0.0, 0.0]
    assert rb.order_scores([0, 0], X, [0, 0]) == [0, 1]
    w = rb.fit_records([dict(X=[[0.0, 1.0], [1.0, 0.0]], base=[0.0, 0.0], Q={"0": 1.0, "1": 2.0})], lam=0.1)
    assert rb.order_scores([0, 0], [[0.0, 1.0], [1.0, 0.0]], w)[0] == 0, w
    l1 = rb.pair_loss(X, b, [1, 1], [1, 1], [0.3, -0.2])
    l2 = rb.pair_loss(-np.array(X), -np.array(b), [-1, -1], [1, 1], [0.3, -0.2])
    assert abs(l1 - l2) < 1e-12
    pol = rb.load_pi7()
    assert pol["alpha"] == 1.5 and len(pol["w"]) == dagger.NF
    print("rank_baseline smoke OK; pi7:", {k: v for k, v in pol.items() if k != "w"})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("smoke")
    r = sp.add_parser("run")
    r.add_argument("--arm", required=True, choices=["anchor", "exact"])
    r.add_argument("--K", type=int, default=128)
    r.add_argument("--only-nonexact", action="store_true")
    r.add_argument("--ids")
    r.add_argument("--cap-min", type=float, default=30.0)
    e = sp.add_parser("extra")
    e.add_argument("--cap-min", type=float, default=30.0)
    x = sp.add_parser("export")
    x.add_argument("--out", default=str(EXCHANGE / "rank_baseline_controls_v1.jsonl"))
    s = sp.add_parser("states")
    s.add_argument("--out", default=str(OUT / "states.jsonl"))
    s.add_argument("--ids")
    rp = sp.add_parser("report")
    rp.add_argument("--controls", default=str(EXCHANGE / "rank_baseline_controls_v1.jsonl"))
    q = sp.add_parser("pi7")
    q.add_argument("--ids")
    q.add_argument("--instrument", action="store_true")
    q.add_argument("--cap-min", type=float, default=30.0)
    f = sp.add_parser("fit-smoke")
    f.add_argument("--n", type=int, default=1)
    f.add_argument("--out", default=str(OUT / "smoke_records.jsonl"))
    f.add_argument("--weights", default=str(OUT / "smoke_weights.json"))
    a = ap.parse_args()
    {"smoke": smoke, "run": cmd_run, "extra": cmd_extra, "export": cmd_export, "states": cmd_states,
     "pi7": cmd_pi7, "report": cmd_report, "fit-smoke": cmd_fit_smoke}[a.cmd](a)


if __name__ == "__main__":
    main()
