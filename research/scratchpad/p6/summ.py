import json, sys
from collections import defaultdict
b = json.load(open("base.json"))
runs = {t: json.load(open(f"{t}.json")) for t in sys.argv[1:]}
fams = defaultdict(lambda: defaultdict(int))
for k, r in b.items():
    F = fams[r["family"]]; F["n"] += 1
    F["v1"] += r["v1"]; F["v2"] += r["v2"]; F["v1_t"] += r["v1_t"]; F["v2_t"] += r["v2_t"]
    for t, R in runs.items():
        F[t] += R[k]["p6"]; F[t + "_t"] += R[k]["t"]; F[t + "_bad"] += (not R[k]["ok"]) + (R[k]["p6"] > r["v2"])
        F[t + "_max"] = max(F[t + "_max"], R[k]["t"])
tot = defaultdict(float)
for f, F in sorted(fams.items()):
    print(f, dict(F))
    for k, v in F.items(): tot[k] = max(tot[k], v) if k.endswith("_max") else tot[k] + v
print("TOTAL", {k: round(v, 2) for k, v in tot.items()})
