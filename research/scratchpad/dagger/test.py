"""Final test on 30 held-out scored puzzles (puzzles.csv[17::33][:30]); interleaved per puzzle.
usage: test.py <polname> <part> <nparts> <out.json>
per puzzle: base = learned_v2_vr128 raw, base+LNS (30 s total incl. construction, seed 0),
            new  = learned_dagger_vr128 raw, new+LNS (same)."""
import sys, time, json
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
from santa.verify import check_program
from santa.value_lns import improve, warmup
from santa import dagger
polname, part, nparts, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
pol = dagger.load_pol(name=polname)
PZ = load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')[17::33][:30][part::nparts]
v12 = load_submission('/home/user/kaggle-santa-2026/submissions/v12.csv')
res = {}; tot = dict(v12=0, base=0, new=0, base_lns=0, new_lns=0)
for p in PZ:
    row = dict(v12=check_program(p, v12[p.id]))
    for tag, pl in (('base', None), ('new', pol)) if len(res) % 2 == 0 else (('new', pol), ('base', None)):
        t0 = time.time()
        prog = dagger.solve_vr(p, pl)
        row[tag] = check_program(p, prog)
        warmup(p, prog)
        left = 30.0 - (time.time() - t0)
        if left > 0.2:
            prog = improve(p, prog, time_limit=left, seed=0)
        row[tag + '_lns'] = check_program(p, prog)
    res[p.id] = row
    for k in tot: tot[k] += row[k]
    print(p.id, row, 'tot', tot, flush=True)
    json.dump(res, open(out, 'w'))
print('DONE', tot, flush=True)
