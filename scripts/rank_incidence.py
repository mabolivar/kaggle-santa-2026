"""I driver: fresh allocation incidence on splits.fresh_incidence (pilot2 manifest 07e4e410adfb6e1c).

PROTOCOL (frozen before any build):
  * puzzles: manifest splits.fresh_incidence, 40 IDs, manifest order. Never reserved/dev30/dev80 (asserted).
  * per puzzle, in order: anchor = rank_manifest.run_loop(K=128, nalt=1); then U7 = run_loop(K=128, nalt=8,
    mode="exact", window=3). Builds are deterministic.
  * allocation on each pool: squeeze (current) and rank_schedule.schedule_squeeze (R8), both check_program-verified.
  * budget cap 1200 CPU-s (ledger: build + allocation + warm-up). Resumable: a (puzzle, arm) with a row is skipped.
  * Rule: interleave anchor+U7 per puzzle. Before each puzzle, if spent + (remaining puzzles incl. this one) x
    (mean anchor+U7 cost so far, anchor-only mean if no U7 yet) > cap, switch to anchor-first for all remaining
    puzzles, then U7 in manifest order, stopping between complete puzzles when the cap would be exceeded.
  * incidence only: no LNS, retry or tuning.
"""
from __future__ import annotations

import argparse, json, os, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from santa import rank_manifest as rm  # noqa: E402
from santa import rank_physical as rp  # noqa: E402
from santa import rank_schedule as rs  # noqa: E402
from santa.io import load_puzzles  # noqa: E402
from santa.path_relinking import closure  # noqa: E402
from santa.verify import check_program  # noqa: E402
from santa.virtual_registers import squeeze  # noqa: E402

MAN = json.loads((ROOT / "docs/plans/pilot2_manifest.json").read_text())
assert MAN["manifest_hash"] == "07e4e410adfb6e1c"
S = MAN["splits"]
IDS = list(S["fresh_incidence"])
PARENT = json.loads((ROOT / "docs/plans/pilot_manifest.json").read_text())["splits"]
assert not set(IDS) & set(S["reserved_untouched"]) and len(set(IDS)) == 40
assert not set(IDS) & set(PARENT["dev30_diagnostic"])
OUT = ROOT / "docs/plans/rank_incidence-data"
ROWS, LEDGER = OUT / "rows.jsonl", OUT / "ledger.jsonl"
CAP = 1200.0
ARMS = {"anchor": dict(K=128, nalt=1), "u7": dict(K=128, nalt=8, mode="exact", window=3)}


def jl(p):
    return [json.loads(l) for l in open(p) if l.strip()] if Path(p).exists() else []


def append(p, r):
    with open(p, "a") as f:
        f.write(json.dumps(r) + "\n")


def spent():
    return sum(r["cpu_s"] for r in jl(LEDGER))


def charge(what, pid, cpu):
    append(LEDGER, {"what": what, "puzzle": pid, "cpu_s": round(cpu, 3), "core": sorted(os.sched_getaffinity(0)), "t": time.time()})


def puzzles():
    keep = set(IDS)
    return {p.id: p for p in load_puzzles(ROOT / "data/puzzles.csv") if p.id in keep}


