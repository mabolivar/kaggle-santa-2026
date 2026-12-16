import sys, time, json, resource, collections, argparse
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
ap=argparse.ArgumentParser(); ap.add_argument('--tl',type=float,default=150); ap.add_argument('--rb',type=int,default=0)
ap.add_argument("--gap",type=int,default=6); ap.add_argument("--vm",type=float,default=None); ap.add_argument('--idx',default='all'); ap.add_argument('--out',default=None)
a=ap.parse_args()
import santa.mitm_fast as mf
t=time.perf_counter(); mf.warmup(); print('warm', round(time.perf_counter()-t,2), flush=True)
from santa.io import load_puzzles
from santa.verify import check_program
P = load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')[::4]
idx = range(len(P)) if a.idx=='all' else [int(x) for x in a.idx.split(',')]
rows=[]
for i in idx:
    p=P[i]; st={}; t=time.perf_counter()
    prog=mf.solve(p, time_limit=a.tl, rebuilds=a.rb, rebuild_gap=a.gap, vmax_mult=a.vm, stats=st)
    dt=time.perf_counter()-t
    try: sc=check_program(p, prog); ok=True
    except Exception as e: sc=None; ok=False
    rows.append(dict(i=i,id=p.id,fam=p.family,score=sc,ok=ok,s=round(dt,2),st={k:(round(v,2) if isinstance(v,float) else v) for k,v in st.items()}))
    print(rows[-1], flush=True)
tot=sum(r['score'] for r in rows if r['ok']); bad=sum(not r['ok'] for r in rows)
fam=collections.defaultdict(int)
for r in rows: fam[r['fam']]+=r['score'] or 0
ts=[r['s'] for r in rows]
print('TOTAL', tot, 'invalid', bad, dict(fam), 'mean s', round(sum(ts)/len(ts),2), 'max s', max(ts), 'maxrss MB', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024)
if a.out: json.dump(rows, open(a.out,'w'))
