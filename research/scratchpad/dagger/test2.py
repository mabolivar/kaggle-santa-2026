"""Held-out test: 30 scored puzzles (puzzles.csv[17::33][:30]), policy A vs policy B, interleaved per puzzle.
usage: test2.py <polA> <polB> <part> <nparts> <out.json>
per puzzle and policy: raw construction, +LNS seed 0 and seed 1 (each: 30 s wall clock incl. construction)."""
import sys, time, json
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.verify import check_program
from santa.value_lns import improve, warmup
from santa import dagger
pa, pb, part, nparts, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
pols = {pa: dagger.load_pol(name=pa), pb: dagger.load_pol(name=pb)}
PZ = load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')[17::33][:30][part::nparts]
res = {}
for j, p in enumerate(PZ):
    row = {}
    order = [pa, pb] if j % 2 == 0 else [pb, pa]
    for seed in (0, 1):
        for tag in order:
            t0 = time.time()
            prog = dagger.solve_vr(p, pols[tag])
            row[tag] = check_program(p, prog)
            warmup(p, prog)
            left = 30.0 - (time.time() - t0)
            if left > 0.2:
                prog = improve(p, prog, time_limit=left, seed=seed)
            row[f'{tag}_lns{seed}'] = check_program(p, prog)
        order = order[::-1]
    res[p.id] = row
    print(p.id, row, flush=True)
    json.dump(res, open(out, 'w'))
print('DONE', flush=True)
