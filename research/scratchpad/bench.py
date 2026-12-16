import sys, time, json
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
from collections import defaultdict
from santa.io import load_puzzles
from santa.verify import check_program
from santa.p5_pulse_order import solve
import importlib
tag = sys.argv[1]; kw = json.loads(sys.argv[2]); step = int(sys.argv[3]) if len(sys.argv) > 3 else 4
ps = load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')[::step]
tot = 0; fam = defaultdict(int); tmax = 0; inv = 0; imp = 0; v2 = 0; ttot = 0; rows = []
for p in ps:
    st = {}
    t = time.time(); prog = solve(p, stats=st, **kw); dt = time.time() - t
    try: check_program(p, prog)
    except Exception: inv += 1
    tot += len(prog); fam[p.family] += len(prog); tmax = max(tmax, dt); ttot += dt
    v2 += st.get('v2', len(prog)); imp += st.get('improvements', 0)
    rows.append((p.id, len(prog), st.get('v2'), round(dt, 2), st.get('error'), p.family, st.get('trace'),
                 {k: st.get(k) for k in ('pops','completions','children','tab_probes','tab_hits','tab_skipped','tab_bad','invalid_completion','final_invalid')}))
    agg = globals().setdefault('agg', defaultdict(int))
    for k in ('pops','completions','tab_probes','tab_hits','tab_skipped','tab_bad','invalid_completion'):
        agg[k] += st.get(k, 0) or 0
print(json.dumps(dict(tag=tag, kw=kw, n=len(ps), total=tot, v2=v2, fam=dict(fam), mean_s=round(ttot/len(ps), 2),
      max_s=round(tmax, 2), invalid=inv, improvements=imp,
      agg=dict(agg), errors=[r[:5] for r in rows if r[4]])), flush=True)
json.dump(rows, open(f'/tmp/claude-0/s/919499637705/scratchpad/rows_{tag}.json', 'w'))
