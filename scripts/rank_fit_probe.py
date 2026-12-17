#!/usr/bin/env python3
"""Phase-2 cross-fitted feasibility probe (plan: "if only hindsight wins, allow a cheap cross-fitted linear
feasibility probe on training folds only, and apply the same gate to its out-of-fold decisions").

Spec frozen on PR #1 (issuecomment-7814677127) before running:
  data      R3 physical_len rollout rows (teacher R3, task plan, scope rollout), train only, forked candidates only
  model     LinearRanker (dagger.fit, lam=1, T=1); no CatBoost
  features  the 13 R3 pre-decision features; labels empirical with min_gap=1
  folds     leave one puzzle out; pick = out-of-fold argmin over forked candidates, scored fork - anchor physical
  gate      >= 5 puzzles net shorter and total still shorter with the largest winner dropped
  null      200 within-state shuffles of non-anchor fork outcomes (picks fixed)

  python3 scripts/rank_fit_probe.py --rows /home/user/wt2/exchange/rank_plans_rows_v1.jsonl --out <json>
"""
from __future__ import annotations

import argparse
import collections
import json
import random
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from santa import rank_fit as rf  # noqa: E402
from santa import rank_manifest as rm  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rows", required=True)
    ap.add_argument("--manifest", default="/home/user/wt2/rank_manifest.json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--null", type=int, default=200)
    a = ap.parse_args()
    rows = [r for r in rm.read_rows(a.rows) if r["units"] == "physical_len" and r["split"] == "train"]
    rf.check_rows(rows, rf.load_manifest(a.manifest))
    states = collections.defaultdict(dict)
    for r in rows:
        states[(r["puzzle"], r["state"])][r["action"]] = r
    puzzles = sorted({p for p, _ in states})
    picks, wnorm, changed = {}, {}, 0
    for P in puzzles:
        train = [r for r in rows if r["puzzle"] != P]
        ex = rf.empirical_queries(train, "R3", "plan", scope="rollout", split="train", min_gap=1.0)
        m = rf.LinearRanker().fit(ex)
        wnorm[P] = float(np.linalg.norm(m.w))
        for (p, s), acts in states.items():
            if p != P:
                continue
            names = sorted(acts)
            phi = np.array([acts[n]["features"] for n in names], float)
            base = np.array([acts[n]["base"] for n in names], float)
            k = int(np.argmin(m.score(phi, base)))
            ob = [acts[n].get("base_orig", acts[n]["base"]) for n in names]   # anchor = original slot 0
            anc = names[int(np.argmin(ob))]
            picks[(p, s)] = (names[k], anc)
            changed += names[k] != anc

    def per_puzzle(outcome):
        d = collections.defaultdict(float)
        for (p, s), (pick, anc) in picks.items():
            d[p] += outcome[(p, s)][pick] - outcome[(p, s)][anc]
        return d

    real = {k: {n: r["ub"] for n, r in v.items()} for k, v in states.items()}
    d = per_puzzle(real)
    tot = sum(d.values())
    wins = sorted((v for v in d.values() if v < 0))
    drop = tot - (wins[0] if wins else 0.0)
    gate = len(wins) >= 5 and drop < 0
    rng = random.Random(0)
    null = []
    for _ in range(a.null):
        sh = {}
        for k, v in real.items():
            anc = picks[k][1]
            alts = [n for n in v if n != anc]
            vals = [v[n] for n in alts]
            rng.shuffle(vals)
            sh[k] = dict(zip(alts, vals), **{anc: v[anc]})
        null.append(sum(per_puzzle(sh).values()))
    res = {"spec": "issuecomment-7814677127", "rows": len(rows), "states": len(states), "puzzles": len(puzzles),
           "decisions_changed": changed, "w_norm_mean": round(float(np.mean(list(wnorm.values()))), 4),
           "per_puzzle": {p: d[p] for p in puzzles}, "total": tot,
           "wins": len(wins), "losses": sum(v > 0 for v in d.values()), "total_drop_largest_win": drop,
           "gate_pass": gate, "null_mean": float(np.mean(null)),
           "null_p_le_real": float(np.mean([x <= tot for x in null]))}
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({k: v for k, v in res.items() if k != "per_puzzle"}, indent=1))


if __name__ == "__main__":
    main()
