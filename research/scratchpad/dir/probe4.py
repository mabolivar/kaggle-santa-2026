"""Sample probe: for targets with private cone >= 5, is there a derivation with exactly 4 new values from W
(all other program values)? Forms checked: (A) t = (x o x') o c, x,x' in P1; (B) t = x o (p o c), x,p in P1.
Not checked: pure chain ((p o c) o c') o c''.  usage: probe4.py out.json name progs[:suffix] nsample"""
import sys, json, random, time
import numpy as np
sys.path.insert(0, 'scripts'); sys.path.insert(0, 'src')
import decompose as D
from santa.io import load_puzzles, load_submission

def pair(t_arr, P1, L):
    """bool per element of t_arr: exists x, x' in P1 with x o x' == t."""
    hit = np.zeros(len(t_arr), bool)
    f = P1.astype(np.float64)
    for k, y in enumerate(t_arr):
        y = int(y)
        c = y - P1; c = c[c > 0]
        if D.isin(c, P1).any(): hit[k] = True; continue
        if D.isin(P1 + y, P1).any(): hit[k] = True; continue       # x - x' = y
        d = P1[(P1 > 1) & (y % P1 == 0)]
        if len(d) and D.isin(y // d, P1).any(): hit[k] = True; continue
        ok = f * y <= L
        if ok.any() and D.isin(P1[ok] * y, P1).any(): hit[k] = True
    return hit

def probe(t, Wset, L):
    W = np.array(sorted(Wset), dtype=np.int64)
    P1 = D.one_op(W, L)
    ta = np.array([t], dtype=np.int64)
    X1 = D.inv(ta, W, L)
    X1 = X1[~D.isin(X1, P1)]
    if pair(X1, P1, L).any():
        return 'A'
    Z = D.inv(ta, P1, L)                       # t = x o z, x in P1
    for i in range(0, len(Z), 20000):
        Y = D.inv(Z[i:i + 20000], W, L)        # z = p o c
        if D.isin(Y, P1).any():
            return 'B'
    return None

out, name, path, ns = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
suf = ''
if ':' in path: path, suf = path.split(':')
progs = load_submission(path) if path.endswith('.csv') else json.load(open(path))
ids = json.load(open('/tmp/claude-0/s/919499637705/scratchpad/sb/subset.json'))
P = {p.id: p for p in load_puzzles('data/puzzles.csv')}
cands = []
for pid in ids:
    p = P[pid]; rec, order, S, T, curve = D.lift(p, [tuple(i) for i in progs[pid + suf]])
    full = D.closure(rec, S, T)
    for t in sorted(T):
        rest = D.closure(rec, S, T - {t})
        if len(full) - len(rest) >= 5:
            cands.append((pid, t, len(full) - len(rest), rest | S))
random.Random(0).shuffle(cands)
res = []
for pid, t, pc, W in cands[:ns]:
    t0 = time.time(); h = probe(t, W, P[pid].value_limit)
    res.append(dict(id=pid, bits=t.bit_length(), pc=pc, nW=len(W), hit=h, sec=round(time.time() - t0, 1)))
    print(name, res[-1], flush=True)
    json.dump(res, open(out, 'w'))
