import sys,time,json;sys.path.insert(0,'src')
from collections import defaultdict
from santa.io import load_puzzles
from santa.p5_pulse_order import solve
from santa.verify import check_program
ps=load_puzzles('data/practice_puzzles.csv')[::4]
if len(sys.argv)>2: ps=ps[int(sys.argv[2])::int(sys.argv[3])]
kw=eval(sys.argv[1])
tot=0;v2=0;fam=defaultdict(int);T=[];inv=0;imp=0;agg=defaultdict(int)
for p in ps:
    st={};t=time.time()
    pr=solve(p,stats=st,**kw);dt=time.time()-t
    try: check_program(p,pr)
    except Exception: inv+=1
    T.append(dt);tot+=len(pr);v2+=st['v2'];fam[p.family]+=len(pr)
    for k,v in st.items():
        if isinstance(v,int) and k not in('v2','p5'): agg[k]+=v
    if 'error' in st: print('ERR',p.id,st['error'],flush=True)
    print(p.id,p.family,st['v2'],len(pr),round(dt,2),st.get('completions'),st.get('pops'),flush=True)
print('CFG',kw);print('TOTAL',tot,'v2',v2,'fam',dict(fam),'mean',round(sum(T)/len(T),2),'max',round(max(T),2),'invalid',inv,dict(agg))
