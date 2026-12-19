"""Analysis of the practice LNS screen: python3 lns_analyze.py lns_run/results.jsonl"""
import json
import sys
from collections import defaultdict

rows = [json.loads(line) for line in open(sys.argv[1])]
by = defaultdict(dict)
for r in rows:
    by[r["id"]][r["arm"]] = r
ids = sorted(by)
print("jobs", len(rows), "worker CPU total", round(sum(r["worker_cpu_s"] for r in rows), 1),
      "max", max(r["worker_cpu_s"] for r in rows), "breaches", sum(r["budget_breach"] for r in rows))
for arm in ("ctrl", "C", "modA"):
    print(arm, "before", sum(by[i][arm]["before"] for i in ids), "after", sum(by[i][arm]["after"] for i in ids))
for t in ("C", "modA"):
    d = [by[i][t]["after"] - by[i]["ctrl"]["after"] for i in ids]
    w, ti, l = sum(x < 0 for x in d), sum(x == 0 for x in d), sum(x > 0 for x in d)
    net = -sum(d)
    big = -min(d) if w else 0
    qual = l == 0 and net - big > 0
    print(f"{t} vs ctrl: W/T/L {w}/{ti}/{l} net saving {net} excl largest win {net - big} "
          f"qualifies={qual} diffs {d}")
print("\nper parent: id | ctrl before->after | C before->after | modA before->after | modA square/tsum")
for i in ids:
    b = by[i]
    print(i, "|", b["ctrl"]["before"], "->", b["ctrl"]["after"], "|", b["C"]["before"], "->", b["C"]["after"],
          "|", b["modA"]["before"], "->", b["modA"]["after"], "|", b["modA"]["stats"].get("square"),
          b["modA"]["stats"].get("tsum"))
