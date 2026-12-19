"""Paired analysis of the CG-1 screen (results.jsonl -> text)."""
import json
import sys

rows = [json.loads(l) for l in open(sys.argv[1])]
cfg = json.load(open(sys.argv[2]))
ids = cfg["ids"]
R = {(r["id"], r["arm"]): r for r in rows if not r.get("incomplete")}
arms = ["lns", "fixed", "adaptive"]
print("| ID | control | lns | fixed | adaptive |")
print("|---|---|---|---|---|")
tot = {a: 0 for a in arms}
base = 0
for i in ids:
    b = R[(i, "lns")]["before"]
    base += b
    vals = [R[(i, a)]["after"] for a in arms]
    for a, v in zip(arms, vals):
        tot[a] += v
    print(f"| {i[-4:]} | {b} | " + " | ".join(map(str, vals)) + " |")
print(f"| **Total** | {base} | " + " | ".join(str(tot[a]) for a in arms) + " |")


def pair(x, y):
    d = [R[(i, y)]["after"] - R[(i, x)]["after"] for i in ids]   # positive: x saves vs y
    w = sum(v > 0 for v in d); t = sum(v == 0 for v in d); l = sum(v < 0 for v in d)
    net = sum(d)
    ex = net - max(d) if max(d) > 0 else net
    reg = -min(d) if min(d) < 0 else 0
    return net, w, t, l, ex, reg


print()
print("| Comparison | Saved by first | W/T/L | Excluding strongest win | Largest regression |")
print("|---|---|---|---|---|")
for x, y in [("adaptive", "lns"), ("adaptive", "fixed"), ("fixed", "lns")]:
    net, w, t, l, ex, reg = pair(x, y)
    print(f"| {x} vs {y} | {net} | {w}/{t}/{l} | {ex} | {reg} |")
net, w, t, l, ex, reg = pair("adaptive", "lns")
pct = net / tot["lns"] * 100
n2, w2, t2, l2, ex2, _ = pair("adaptive", "fixed")
print()
print(f"adaptive saves {net} vs lns ({pct:.2f}% of lns total {tot['lns']}); "
      f"gates: >=3% {pct >= 3}, >=3 wins {w >= 3}, beats fixed {n2 > 0}, "
      f"positive excl strongest win vs lns {ex > 0} vs fixed {ex2 > 0}")
print()
cpu = {a: [R[(i, a)]["worker_cpu_s"] for i in ids] for a in arms}
for a in arms:
    print(f"{a}: CPU total {sum(cpu[a]):.1f} s, max {max(cpu[a]):.1f} s, breaches "
          f"{sum(R[(i, a)]['budget_breach'] for i in ids)}")
for a in ["fixed", "adaptive"]:
    keys = ["windows", "windows_attempted", "windows_improved", "writes_saved", "oracle_calls",
            "masks_evaluated", "feasible_masks", "feasible_oracle", "alloc_or_sim_fail", "proposals",
            "lp_solves", "priced_out"]
    s = {k: sum(R[(i, a)]["stats"].get(k, 0) for i in ids) for k in keys}
    print(a, s)
print("total CPU", round(sum(sum(v) for v in cpu.values()), 1), "rows", len(rows),
      "incomplete", sum(1 for r in rows if r.get("incomplete")))
