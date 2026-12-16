"""Offline ranking test: which ranker picks the exact-best first-step decomposition?

Index/fit on train.pkl (practice P[2::4]); evaluate on eval.pkl (practice P[0::4]); no puzzle overlap.
"""
import sys, math, pickle, time
import numpy as np
from scipy.spatial import cKDTree
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
from santa.pair_oracle import FastPlanner, CostModel, DEFAULT_W, features
from santa.solver import Planner

D = '/tmp/claude-0/s/919499637705/scratchpad/darp/'
KINDS = ['add', 'sub', 'mul0', 'mulr', 'mulsub', 'dbl', 'inc']
model = CostModel(DEFAULT_W)


def build(rows):
    X, Y, HK, LK, inst, pid = [], [], [], [], [], []
    for ii, r in enumerate(rows):
        S, L, n = set(r['Sl']), r['L'], r['n']
        hp = Planner(S, L, budget=1)
        lp = FastPlanner(S, L, budget=1, model=model, P=hp.P)
        Sl, lb = r['Sl'], hp.logbase
        ln = math.log2(n + 1)
        for (kind, a, ch, c0), y in zip(r['C'], r['y']):
            f = [0.0] * len(KINDS)
            f[KINDS.index(kind)] = 1.0
            f += [math.log2(a) / ln if a else 0.0, len(ch)]
            inS = inP = oth = srel = mrel = snear = sdiv = 0.0
            for c in ch:
                if c in S:
                    inS += 1
                elif c in hp.P:
                    inP += 1
                else:
                    oth += 1
                    fe = features(c, Sl, lb)
                    srel += fe[1]; mrel = max(mrel, fe[1]); snear += fe[3]; sdiv += fe[4]
            f += [inS, inP, oth, srel, mrel, snear, sdiv, math.log2(len(Sl)), lb / 64, ln / lb]
            X.append(f); Y.append(y)
            HK.append(c0 + sum(hp.h(c) for c in ch))
            LK.append(c0 + sum(lp.h(c) for c in ch))
            inst.append(ii); pid.append(r['pid'])
    return (np.array(X), np.array(Y, float), np.array(HK), np.array(LK), np.array(inst), np.array(pid))


def evaluate(name, score, Y, inst, rows, keep):
    t1 = t3 = reg = cnt = 0
    for ii in keep:
        idx = np.flatnonzero(inst == ii)
        y, s = Y[idx], score[idx]
        order = np.argsort(s, kind='stable')
        best = y.min()
        cnt += 1
        t1 += y[order[0]] == best
        t3 += (y[order[:3]] == best).any()
        reg += y[order[0]] - best
    print(f'{name:28s} top1 {t1/cnt:6.1%}  top3 {t3/cnt:6.1%}  regret {reg/cnt:5.2f}  (n={cnt})')


tr, ev = pickle.load(open(D + 'train.pkl', 'rb')), pickle.load(open(D + 'eval.pkl', 'rb'))
Xtr, Ytr, _, _, Itr, Ptr = build(tr['rows'])
Xev, Yev, HKev, LKev, Iev, Pev = build(ev['rows'])

# evaluable instances: best label exact, and candidates are not all tied
keep = []
for ii, r in enumerate(ev['rows']):
    y, ex = np.array(r['y']), np.array(r['ex'])
    if ex[y == y.min()].any() and (y > y.min()).any():
        keep.append(ii)
print('train instances', len(tr['rows']), 'cands', len(Ytr), '| eval instances', len(ev['rows']),
      'kept', len(keep), 'cands', len(Yev))
print('labelling throughput (train): %.0f instances/h, %.0f candidate labels/h on 1 core' %
      (len(tr['rows']) / tr['secs'] * 3600, len(Ytr) / tr['secs'] * 3600))
yb = [min(r['y']) for r in ev['rows']]
print('eval best-label distribution:', {k: yb.count(k) for k in sorted(set(yb))})

mu, sd = Xtr.mean(0), Xtr.std(0) + 1e-9
Ztr, Zev = (Xtr - mu) / sd, (Xev - mu) / sd
A = np.c_[np.ones(len(Xtr)), Xtr]
w = np.linalg.lstsq(A, Ytr, rcond=None)[0]
lin = np.c_[np.ones(len(Xev)), Xev] @ w

tree = cKDTree(Ztr)
rng = np.random.default_rng(0)
evaluate('Planner h (current v2)', HKev, Yev, Iev, ev['rows'], keep)
evaluate('learned h-hat (DEFAULT_W)', LKev, Yev, Iev, ev['rows'], keep)
evaluate('linear ranker, new feats', lin, Yev, Iev, ev['rows'], keep)
evaluate('random', rng.random(len(Yev)), Yev, Iev, ev['rows'], keep)
for k in (5, 20):
    dist, nb = tree.query(Zev, k=k)
    knn = Ytr[nb].mean(1)
    evaluate(f'kNN retrieval k={k}', knn, Yev, Iev, ev['rows'], keep)
    # DARP-lite: per-neighbour prediction y_j + g(x_q - x_j), g linear, averaged.
    # g fitted on train pairs (i, neighbour j from a different puzzle).
    dtr, ntr = tree.query(Ztr, k=k + 30)
    pi, pj = [], []
    for i in range(len(Ztr)):
        js = [j for j in ntr[i] if Ptr[j] != Ptr[i]][:k]
        pi += [i] * len(js); pj += js
    pi, pj = np.array(pi), np.array(pj)
    dX = Ztr[pi] - Ztr[pj]
    g = np.linalg.lstsq(np.c_[np.ones(len(dX)), dX], Ytr[pi] - Ytr[pj], rcond=None)[0]
    darp = (Ytr[nb] + (np.c_[np.ones(len(Zev) * k), (Zev[:, None, :] - Ztr[nb]).reshape(-1, Ztr.shape[1])]
                       @ g).reshape(len(Zev), k)).mean(1)
    evaluate(f'DARP-lite k={k} (linear diff)', darp, Yev, Iev, ev['rows'], keep)
    evaluate(f'kNN k={k} + linear (blend)', 0.5 * knn + 0.5 * lin, Yev, Iev, ev['rows'], keep)