def one(P, pid, arm):
    p = P[pid]
    t0 = time.process_time()
    pool, _, _ = rm.run_loop(p, **ARMS[arm])
    c_build = time.process_time() - t0
    starts = set(p.starting_values)
    need = closure(pool.defs, [t for t in p.targets if t not in starts], starts, pool.pos)
    nd = {v: pool.defs[v] for v in need}
    t0 = time.process_time(); ci: dict = {}
    cur = squeeze(p, dict(nd), pool.pos, ci)
    c_cur = time.process_time() - t0
    t0 = time.process_time(); ni: dict = {}
    new = rs.schedule_squeeze(p, dict(nd), pool.pos, ni)
    c_new = time.process_time() - t0
    check_program(p, cur); check_program(p, new)
    orders = rp.realise_orders(p, nd, pool.pos)
    peaks = {n: rp.peak_live(p, nd, o) for n, o in orders}
    rec = dict(puzzle=pid, arm=arm, virtual_len=len(need), defs_total=len(pool.defs),
               exact_cur=bool(ci.get("exact_fit")), len_cur=len(cur), rebuilds_cur=rp.rebuilds(p, cur),
               peak_cur_min=min(peaks.values()), peaks_cur=peaks, prog_cur=rs.program_hash(cur),
               exact_new=bool(ni.get("new_exact")), len_new=len(new), rebuilds_new=rp.rebuilds(p, new),
               peak_new=ni.get("peak_new"), order_new=ni.get("order_name"), used_new=ni.get("used"),
               prog_new=rs.program_hash(new), dag=rs.dag_hash(p, nd), registers=p.registers,
               cpu_build_s=round(c_build, 3), cpu_squeeze_s=round(c_cur, 3), cpu_sched_s=round(c_new, 3),
               manifest=MAN["manifest_hash"])
    append(ROWS, rec)
    charge(f"{arm} build+alloc", pid, c_build + c_cur + c_new)
    print(pid, arm, rec["virtual_len"], rec["len_cur"], rec["len_new"], rec["exact_cur"], rec["exact_new"],
          f"build={c_build:.1f} spent={spent():.0f}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wall", type=float, default=780.0, help="stop starting new builds after this many wall s")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    P = puzzles()
    assert set(P) == set(IDS)
    t_start = time.time()
    if not jl(LEDGER):
        t0 = time.process_time()                       # untimed numba warm-up on a practice puzzle (charged)
        pp = [q for q in load_puzzles(ROOT / "data/practice_puzzles.csv")][0]
        rm.run_loop(pp, K=128, nalt=1)
        charge("warmup practice", pp.id, time.process_time() - t0)
    else:
        rm.run_loop  # numba cache is persistent after the first warm-up in this container
    def have(pid, arm): return any(r["puzzle"] == pid and r["arm"] == arm for r in jl(ROWS))
    def stop(): return time.time() - t_start > a.wall
    anchor_first = bool(jl(OUT / "mode_switch.json")) if (OUT / "mode_switch.json").exists() else False
    while True:
        rows = jl(ROWS)
        pending = [pid for pid in IDS if not have(pid, "anchor") or (not anchor_first and not have(pid, "u7"))]
        if not anchor_first and pending:
            pairs = [r for r in rows if r["arm"] == "u7"]
            per = {}
            for r in rows:
                per[r["puzzle"]] = per.get(r["puzzle"], 0) + r["cpu_build_s"] + r["cpu_squeeze_s"] + r["cpu_sched_s"]
            full = [v for k, v in per.items() if have(k, "anchor") and have(k, "u7")]
            if full and spent() + len(pending) * (sum(full) / len(full)) > CAP:
                anchor_first = True
                json.dump({"switched_at_spent": spent(), "pending": len(pending), "t": time.time()}, open(OUT / "mode_switch.json", "w"))
                print("SWITCH to anchor-first", flush=True)
        if anchor_first:
            todo = [(pid, "anchor") for pid in IDS if not have(pid, "anchor")] or \
                   [(pid, "u7") for pid in IDS if not have(pid, "u7")]
        else:
            todo = []
            for pid in IDS:
                for arm in ("anchor", "u7"):
                    if not have(pid, arm):
                        todo.append((pid, arm)); break
                if todo: break
        if not todo:
            print("done", flush=True); return
        if stop():
            print("wall limit; rerun to continue", flush=True); return
        pid, arm = todo[0]
        if spent() >= CAP:
            print("CAP reached", flush=True); return
        if arm == "u7" and anchor_first:
            ar = [r for r in rows if r["arm"] == "u7"]
            est = (sum(r["cpu_build_s"] + r["cpu_squeeze_s"] + r["cpu_sched_s"] for r in ar) / len(ar)) if ar else \
                  2.5 * sum(r["cpu_build_s"] for r in rows if r["arm"] == "anchor") / max(1, sum(r["arm"] == "anchor" for r in rows))
            if spent() + est > CAP:
                print("CAP: next U7 would exceed", flush=True); return
        one(P, pid, arm)


if __name__ == "__main__":
    main()
