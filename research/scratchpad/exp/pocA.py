import sys, time, json
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
from santa.verify import check_program
from santa import bd_mitm, virtual_registers as vr, value_lns
from santa.cheapest_next import solve as v2
P = {p.id: p for p in load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')}
T = float(sys.argv[1])
pol = lambda q: v2(q, budget=300, score_budget=100, beam=3)
for pid in sys.argv[2:]:
    p = P[pid]; row = dict(id=pid)
    t = time.time(); a = pol(p); check_program(p, a); row['v2_48'] = len(a); row['s48'] = round(time.time() - t, 1)
    for R in (72, 96, 128):
        info = {}; t = time.time()
        try:
            b = vr.plan_virtual(p, pol, R, info)
        except Exception as e:
            row[f'v2_{R}'] = repr(e)[:60]; continue
        if b is not None: check_program(p, b)
        row[f'v2_{R}'] = (info.get('values'), len(b) if b else None, 'fit' if info.get('exact_fit') else 'belady'); row[f's{R}'] = round(time.time() - t, 1)
        if R == 96 and b is not None and T > 0:
            q = value_lns.improve(p, a, T); row['lns_on_48'] = len(q)
            q = value_lns.improve(p, b, T); row['lns_on_96'] = len(q)
    print(json.dumps(row), flush=True)
