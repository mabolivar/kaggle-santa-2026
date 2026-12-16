import sys, random
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.solver import Machine, Planner
from santa.cheapest_next import solve as v2
import santa.p3_backward_budget as P
rng=random.Random(1)
ps=load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')[::4]
bad=0; n=0; c4=0
for p in ps[::5]:
    prog=v2(p); m=Machine(p); regs=list(m.regs)
    for op,i,j,d in prog[:len(prog)//2]:
        a,b=regs[i],regs[j]; regs[d]={'+':a+b,'-':a-b,'*':a*b,'/':a//b if b else 0}[op]
    S={v for v in regs if v is not None}; L=p.value_limit
    tab=P.BudgetTable(S,L,4)
    for _ in range(300):
        vals=list(S); new=[]
        while len(new)<3:
            a=rng.choice(vals); b=rng.choice(vals); op=rng.choice('+-*/')
            w={'+':a+b,'-':a-b,'*':a*b,'/':a//b if a%b==0 else 0}[op]
            if 0<w<=L and w not in vals: vals.append(w); new.append(w)
        for k,w in enumerate(new):
            c,node=tab.cost(w); n+=1
            if c is None or c>k+1: bad+=1; print('FAIL',p.id,w,k+1,c)
            else: assert P.replay(node,S,L)<=c
    # level-4: 4-instr programs - just check witness validity when found
    for _ in range(100):
        vals=list(S); new=[]
        while len(new)<4:
            a=rng.choice(vals[-3:] if new else vals); b=rng.choice(vals); op=rng.choice('+-*/')
            w={'+':a+b,'-':a-b,'*':a*b,'/':a//b if a%b==0 else 0}[op]
            if 0<w<=L and w not in vals: vals.append(w); new.append(w)
        c,node=tab.cost(new[-1])
        if c is not None: c4+=1; assert P.replay(node,S,L)==c and c<=4
print('checked',n,'bad',bad,'4-step found',c4,'/',100*len(ps[::5]))
