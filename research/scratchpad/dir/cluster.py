"""Hub clustering: per puzzle, greedy cover of targets by hubs h with t = k*h +- e, k <= 4096, |e| <= t * 2^-16 (and h >= 2^12)."""
import sys, math, random, statistics as st
from collections import defaultdict
sys.path.insert(0, 'src')
from santa.io import load_puzzles

def cover(T):
    T = [t for t in T if t >= 1 << 16]
    cands = set()
    for t in T:
        for p in range(1, 33):
            if t // p >= 1 << 12: cands.add(t // p); cands.add(-(-t // p))
    best = []
    left = set(T)
    def cov(h, S):
        out = []
        for t in S:
            k = max(1, (t + h // 2) // h)
            if k <= 4096 and abs(t - k * h) <= (t >> 16): out.append(t)
        return out
    sizes = []
    while left:
        h, c = max(((h, cov(h, left)) for h in cands), key=lambda x: len(x[1]), default=(0, []))
        if len(c) < 2: break
        sizes.append(len(c)); left -= set(c)
    return len(T), sizes

rng = random.Random(0)
res = defaultdict(list)
for name, P in (('practice', load_puzzles('data/practice_puzzles.csv')), ('scored', load_puzzles('data/puzzles.csv')[::3])):
    for p in P:
        fam = p.family if name == 'practice' else ('independent' if max(p.starting_values) > 40 else 'other')
        T = [t for t in p.targets if t not in p.starting_values]
        res[name + '/' + fam].append(cover(T))
        if fam in ('shared', 'other'):
            R = [rng.randrange(1 << (t.bit_length() - 1), 1 << t.bit_length()) for t in T]
            res[name + '/' + fam + '/null'].append(cover(R))
for k in sorted(res):
    n = sum(x[0] for x in res[k]); cl = [s for x in res[k] for s in x[1]]
    print(f"{k:28s} puzzles {len(res[k]):4d} targets>=16b {n:6d} in clusters {sum(cl)/max(1,n):6.1%} clusters/puzzle {len(cl)/len(res[k]):5.2f} "
          f"mean size {st.mean(cl) if cl else 0:4.1f} max {max(cl) if cl else 0} | followers (size-1 per cluster) {sum(s-1 for s in cl)/max(1,n):6.1%}")
