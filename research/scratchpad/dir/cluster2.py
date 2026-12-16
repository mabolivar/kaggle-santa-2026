"""Components of the relation graph: edge (t,u) between targets when rel2(t,u) >= 16 (q*t - p*u = e, small q, e)."""
import sys, math, statistics as st
from collections import defaultdict
sys.path.insert(0, 'src'); sys.path.insert(0, 'scripts')
from santa.io import load_puzzles
from structure_scan import rel2
res = defaultdict(list)
for name, P in (('practice', load_puzzles('data/practice_puzzles.csv')), ('scored', load_puzzles('data/puzzles.csv'))):
    for p in P:
        fam = p.family if name == 'practice' else ('independent' if max(p.starting_values) > 40 else 'other')
        if fam in ('independent', 'tiny'): continue
        T = [t for t in p.targets if t not in p.starting_values and t > 1]
        par = {t: t for t in T}
        def f(x):
            while par[x] != x: par[x] = par[par[x]]; x = par[x]
            return x
        for i, t in enumerate(T):
            for u in T[i + 1:]:
                if rel2(t, u) >= 16: par[f(t)] = f(u)
        comp = defaultdict(list)
        for t in T: comp[f(t)].append(t)
        res[name + '/' + fam].append((len(T), sorted((len(c) for c in comp.values() if len(c) > 1), reverse=True)))
for k in sorted(res):
    n = sum(x[0] for x in res[k]); cl = [s for x in res[k] for s in x[1]]
    big = sum(1 for x in res[k] if x[1] and x[1][0] >= 5)
    print(f"{k:24s} puzzles {len(res[k]):4d} targets {n:6d} in components {sum(cl)/n:6.1%} followers {sum(s-1 for s in cl)/n:6.1%} "
          f"components/puzzle {len(cl)/len(res[k]):4.2f} mean size {st.mean(cl):4.1f} size>=5: {sum(1 for s in cl if s>=5)} holding {sum(s for s in cl if s>=5)/n:5.1%}; puzzles with a component >=5: {big}")
