"""Validation by program length (learned_dagger_vr128 construction) on practice[::4].
usage: val.py <tag> <pol: none|name> [alpha] [mu] [gate] [ids=val|test]"""
import sys, time, json
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.verify import check_program
from santa import dagger
tag, polname = sys.argv[1], sys.argv[2]
pol = None if polname == 'none' else dagger.load_pol(name=polname)
if pol is not None:
    if len(sys.argv) > 3: pol['alpha'] = float(sys.argv[3])
    if len(sys.argv) > 4: pol['mu'] = float(sys.argv[4])
    if len(sys.argv) > 5: pol['gate'] = float(sys.argv[5])
P = load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')[::4]
D = '/tmp/claude-0/s/919499637705/scratchpad/dagger/'
try:
    ref = json.load(open(D + 'val_base.json'))
except Exception:
    ref = None
res = {}; tot = rtot = 0; W = L = 0; T0 = time.time()
for p in P:
    t0 = time.process_time()
    prog = dagger.solve_vr(p, pol)
    check_program(p, prog)
    res[p.id] = len(prog); tot += len(prog)
    if ref:
        rtot += ref[p.id]; W += len(prog) < ref[p.id]; L += len(prog) > ref[p.id]
    print(tag, p.id, p.family, len(prog), ref[p.id] if ref else '', f'{time.process_time()-t0:.1f}s', 'tot', tot,
          'base', rtot, f'W/L {W}/{L}', flush=True)
json.dump(res, open(D + f'val_{tag}.json', 'w'))
print('FINAL', tag, polname, pol and {k: v for k, v in pol.items() if k != 'w'}, 'tot', tot, 'base', rtot,
      f'{(tot/rtot-1)*100 if rtot else 0:+.2f}%', f'W/L {W}/{L}', f'{time.time()-T0:.0f}s', flush=True)
