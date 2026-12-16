"""One policy on the 30 held-out scored puzzles: raw and +LNS seed 0 (30 s incl. construction).
usage: test1.py <pol> <out.json>"""
import sys, time, json
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.verify import check_program
from santa.value_lns import improve, warmup
from santa import dagger
name, out = sys.argv[1], sys.argv[2]
pol = dagger.load_pol(name=name)
res = {}
for p in load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')[17::33][:30]:
    t0 = time.time()
    prog = dagger.solve_vr(p, pol)
    raw = check_program(p, prog)
    warmup(p, prog)
    left = 30.0 - (time.time() - t0)
    if left > 0.2:
        prog = improve(p, prog, time_limit=left, seed=0)
    res[p.id] = {name: raw, name + '_lns0': check_program(p, prog)}
    print(p.id, res[p.id], flush=True)
    json.dump(res, open(out, 'w'))
print('DONE', flush=True)
