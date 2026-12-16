import sys, time, json
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
from santa.verify import check_program
from santa import virtual_registers as vr, value_lns
from santa.pair_oracle import learned_v2
P = {p.id: p for p in load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')}
v10 = load_submission('/home/user/kaggle-santa-2026/submissions/v10.csv')
for pid in sys.argv[1:]:
    p = P[pid]; row = dict(id=pid, v10=len(v10[pid]))
    t=time.time(); a = learned_v2(p); check_program(p,a); row['lv2_48']=len(a); row['s48']=round(time.time()-t,1)
    info={}; t=time.time()
    try:
        b = vr.plan_virtual(p, learned_v2, 128, info)
    except Exception as e:
        b=None; row['err']=repr(e)[:80]
    row['s128']=round(time.time()-t,1)
    if b is not None:
        check_program(p,b); row['lv2_128']=len(b); row['fit']=info.get('exact_fit')
        q = value_lns.improve(p, b, 60); check_program(p,q); row['lv2_128_lns60']=len(q)
    print(json.dumps(row), flush=True)
