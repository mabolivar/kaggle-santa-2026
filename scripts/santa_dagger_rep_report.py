#!/usr/bin/env python3
"""D2: tables for the results file (offline).  python scripts/santa_dagger_rep_report.py RESCORE_DIR OUT.json"""
import json
import sys
from pathlib import Path

import numpy as np

rows = [json.loads(l) for l in open(Path(sys.argv[1]) / "rescore_rows.jsonl")]
ids = [r["puzzle"] for r in rows]
ARMS = ("anchor", "bc", "static", "dagger", "direct_expert")
val = {}   # (seed, arm, metric) -> {puzzle: value}
for r in rows:
    for v in r["vectors"]:
        for seed, arm, ph in v["who"]:
            for m, x in (("squeeze", v["squeeze"]["len"]), ("schedule_squeeze", v["schedule_squeeze"]["len"]), ("virtual", v["virtual"])):
                val.setdefault((seed, arm, m), {})[r["puzzle"]] = x


def pair(seed, a, b, m, drop=()):
    A, B = val[(seed, a, m)], val[(seed, b, m)]
    ii = [i for i in ids if i in A and i in B and i not in drop]
    d = np.array([B[i] - A[i] for i in ii], float)
    rng = np.random.default_rng(0)
    bs = [d[rng.integers(0, len(d), len(d))].sum() for _ in range(5000)]
    return {"n": len(d), "W": int((d > 0).sum()), "T": int((d == 0).sum()), "L": int((d < 0).sum()), "savings": float(d.sum()),
            "boot95": [round(float(np.percentile(bs, 2.5)), 1), round(float(np.percentile(bs, 97.5)), 1)],
            "largest_win": [ii[int(np.argmax(d))], float(d.max())], "largest_loss": [ii[int(np.argmin(d))], float(d.min())]}


out = {"n_puzzles": len(ids), "totals": {}, "pairs": {}, "per_puzzle": {}, "fits": {}, "cpu": {}}
for seed in ("seed0", "seed1"):
    for arm in ARMS:
        if (seed, arm, "squeeze") in val:
            vv = val[(seed, arm, "squeeze")]
            out["totals"][f"{seed}/{arm}"] = {m: sum(val[(seed, arm, m)][i] for i in vv) for m in ("squeeze", "schedule_squeeze", "virtual")} | {"n": len(vv)}
    for m in ("squeeze", "schedule_squeeze", "virtual"):
        for a, b in (("dagger", "static"), ("dagger", "anchor"), ("static", "anchor"), ("bc", "anchor"), ("dagger", "bc")):
            out["pairs"][f"{seed}/{m}/{a}_vs_{b}"] = pair(seed, a, b, m)
            out["pairs"][f"{seed}/{m}/{a}_vs_{b}/no0113"] = pair(seed, a, b, m, drop=("practice_0113",))
for i in ids:
    out["per_puzzle"][i] = {f"{s}/{a}": [val[(s, a, "squeeze")][i], val[(s, a, "schedule_squeeze")][i], val[(s, a, "virtual")][i]]
                            for s in ("seed0", "seed1") for a in ARMS if (s, a, "squeeze") in val and i in val[(s, a, "squeeze")]}
# allocator-swap diagnostics
n = fit_new = better = worse = errs = 0
used = {}
for r in rows:
    for v in r["vectors"]:
        n += 1
        a, b = v["squeeze"]["len"], v["schedule_squeeze"]["len"]
        errs += (a is None) + (b is None)
        better += b < a
        worse += b > a
        u = v["schedule_squeeze"]["info"]["used"] if "info" in v["schedule_squeeze"] else "error"
        used[u] = used.get(u, 0) + 1
        out["fits"].setdefault("eval_vs_squeeze_mismatch", 0)
        out["fits"]["eval_vs_squeeze_mismatch"] += int(any(e != a for e in v["eval_physical"]))
out["fits"].update(n_vectors=n, schedule_shorter=better, schedule_longer=worse, allocator_errors=errs, used=used)
out["cpu"] = {"replay_total": round(sum(r["cpu"] for r in rows), 1), "standalone_build": round(sum(r["standalone_build_cpu"] for r in rows), 1),
              "squeeze_alloc": round(sum(v["squeeze"]["cpu"] for r in rows for v in r["vectors"]), 1),
              "schedule_squeeze_alloc": round(sum(v["schedule_squeeze"]["cpu"] for r in rows for v in r["vectors"]), 1)}
json.dump(out, open(sys.argv[2], "w"), indent=1)
for k, v in out["totals"].items():
    print(k, v)
for k, v in out["pairs"].items():
    if k.split("/")[1] in ("squeeze", "schedule_squeeze", "virtual") and ("dagger_vs_static" in k or "dagger_vs_anchor" in k):
        print(k, v["W"], v["T"], v["L"], v["savings"], v["boot95"], v["largest_win"])
print(out["fits"], out["cpu"])
