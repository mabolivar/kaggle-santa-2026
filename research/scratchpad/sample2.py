import sys, time, json
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
from santa.policies import POLICIES, learned_v2, vr
POLICIES["lv2_160_128_96"] = vr(learned_v2, (160, 128, 96))
from santa.verify import check_program
from santa.virtual_registers import STATS
P = load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')
v11 = load_submission('/home/user/kaggle-santa-2026/submissions/v11_pr.csv')
sample = [P[i] for i in range(10, 1000, 50)]   # 20 held-out ids (none end in 37/73)
names = sys.argv[1].split(',')
tot = {n: 0 for n in names}; tt = {n: 0.0 for n in names}; win = {n: 0 for n in names}
vt = 0
for p in sample:
    vt += len(v11[p.id]); row = [p.id, len(v11[p.id])]
    for n in names:
        before = dict(STATS); t = time.time(); prog = POLICIES[n](p); check_program(p, prog); dt = time.time() - t
        tot[n] += len(prog); tt[n] += dt; win[n] += len(prog) < len(v11[p.id]); row.append((len(prog), round(dt, 1), ''.join(k[0] for k in STATS if STATS[k] != before[k])))
    print(*row, flush=True)
print('v11', vt)
for n in names: print(n, tot[n], f'{tt[n]/len(sample):.1f}s/puzzle', 'wins', win[n], flush=True)
