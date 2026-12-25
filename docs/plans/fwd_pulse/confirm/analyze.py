"""python3 analyze.py run/results.jsonl : paired ctrl vs modA confirmation summary"""
import json
import sys

d = {}
rows = [json.loads(line) for line in open(sys.argv[1])]
for r in rows:
    d[(r["id"], r["arm"])] = r
ids = sorted({i for i, _ in d})
pairs = [i for i in ids if (i, "ctrl") in d and (i, "modA") in d]
diff = {i: d[(i, "ctrl")]["after"] - d[(i, "modA")]["after"] for i in pairs}   # >0: modA better
before = sum(d[(i, "ctrl")]["before"] for i in pairs)
c_after = sum(d[(i, "ctrl")]["after"] for i in pairs)
m_after = sum(d[(i, "modA")]["after"] for i in pairs)
w = sum(v > 0 for v in diff.values())
t = sum(v == 0 for v in diff.values())
lo = sum(v < 0 for v in diff.values())
net = sum(diff.values())
big = max(diff.values()) if w else 0
print("rows", len(rows), "A", sum(1 for k in d if k[1] == "A"), "pairs", len(pairs))
print("CPU total", round(sum(r.get("worker_cpu_s", 0) for r in rows), 1),
      "max A", max((r["worker_cpu_s"] for r in rows if r["arm"] == "A"), default=None),
      "max LNS", max((r["worker_cpu_s"] for r in rows if r["arm"] != "A"), default=None),
      "breaches", sum(bool(r.get("budget_breach")) for r in rows))
print(f"A before {before}; ctrl after {c_after}; modA after {m_after}")
print(f"modA vs ctrl: W/T/L {w}/{t}/{lo}; net saving {net}; excluding largest win {net - big}; "
      f"largest regression {-min(diff.values()) if lo else 0}")
for b in range(0, len(pairs), 12):
    g = pairs[b:b + 12]
    print(f"  batch {b // 12 + 1}: net {sum(diff[i] for i in g)} W/T/L "
          f"{sum(diff[i] > 0 for i in g)}/{sum(diff[i] == 0 for i in g)}/{sum(diff[i] < 0 for i in g)}")
print("diffs", [diff[i] for i in pairs])
