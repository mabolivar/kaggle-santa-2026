"""usage: run.py out.json '{kw}' [lns_seconds] [ids.json]"""
import sys, time, json, math
sys.path.insert(0,'src')
from santa.io import *
from santa import split_beam as sb
P={p.id:p for p in load_puzzles('data/puzzles.csv')}
subs={k:load_submission(f'submissions/{k}.csv') for k in ('v16','mitm_fast','bd_search','star_match','detlns_vr128','detlns_dagger')}
out=sys.argv[1]; kw=eval(sys.argv[2]); lns=float(sys.argv[3]) if len(sys.argv)>3 else 0
ids=json.load(open(sys.argv[4] if len(sys.argv)>4 else '/tmp/claude-0/s/919499637705/scratchpad/sb/subset.json'))
res={}; progs={}
for pid in ids:
    p=P[pid]; t0=time.time(); st={}
    try:
        prog=sb.solve(p, stats=st, **kw)
    except Exception as e:
        print(pid,'ERR',repr(e)[:200],flush=True); continue
    tc=time.time()-t0
    progs[pid]=prog
    r={'raw':len(prog),'t':round(tc,1),'runs':st.get('runs')}
    if lns>0:
        from santa.value_lns import improve
        pl=improve(p,[prog],time_limit=lns,seed=0); r['lns']=len(pl); progs[pid+'_lns']=pl
    for k,s in subs.items(): r[k]=len(s[pid]) if pid in s else None
    res[pid]=r
    print(pid, r, flush=True)
    json.dump(res,open(out,'w')); json.dump(progs,open(out+'.progs','w'))
tot=lambda k:sum(r[k] for r in res.values() if r.get(k))
print('TOTAL', {k:tot(k) for k in ('raw','lns','v16','mitm_fast','bd_search','star_match','detlns_vr128','detlns_dagger')})
