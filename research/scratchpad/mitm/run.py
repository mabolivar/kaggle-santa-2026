"""usage: run.py OUT.jsonl TIME_LIMIT ids-spec   (spec: 'sub' = ps[0::4], 'ind5' , or comma ids)"""
import sys, json, time, resource, math, traceback
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.cheapest_next import solve as v2
from santa.verify import check_program
from santa.mitm_oracle import solve
out, tl, spec = sys.argv[1], float(sys.argv[2]), sys.argv[3]
kw = json.loads(sys.argv[4]) if len(sys.argv) > 4 else {}
ps = load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')
if spec == 'sub': sel = ps[0::4]
elif spec.startswith('fam:'):
    f, n = spec[4:].split(':'); sel = [p for p in ps[0::4] if p.family == f][:int(n)]
else: sel = [p for p in ps if p.id in spec.split(',')]
done = set()
try:
    for l in open(out): done.add(json.loads(l)['id'])
except FileNotFoundError: pass
for p in sel:
    if p.id in done: continue
    rec = {'id': p.id, 'family': p.family, 'bits': round(math.log2(p.value_limit), 1)}
    base = v2(p); rec['v2'] = check_program(p, base)
    st, lg = {}, []
    t0 = time.perf_counter()
    try:
        prog = solve(p, time_limit=tl, stats=st, log=lg, **kw)
        rec['n'] = check_program(p, prog); rec['valid'] = True
    except Exception as e:
        rec['valid'] = False; rec['err'] = traceback.format_exc()[-500:]; rec['n'] = None
    rec['s'] = round(time.perf_counter() - t0, 1)
    rec['rss_mb'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    rec['stats'] = {k: (round(v, 2) if isinstance(v, float) else v) for k, v in st.items()}
    rec['log'] = lg
    with open(out, 'a') as f: f.write(json.dumps(rec) + '\n')
    print(p.id, p.family, rec['bits'], 'v2', rec['v2'], 'mitm', rec['n'], rec['s'], 's', rec['rss_mb'], 'MB', rec['stats'], flush=True)
