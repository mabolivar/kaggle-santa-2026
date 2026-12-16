"""Fit the residual ranker on aggregated DAgger data.
usage: train.py <name> <lam> <wA> <pkl> [pkl ...]   -> adds entry <name> to dagger_weights.json"""
import sys, json, pickle, os, random
import numpy as np
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
from santa import dagger
name, lam, wA = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
recs = []
for f in sys.argv[4:]:
    recs += pickle.load(open(f, 'rb'))['recs']


def pairs(rs, useA=True, useB=True):
    X, b, w = [], [], []
    for d in rs:
        Xd, base = np.array(d['X']), d['base']
        if useB and 'B' in d:
            Q = d['B']['Q']; ks = sorted(Q)
            for i in ks:
                for j in ks:
                    if Q[i] < Q[j] - 1e-9:
                        X.append(Xd[j] - Xd[i]); b.append(base[j] - base[i]); w.append(min(Q[j] - Q[i], 3) / len(ks))
        if useA and 'A' in d:
            c = d['A']['chosen']
            for i in d['A']['better']:
                X.append(Xd[c] - Xd[i]); b.append(base[c] - base[i]); w.append(wA * d['A']['w'])
    return X, b, w


def top3hit(rs, w):
    hit = n = 0
    for d in rs:
        if 'B' not in d: continue
        Q = d['B']['Q']
        if len(set(Q.values())) < 2: continue
        Xd, base = np.array(d['X']), np.array(d['base'])
        s = base + (Xd @ np.array(w) if w is not None else 0)
        idx = [i for i in np.argsort(s, kind='stable') if i in Q]
        best = min(Q.values())
        n += 1; hit += any(Q[i] == best for i in idx[:3])
    return hit / max(1, n), n


# offline check: split by puzzle
pids = sorted({d['pid'] for d in recs}); random.Random(0).shuffle(pids)
ho = set(pids[: len(pids) // 4])
tr = [d for d in recs if d['pid'] not in ho]; te = [d for d in recs if d['pid'] in ho]
X, b, w = pairs(tr)
wt = dagger.fit(X, b, w, lam=lam)
print('pairs', len(X), 'holdout top3 (among labelled) base %.3f (n=%d)' % top3hit(te, None), 'new %.3f' % top3hit(te, wt)[0])
X, b, w = pairs(recs)
wt = dagger.fit(X, b, w, lam=lam)
print('all pairs', len(X), 'A', sum(1 for d in recs if 'A' in d), 'B', sum(1 for d in recs if 'B' in d))
print('w', {k: round(v, 3) for k, v in zip(dagger.FEAT, wt)})
path = dagger.WEIGHTS_PATH
W = json.load(open(path)) if os.path.exists(path) else {}
W[name] = dict(w=wt, alpha=1.0, M=10, gate=0.0, mu=0.0, lam=lam, wA=wA, n=len(recs))
W.setdefault('selected', name)
json.dump(W, open(path, 'w'), indent=1)
