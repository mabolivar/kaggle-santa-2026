def peak_live(p, triples):
    starts = set(p.starting_values); seen = set(starts); T = []
    for v, op, a, b in triples:
        if v in seen: continue
        seen.add(v); T.append((v, op, a, b))
    last = {}
    for k, (v, op, a, b) in enumerate(T): last[a] = k; last[b] = k
    live = set(s for s in starts if s in last); peak = len(live)
    for k, (v, op, a, b) in enumerate(T):
        for x in {a, b}:
            if last[x] == k: live.discard(x)
        if v in last: live.add(v)
        peak = max(peak, len(live) + (0 if v in last else 1))
    return peak, len(T)
