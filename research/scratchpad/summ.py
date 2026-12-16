import json
import sys
from collections import defaultdict

recs = [json.loads(l) for f in sys.argv[1:] for l in open(f)]
pols = list(dict.fromkeys(r["policy"] for r in recs))
ids = None
by = defaultdict(dict)
for r in recs:
    by[r["policy"]][r["id"]] = r
ids = set.intersection(*[set(by[p]) for p in pols])
fams = sorted({r["family"] for r in recs if r["id"] in ids and r["family"]})
print(f"{len(ids)} common puzzles")
hdr = f"{'policy':14s} {'total':>7s} {'sec':>6s} " + " ".join(f"{f[:6]:>7s}" for f in fams) + \
      "   lo_use  hi_use tgt_use helpers/t big_cost big_pos"
print(hdr)
for p in pols:
    rs = [by[p][i] for i in ids]
    if any(r["len"] is None for r in rs):
        print(p, "FAILED", sum(r["len"] is None for r in rs))
        continue
    tot = sum(r["len"] for r in rs)
    sec = sum(r["sec"] for r in rs) / len(rs)
    fam = [sum(r["len"] for r in rs if r["family"] == f) for f in fams]
    n = sum(r["n"] for r in rs)
    lo = sum(r["lo_use"] for r in rs) / max(1, sum(r["nlo"] for r in rs))
    hi = sum(r["hi_use"] for r in rs) / max(1, sum(r["nhi"] for r in rs))
    tg = sum(r["tgt_use"] for r in rs) / n
    hp = sum(r["helpers"] for r in rs) / n
    bc = sum(r["big_cost"] for r in rs) / len(rs)
    bp = sum(r["big_pos"] for r in rs) / len(rs)
    print(f"{p:14s} {tot:7d} {sec:6.2f} " + " ".join(f"{x:7d}" for x in fam) +
          f"   {lo:6.2f}  {hi:6.2f}  {tg:6.2f}  {hp:8.2f} {bc:8.1f} {bp:7.1f}")
