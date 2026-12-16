import sys, time
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.pair_oracle import learned_v2
from santa.virtual_registers import vr
from santa import dagger
P = load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')
base = vr(learned_v2, (128, 96))
for p in P[1::20][:10]:
    t0=time.process_time(); a = base(p); t1=time.process_time()
    tr = {}; b = dagger.solve_vr(p, None, trace=tr); t2=time.process_time()
    c = dagger.solve(p, None); d = learned_v2(p)
    nd = sum(len(r['decs']) for r in tr['rec'])
    print(p.id, p.family, len(a), len(b), a == b, len(c), len(d), c == d, 'R', tr['R'], 'rounds', len(tr['rec']), 'decs', nd, f'{t1-t0:.1f}s {t2-t1:.1f}s', flush=True)
