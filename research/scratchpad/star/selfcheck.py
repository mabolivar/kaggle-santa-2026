import sys, random, numpy as np
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.star_match import StarMatcher
from santa.p3_backward_budget import BudgetTable, _brute_costs
random.seed(1)
bad=0;tot=0;worse=0
for trial in range(40):
    L=random.choice([200,5000,10**6])
    S=set(random.sample(range(1,min(L,300)),random.randint(3,6)))
    bc=_brute_costs(S,L,3)   # value->exact cost <=3
    ts=[v for v in bc if bc[v]>=1]
    ts=random.sample(ts,min(60,len(ts)))
    sm=StarMatcher(S,L)
    r=sm.match_all(ts)
    for t in ts:
        tot+=1
        if t not in r: bad+=1; print('miss',S,L,t,bc[t])
        elif r[t][0]>bc[t]: worse+=1; ex=(S,L,t,bc[t],r[t])
        elif r[t][0]<bc[t]: print('BETTER?!',S,L,t,bc[t],r[t])
print('tot',tot,'miss',bad,'worse',worse, ex if worse else '')
