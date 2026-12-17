"""R2 pilot: certified preferences between forced actions from incomplete exact searches.

  smoke                      deterministic tiny-fixture check against forced-action BFS (seconds)
  pilot --out DIR            manifest-driven; resumes per puzzle and appends; 24 pilot TRAIN puzzles only
Timed: flock /home/user/wt2/bench2.lock taskset -c 2 python3 scripts/rank_bounds.py pilot --out submissions/rank_bounds
CPU meter: process time of snapshot replay + bound computation (reported separately); stops at --max-cpu seconds.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from santa import rank_bounds as rb  # noqa: E402
from santa import rank_manifest as rm  # noqa: E402
from santa.io import load_puzzles  # noqa: E402
from santa.pulse_sbalt import alternatives  # noqa: E402

MANIFEST = "/home/user/wt2/rank_manifest.json"
STATES = "/home/user/wt2/exchange/r0_states.jsonl"
NALT = 8
KS = (0, 1, 2)
NODES = 3000


class _Stop(Exception):
    pass


def smoke():
    rb.run_smoke(n=60, seed=0)


def process_puzzle(p, rec, man_hash, out_rows, out_sum, stats):
    idx = rec["indices"]
    targets = frozenset(p.targets)
    t_start = time.process_time()

    def hook(dec):
        if dec.index not in idx:
            return None
        t0 = time.process_time()
        pool = dec.pool
        sh = rm.state_hash(pool, dec.rem)
        assert sh == rec["states"][idx.index(dec.index)], "state hash mismatch"
        lists = alternatives(pool, dec.t, dec.steps, NALT, targets, 8, 10, 7.0, 2)
        S = frozenset(set(pool.starts) | set(pool.defs))
        others = [u for c, u, su in sorted(dec.prices, key=lambda x: (x[0], x[1])) if u != dec.t and su is not None]
        for w in (2, 3):
            D = frozenset([dec.t] + others[: w - 1]) - S
            ta = time.process_time()
            acts = [rb.ActionBound(rm.chash(N), S, D, pool.L, [list(x) for x in N]) for _, N in lists]
            for a in acts:
                a.greedy_ub(pool)
            tele = rb.refine_state(acts, KS, NODES)
            cpu = time.process_time() - ta
            rows = rb.make_rows(man_hash, p.id, rec["split"], sh, acts, extra={"window": w, "decision": dec.index})
            full, card = rb.pair_counts(acts)
            fromrows = rb.certified_pairs(rows)
            # certified pairs from the final rows must equal those from the bound objects
            assert {(i, j) for i, j in fromrows} == full, (fromrows, full)
            both_bounded = sum(1 for i, j in full if not acts[i].optimal and not acts[j].optimal)
            anchor_worse = [j for i, j in full if i == 0 for _ in [0]]
            beats_anchor = sorted({i for i, j in full if j == 0})
            anchor_beats = sorted({j for i, j in full if i == 0})
            summ = dict(puzzle=p.id, split=rec["split"], decision=dec.index, state=sh, window=w, n_actions=len(acts),
                        D=sorted(D), strict_full=len(full), strict_card=len(card), extra=len(full - card),
                        both_bounded=both_bounded, beats_anchor=beats_anchor, anchor_beats=anchor_beats,
                        anchor_disagree=bool(beats_anchor), n_optimal=sum(a.optimal for a in acts),
                        cpu_bounds=round(cpu, 4), tele={k: v for k, v in tele.items()}, manifest=man_hash)
            out_rows.write("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
            out_sum.write(json.dumps(summ, sort_keys=True) + "\n")
            stats["bounds_cpu"] += cpu
        out_rows.flush(); out_sum.flush()
        if dec.index == idx[-1]:
            raise _Stop
        return None

    try:
        rm.run_loop(p, K=128, nalt=1, hook=hook)
    except _Stop:
        pass
    stats["total_cpu"] += time.process_time() - t_start


def fullcmp(a):
    """For states whose pilot summary has a certified pair with BOTH actions still only bounded: re-run the same
    window with enumeration to optimality (k up to 4, 200k nodes per call, capped) and record the CPU and whether
    every action became optimal, i.e. whether full enumeration was affordable (and cheaper than bound-and-stop)."""
    out = Path(a.out)
    summ = [json.loads(l) for l in open(out / "states_summary.jsonl")]
    want = {(s["puzzle"], s["decision"], s["window"]): s for s in summ if s["both_bounded"] > 0}
    puzzles = {p.id: p for p in load_puzzles(Path(__file__).resolve().parents[1] / "data" / "practice_puzzles.csv")}
    res = []
    for pid in sorted({k[0] for k in want}):
        p = puzzles[pid]
        targets = frozenset(p.targets)
        decs = {k[1] for k in want if k[0] == pid}

        def hook(dec):
            if dec.index in decs:
                lists = alternatives(dec.pool, dec.t, dec.steps, NALT, targets, 8, 10, 7.0, 2)
                S = frozenset(set(dec.pool.starts) | set(dec.pool.defs))
                others = [u for c, u, su in sorted(dec.prices, key=lambda x: (x[0], x[1])) if u != dec.t and su is not None]
                for w in (2, 3):
                    if (pid, dec.index, w) not in want:
                        continue
                    D = frozenset([dec.t] + others[: w - 1]) - S
                    acts = [rb.ActionBound(rm.chash(N), S, D, dec.pool.L, [list(x) for x in N]) for _, N in lists]
                    t0 = time.process_time()
                    for x in acts:
                        x.greedy_ub(dec.pool)
                    for k in (0, 1, 2, 3, 4):
                        for x in acts:
                            x.refine(k, a.nodes)
                        if all(x.optimal for x in acts):
                            break
                    res.append(dict(puzzle=pid, decision=dec.index, window=w, full_cpu=round(time.process_time() - t0, 3),
                                    all_optimal=all(x.optimal for x in acts), n_optimal=sum(x.optimal for x in acts),
                                    n=len(acts), bound_stop_cpu=want[(pid, dec.index, w)]["cpu_bounds"]))
            if dec.index >= max(decs):
                raise _Stop
        try:
            rm.run_loop(p, K=128, nalt=1, hook=hook)
        except _Stop:
            pass
    json.dump(res, open(out / "fullcmp.json", "w"), indent=1)
    for r in res:
        print(r)


def pilot(a):
    man = json.load(open(MANIFEST))
    mh = man["manifest_hash"]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    done_f = out / "done.txt"
    done = set(done_f.read_text().split()) if done_f.exists() else set()
    puzzles = {p.id: p for p in load_puzzles(Path(__file__).resolve().parents[1] / "data" / "practice_puzzles.csv")}
    recs = [json.loads(l) for l in open(STATES)]
    train = set(man["splits"]["pilot_train"])
    recs = [r for r in recs if r["split"] == "train" and r["puzzle"] in train]
    recs.sort(key=lambda r: r["D"])                    # small first so the CPU cap truncates the expensive tail
    stats = {"bounds_cpu": 0.0, "total_cpu": 0.0}
    sp = out / "stats.json"
    if sp.exists():
        stats = json.load(open(sp))
    t0 = time.process_time()
    with open(out / "rows.jsonl", "a") as fr, open(out / "states_summary.jsonl", "a") as fs:
        for rec in recs:
            if rec["puzzle"] in done:
                continue
            if time.process_time() - t0 > a.max_cpu:
                print("CPU cap reached; stopping", flush=True)
                break
            process_puzzle(puzzles[rec["puzzle"]], rec, mh, fr, fs, stats)
            done.add(rec["puzzle"])
            done_f.write_text("\n".join(sorted(done)))
            json.dump(stats, open(sp, "w"))
            print(rec["puzzle"], "done", round(time.process_time() - t0, 1), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("smoke")
    pp = sub.add_parser("pilot")
    pp.add_argument("--out", default="submissions/rank_bounds")
    pp.add_argument("--max-cpu", type=float, default=600.0, help="process-CPU seconds per invocation")
    fp = sub.add_parser("fullcmp")
    fp.add_argument("--out", default="submissions/rank_bounds")
    fp.add_argument("--nodes", type=int, default=100000)
    a = ap.parse_args()
    {"smoke": lambda a: smoke(), "pilot": pilot, "fullcmp": fullcmp}[a.cmd](a)


if __name__ == "__main__":
    main()
