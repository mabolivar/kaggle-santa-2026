import sys, time
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.value_lns import improve, warmup
from santa import dagger
P = load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')
p = P[1]
tr = {}; prog = dagger.solve_vr(p, None, trace=tr)
warmup(p, prog)
t0=time.time(); imp = improve(p, prog, time_limit=5, seed=1); print('lns', len(prog), len(imp), time.time()-t0)
lab, st = dagger.hindsight(p, tr, prog, imp)
print(st); print(lab[:3])
kc = dagger.fit_ctg(tr); print('kc', kc)
for L in lab[:3]:
    t0=time.time()
    base, Q, rank = dagger.lookahead(tr, L['r'], L['n'], None, idx=[L['chosen']]+L['better'], kc=kc)
    print(f'{time.time()-t0:.1f}s', 'chosen', L['chosen'], 'better', L['better'], {i:(round(q,1), rank[i]) for i,q in Q.items()})
