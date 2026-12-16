import json, sys
rows = json.load(open(sys.argv[1]))
for T in [float(x) for x in sys.argv[2:]]:
    tot = 0; fam = {}
    for pid, L, v2, dt, err, f, tr, _ in rows:
        b = v2
        for t, u in tr:
            if t <= T: b = min(b, u)
        tot += b; fam[f] = fam.get(f, 0) + b
    print(T, tot, fam)
