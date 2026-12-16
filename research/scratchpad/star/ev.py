import sys, time, json, resource, os
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.verify import check_program
from santa import star_match, cheapest_next
import numpy as np
tag=sys.argv[1]; kw=eval(sys.argv[2]) if len(sys.argv)>2 else {}
sel=eval(sys.argv[3]) if len(sys.argv)>3 else None
OFF=int(os.environ.get('OFF','0')); P=load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')[OFF::4]
if sel: P=[P[i] for i in sel]
v2f='v2.json'
v2=json.load(open(v2f)) if os.path.exists(v2f) else {}
# warm numba
star_match.StarMatcher({3,5,7,11},10**6).match_all([999983])
out=open(f'{tag}.log','w'); rows=[]
for p in P:
    if p.id not in v2:
        v2[p.id]=check_program(p,cheapest_next.solve(p)); json.dump(v2,open(v2f,'w'))
    st={}; w=time.perf_counter(); c=time.process_time()
    prog=star_match.solve(p,stats=st,**kw)
    w=time.perf_counter()-w; c=time.process_time()-c
    try: n=check_program(p,prog); bad=0
    except Exception as e: n=10**6; bad=1; print('INVALID',p.id,e)
    row=dict(id=p.id,fam=p.family,bits=p.value_limit.bit_length(),v2=v2[p.id],star=n,best=min(n,v2[p.id]),wall=round(w,2),cpu=round(c,2),bad=bad,stats=st,rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024)
    rows.append(row); out.write(json.dumps(row,default=str)+'\n'); out.flush()
    print(p.id,p.family,row['bits'],'v2',v2[p.id],'star',n,'wall',row['wall'],'cpu',row['cpu'],{k:v for k,v in st.items() if k!='matcher'},flush=True)
fam={}
for r in rows:
    f=fam.setdefault(r['fam'],[0,0,0,0]); f[0]+=r['v2']; f[1]+=r['star']; f[2]+=r['best']; f[3]+=1
print('TOTAL v2',sum(r['v2'] for r in rows),'star',sum(r['star'] for r in rows),'min',sum(r['best'] for r in rows),'wall/p',round(sum(r['wall'] for r in rows)/len(rows),2),'cpu/p',round(sum(r['cpu'] for r in rows)/len(rows),2),'invalid',sum(r['bad'] for r in rows),'rss',max(r['rss'] for r in rows))
for f,v in sorted(fam.items()): print(f,v)
