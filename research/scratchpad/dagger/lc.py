"""learning curve: fit on D[:k] (B only), evaluate on puzzle-split holdout of all data.
usage: lc.py pkl...  metrics: top3 hit, top1 regret (L of pol's first labelled cand - min L)"""
import sys, pickle, random, numpy as np
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
from santa import dagger
src = open('/tmp/claude-0/s/919499637705/scratchpad/dagger/train.py').read()
ns = {}
exec("import numpy as np\nwA=0.0\n" + src[src.index('def pairs'):src.index('# offline check')], ns)
def regret(rs, w):
    tot = n = 0
    for d in rs:
        if 'B' not in d: continue
        Q = d['B']['Q']
        if len(set(Q.values())) < 2: continue
        s = np.array(d['base']) + (np.array(d['X']) @ np.array(w) if w is not None else 0)
        idx = [i for i in np.argsort(s, kind='stable') if i in Q]
        tot += Q[idx[0]] - min(Q.values()); n += 1
    return tot / max(1, n)
D = [pickle.load(open(f, 'rb'))['recs'] for f in sys.argv[1:]]
allr = [d for r in D for d in r]
pids = sorted({d['pid'] for d in allr}); random.Random(0).shuffle(pids); ho = set(pids[:len(pids) // 4])
te = [d for d in allr if d['pid'] in ho]
print('holdout', ns['top3hit'](te, None), 'base regret %.3f' % regret(te, None))
for k in range(1, len(D) + 1):
    tr = [d for r in D[:k] for d in r if d['pid'] not in ho]
    X, b, w = ns['pairs'](tr, useA=False)
    wt = dagger.fit(X, b, w, lam=0.3)
    print(k, 'train states', sum('B' in d for d in tr), 'pairs', len(X),
          'top3 %.3f' % ns['top3hit'](te, wt)[0], 'regret %.3f' % regret(te, wt), flush=True)
