#!/usr/bin/env python3
"""pilot3 G2 driver: `run` (screen + optional tails + R8 lengths), `report`.  See docs/plans/pilot3_generators-results.md."""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from santa import pilot3_generators as P3  # noqa: E402
from santa import pulse_sbalt as PS  # noqa: E402
from santa import rank_manifest as rm  # noqa: E402
from santa.io import load_puzzles  # noqa: E402
from santa.rank_schedule import schedule_squeeze  # noqa: E402
from santa.verify import check_program  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
MAN = json.load(open(os.path.join(ROOT, "docs/plans/pilot3_manifest.json")))
SPLITS = {"train": MAN["splits"]["practice_train"], "val": MAN["splits"]["practice_val"]}
WORK = "/home/user/wt3/g2_work"
cpu = time.process_time


def ledger(rec: dict) -> None:
    with open(os.path.join(WORK, "ledger.jsonl"), "a") as f:
        f.write(json.dumps(rec) + "\n")


def r8_lengths(puzzle, pool) -> dict:
    """Verified lengths: virtual and R8 schedule_squeeze for seeds 0 and 1 (the seed matters only when the three
    squeeze orders do not fit; on an exact squeeze fit the program IS squeeze's and both seeds are identical)."""
    out = {"virtual": len(pool.defs)}
    seeds = {}
    for seed in MAN["seeds"]:
        if seed != MAN["seeds"][0] and seeds[MAN["seeds"][0]]["exact"]:
            seeds[seed] = dict(seeds[MAN["seeds"][0]], cpu=0.0, note="exact squeeze fit: seed-independent")
            continue
        t0 = cpu()
        info: dict = {}
        prog = schedule_squeeze(puzzle, pool.defs, pool.pos, info, seed=seed)
        if prog is not None:
            check_program(puzzle, prog)                     # raises if illegal
        seeds[seed] = {"len": None if prog is None else len(prog), "failed": bool(info.get("failed")),
                       "used": info.get("used"), "base_len": info.get("base_len"), "exact": bool(info.get("base_exact")),
                       "cpu": round(cpu() - t0, 3)}
    out["r8"] = seeds
    lens = [v["len"] for v in seeds.values()]
    out["verified"] = all(x is not None for x in lens)
    out["r8_mean"] = None if not out["verified"] else sum(lens) / len(lens)
    out["squeeze_len"] = seeds[MAN["seeds"][0]]["base_len"]
    return out


