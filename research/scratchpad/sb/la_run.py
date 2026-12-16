"""usage: la_run.py out.json '{kw}' [lns_seconds]  (30-puzzle subset, resumable)"""
import sys, time, json, os
sys.path.insert(0,'src')
from santa.io import load_puzzles, load_submission
from santa import split_beam_la as la
P={p.id:p for p in load_puzzles('data/puzzles.csv')}
v16=load_submission('submissions/v16.csv')
out=sys.argv[1]; kw=eval(sys.argv[2]); lns=float(sys.argv[3]) if len(sys.argv)>3 else 0
ids=json.load(open('/tmp/claude-0/s/919499637705/scratchpad/sb/subset.json'))
res=json.load(open(out)) if os.path.exists(out) else {}
progs=json.load(open(out+'.progs')) if os.path.exists(out+'.progs') else {}
for pid in ids:
    if pid in res: continue
    p=P[pid]; t0=time.time(); st={}
    prog=la.solve_la(p, stats=st, **kw)
    r={'raw':len(prog),'t':round(time.time()-t0,1),'runs':st.get('runs'),'chg':st.get('la_changed'),'v16':len(v16[pid])}
    progs[pid]=prog
    if lns>0:
        from santa.value_lns import improve
        t1=time.time(); pl=improve(p,[prog],time_limit=lns,seed=0); r['lns']=len(pl); r['tl']=round(time.time()-t1,1); progs[pid+'_lns']=pl
    res[pid]=r
    print(pid, r, flush=True)
    json.dump(res,open(out,'w')); json.dump(progs,open(out+'.progs','w'))
print('TOTAL raw', sum(r['raw'] for r in res.values()), 'lns', sum(r.get('lns',0) for r in res.values()))
