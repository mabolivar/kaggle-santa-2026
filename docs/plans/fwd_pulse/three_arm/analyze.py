"""Analysis of the three-arm wave: python3 analyze.py run/results.jsonl"""
import json
import sys
from collections import defaultdict

rows = [json.loads(line) for line in open(sys.argv[1])]
by = defaultdict(dict)
for r in rows:
    by[r["id"]][r["arm"]] = r
ids = sorted(by)
CPS = ("1.0", "2.0", "5.0", "15.0", "30.0")
print("jobs", len(rows), "worker CPU total", round(sum(r["worker_cpu_s"] for r in rows), 2),
      "max", max(r["worker_cpu_s"] for r in rows), "breaches", sum(r["budget_breach"] for r in rows),
      "replay bad", sum(not (r["replay_ok"] and r["seed_replay_ok"]) for r in rows),
      "B/C seed mismatch", sum(by[i]["B"]["seed_program"] != by[i]["C"]["seed_program"] for i in ids))
print("\ninitial (replayed) writes and init CPU")
for arm in "ABC":
    print(arm, sum(by[i][arm]["seed_replay_U"] for i in ids),
          [by[i][arm]["seed_replay_U"] for i in ids],
          "init cpu max", max(by[i][arm]["calibration_cpu_s"] for i in ids))
print("\ntotals by checkpoint")
for arm in "ABC":
    print(arm, [sum(by[i][arm]["checkpoints"][c] for i in ids) for c in CPS])


def pair(x, y):
    for c in CPS:
        d = [by[i][x]["checkpoints"][c] - by[i][y]["checkpoints"][c] for i in ids]
        w, t, l = sum(v < 0 for v in d), sum(v == 0 for v in d), sum(v > 0 for v in d)
        print(f"  {x}-{y} @{c}: W/T/L {w}/{t}/{l} sum {sum(d)} excl largest win "
              f"{sum(d) - min(d) if w else sum(d)} diffs {d}")


for x, y in (("B", "A"), ("C", "A"), ("C", "B")):
    pair(x, y)
print("\nper parent 30 s (A, B, C) and join")
for i in ids:
    c = by[i]["C"]
    j = c["join"]
    final_join = any(u == c["U"] for t, u in j["join_events"])   # strict improvements: each value once
    print(i, [by[i][a]["U"] for a in "ABC"], "seed", [by[i][a]["seed_U"] for a in "ABC"],
          "probes", j["stats"].get("probes", 0), "join improvements",
          j["stats"].get("verified_improvements", 0), "join cpu", j["join_cpu_s"], "final from join", final_join,
          "recipesB", by[i]["B"]["recipes_b"])
