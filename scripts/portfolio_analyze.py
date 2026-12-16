import json, glob, itertools, os
R = {}
for f in sorted(glob.glob("report/portfolio_runs/*.jsonl")):
    R[os.path.basename(f)[:-6]] = {json.loads(l)["id"]: json.loads(l) for l in open(f)}
ids = sorted(R["default"])
full = {k: v for k, v in R.items() if len(v) == len(ids)}
d = sum(R["default"][i]["len"] for i in ids)
print(f"{'setting':10} {'total':>6} {'vs def':>7} {'s/puz':>6}")
for k, v in full.items():
    t = sum(v[i]["len"] for i in ids)
    print(f"{k:10} {t:6} {100*(t/d-1):+6.1f}% {sum(v[i]['t'] for i in ids)/len(ids):6.1f}")
def mn(S): return sum(min(full[k][i]["len"] for k in S) for i in ids)
allm = mn(list(full)); print("min of all", allm, f"{100*(allm/d-1):+.2f}%")
S = ["default"]
for _ in range(4):
    c = min((k for k in full if k not in S), key=lambda k: mn(S + [k]))
    S.append(c); print("greedy", S, mn(S), f"{100*(mn(S)/d-1):+.2f}%")
