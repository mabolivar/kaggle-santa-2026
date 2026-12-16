import sys, time
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
from santa.verify import check_program
from santa import path_relinking as PR
from santa import backward_demand as BD
R='/home/user/kaggle-santa-2026/'
puz={p.id:p for p in load_puzzles(R+'data/puzzles.csv')}
subs={k:load_submission(R+f'submissions/{k}.csv') for k in ['v1','v2','v3','v4','v5','v6','v7','v8']}
ids=sys.argv[1:] or [f'scored_{i:04d}' for i in range(1,1000,100)]
T=[0,0,0,0]
print('id | v8 | A: RR(v8) | B: multi-start RR (pool lens -> RR lens) | C: PR+RR | secs A/B/C')
for pid in ids:
    p=puz[pid]; starts=set(p.starting_values); roots=[t for t in p.targets if t not in starts]
    v8=subs['v8'][pid]
    pool={tuple(subs[k][pid]) for k in subs}
    for th,cap,jq in BD.DEFAULT_CONFIGS:
        try: pool.add(tuple(BD.solve(p,th,cap,jq)))
        except Exception: pass
    pool=sorted(pool,key=len)[:5]
    t0=time.time(); el=[]
    for k,pr in enumerate(pool):
        d,pos=PR.lift(p,list(pr)); cur={x:d[x] for x in PR.closure(d,roots,starts,pos)}
        ts=time.time()
        r=PR.descend(p,cur,ts+(10 if k==0 else 5),pos=pos)
        prog=PR.realise(p,r,[pos]) or list(pr)
        check_program(p,prog)
        if len(prog)>len(pr): prog=list(pr)
        el.append((len(prog),len(pr),r if len(prog)<=len(r) else cur,pos,prog))
        if k==0: tA=time.time()-t0; A=min(len(prog),len(v8))
    tB=time.time()-t0
    B=min(min(e[0] for e in el),len(v8))
    # C: PR between the two best RR optima, both directions; RR at the best 3 path points
    el.sort(key=lambda e:e[0]); t0=time.time(); C=B; npts=0
    if len(el)>1:
        for i,j in ((0,1),(1,0)):
            _,pts=PR.relink(p,el[i][2],el[j][2],None,None,time.time()+4)
            pts=pts[:-1]; npts+=len(pts)
            for c,defs in sorted(pts,key=lambda x:x[0])[:3]:
                if PR.realise(p,defs,[el[i][3]]) is None: continue
                r=PR.descend(p,defs,time.time()+3,pos=el[i][3])
                prog=PR.realise(p,r,[el[i][3]])
                if prog and len(prog)<C: check_program(p,prog); C=len(prog)
    tC=time.time()-t0
    T[0]+=len(v8);T[1]+=A;T[2]+=B;T[3]+=C
    print(pid,'|',len(v8),'|',A,'|',B,[e[1] for e in el],'->',[e[0] for e in el],'|',C,f'(path pts {npts})','|',f'{tA:.1f}/{tB:.1f}/{tC:.1f}',flush=True)
print('TOTAL v8',T[0],'A',T[1],'B',T[2],'C',T[3],' gains %',[round(100*(T[0]-x)/T[0],2) for x in T[1:]])
