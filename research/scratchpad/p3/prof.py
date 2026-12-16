import sys, time
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.solver import Machine, Planner
from santa.cheapest_next import solve as v2
import santa.p3_backward_budget as P
ps=load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')[::4]
for p in [ps[0], ps[1], ps[4]]:
    prog=v2(p)
    # replay half of program to get mid-state value set
    m=Machine(p); regs=list(m.regs)
    for op,i,j,d in prog[:len(prog)//2]:
        a,b=regs[i],regs[j]; regs[d]={'+':a+b,'-':a-b,'*':a*b,'/':a//b if b else 0}[op]
    S={v for v in regs if v is not None}
    rem=sorted(set(p.targets)-set(regs))
    t=time.perf_counter(); pl=Planner(S,p.value_limit,budget=300); tab=P.BudgetTable(S,p.value_limit,4,planner=pl); t1=time.perf_counter()-t
    t=time.perf_counter(); r2=[tab.low(v,2) for v in rem]; t2=time.perf_counter()-t
    t=time.perf_counter(); r3=[tab._level3(v) for v in rem]; t3=time.perf_counter()-t
    t=time.perf_counter(); F=tab.F2; tf=time.perf_counter()-t
    t=time.perf_counter(); r4=[tab._level4(v) for v in rem]; t4=time.perf_counter()-t
    print(p.family,len(S),len(tab.P_arr),len(F),len(rem),'init %.3f low %.3f L3 %.3f F2 %.3f L4 %.3f'%(t1,t2,t3,tf,t4), sum(x is not None for x in r3), sum(x is not None for x in r4))