def run_puzzle(puzzle, split: str, arms: tuple, tails: bool) -> dict:
    P3.reset_stats()
    t00 = cpu()
    states, snaps, ctl_seq = [], {}, []
    acc = {k: 0.0 for k in ("C", "P", "A", "S")}

    def hook(dec):
        t0 = cpu()
        acts, meta, cp, base = P3.evaluate_state(puzzle, dec, arms)
        for k, v in cp.items():
            acc[k] += v
        ctl_seq.append((dec.index, len(dec.pool.defs), len(dec.rem)))
        ch = {a: P3.vset(acts[a]) != P3.vset(acts["C"]) for a in arms}
        row = {"i": dec.index, "price": dec.c, "state": rm.state_hash(dec.pool, dec.rem), "n_rem": len(dec.rem),
               "C_hash": rm.chash(acts["C"]), "C_len": len(acts["C"]), "changed": ch,
               "hash": {a: rm.chash(acts[a]) for a in arms}, "len": {a: len(acts[a]) for a in arms},
               "distinct_first_actions": len({P3.vset(d) for d in acts.values()}), "meta": meta,
               "cpu": {k: round(v, 4) for k, v in cp.items()}}
        states.append(row)
        if tails:
            for a in arms:
                if ch[a] and a not in snaps:
                    snaps[a] = {"snap": dec.snapshot(), "defs": acts[a], "index": dec.index,
                                "prefix": cpu() - t00 - (sum(acc.values()) - acc["C"])}
        return P3.forced_action(dec, acts["C"], base)

    pool, rem, _ = rm.run_loop(puzzle, nalt=8, hook=hook)
    total = cpu() - t00
    ctl = {"cpu_construct": round(total - sum(acc.values()) + acc["C"], 3), "hook_cpu": {k: round(v, 3) for k, v in acc.items()}}
    ctl.update(r8_lengths(puzzle, pool))
    res = {"puzzle": puzzle.id, "split": split, "control": ctl, "arms": {}, "states": states,
           "stats": dict(P3.STATS), "manifest_hash": MAN["manifest_hash"]}
    for a in arms:
        res["arms"][a] = {"changed_states": sum(s["changed"][a] for s in states),
                          "changed": a in snaps or any(s["changed"][a] for s in states)}
    if tails:
        for a in arms:
            if a not in snaps:
                res["arms"][a].update(virtual=ctl["virtual"], r8_mean=ctl["r8_mean"], note="no change: identical to control")
                continue
            sn = snaps[a]
            t1 = cpu()
            seq, first = [], {"d": False}

            def h2(dec, a=a, sn=sn, seq=seq, first=first):
                seq.append((dec.index, len(dec.pool.defs), len(dec.rem)))
                if not first["d"]:
                    first["d"] = True
                    return {"defs": sn["defs"]}
                acts, meta, cp, base = P3.evaluate_state(puzzle, dec, (a,))
                return P3.forced_action(dec, acts[a], base)

            p2, _, _ = rm.run_loop(puzzle, nalt=8, pool=copy.deepcopy(sn["snap"]["pool"]), rem=set(sn["snap"]["rem"]),
                                   start_index=sn["index"], hook=h2)
            tail = cpu() - t1
            L = r8_lengths(puzzle, p2)
            i0 = sn["index"]
            cseq = {x[0]: x for x in ctl_seq}
            aseq = {x[0]: x for x in seq}
            d = {}
            for k in (0, 1, 2):
                if i0 + k in cseq and i0 + k in aseq:
                    d[f"defs_at_{k}"] = [aseq[i0 + k][1] - cseq[i0 + k][1], aseq[i0 + k][2] - cseq[i0 + k][2]]
            first_ctl = next(s for s in states if s["i"] == i0)
            L.update(first_change_index=i0, cpu_tail=round(tail, 3), imm_len_delta=len(sn["defs"]) - first_ctl["C_len"],
                     seq_delta=d, first_hash=rm.chash(sn["defs"]))
            res["arms"][a].update(L)
            res["arms"][a]["cpu_prefix"] = round(sn["prefix"], 3)
            res["arms"][a]["cpu"] = round(sn["prefix"] + tail, 3)
    res["cpu_total"] = round(cpu() - t00, 3)
    return res


def cmd_run(a):
    P = {p.id: p for p in load_puzzles(os.path.join(ROOT, "data/practice_puzzles.csv"))}
    ids = a.only.split(",") if a.only else SPLITS[a.split]
    out = os.path.join(ROOT, a.out)
    os.makedirs(out, exist_ok=True)
    fn = os.path.join(out, f"rows_{a.split}{a.tag}.jsonl")
    done = {json.loads(ln)["puzzle"] for ln in open(fn)} if os.path.exists(fn) else set()
    used = 0.0
    for pid in ids:
        if pid in done:
            continue
        if used >= a.cpu_chunk:
            print("chunk cap reached", flush=True)
            break
        t0, w0 = cpu(), time.time()
        r = run_puzzle(P[pid], a.split, tuple(a.arms.split(",")), a.tails)
        r["wall"] = round(time.time() - w0, 2)
        with open(fn, "a") as f:
            f.write(json.dumps(r) + "\n")
        c = cpu() - t0
        ledger({"phase": f"run_{a.split}{a.tag}", "puzzle": pid, "cpu": round(c, 2), "wall": r["wall"]})
        used += c
        print(pid, "virt", r["control"]["virtual"], "r8", r["control"]["r8_mean"],
              {k: (v["changed"], v["changed_states"]) for k, v in r["arms"].items()}, "cpu", round(c, 1), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("run")
    r.add_argument("--split", default="train")
    r.add_argument("--only")
    r.add_argument("--arms", default="A,S,P")
    r.add_argument("--tails", action="store_true")
    r.add_argument("--tag", default="")
    r.add_argument("--out", default="docs/plans/pilot3_generators-data")
    r.add_argument("--cpu-chunk", type=float, default=600)
    a = ap.parse_args()
    {"run": cmd_run}[a.cmd](a)
    ledger({"phase": "process_total", "cmd": " ".join(sys.argv[1:]), "cpu": round(cpu(), 2)})
