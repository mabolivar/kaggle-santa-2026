import sys, math, collections
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
R='/home/user/kaggle-santa-2026/'
ps=load_puzzles(R+'data/puzzles.csv'); sub=load_submission(R+'submissions/v4.csv')
peak=[]; tiny=0; ninter=0; tot=0; ntg=0; bits_per=[]
for p in ps:
    prog=sub[p.id]; tot+=len(prog)
    if p.value_limit<=48: tiny+=len(prog)
    # value-level trace
    regs=[None]*48; defstep=[-1]*48
    for k,v in enumerate(p.starting_values): regs[k]=v
    T=set(p.targets)-set(p.starting_values); ntg+=len(T)
    last_use={}  # def id -> last step read
    ids=[('s',k) for k in range(48)]
    birth={}
    for s,(op,i,j,d) in enumerate(prog):
        last_use[ids[i]]=s; last_use[ids[j]]=s
        a,b=regs[i],regs[j]; v={'+':a+b,'-':a-b,'*':a*b,'/':a//b}[op]
        regs[d]=v; ids[d]=('i',s); birth[('i',s)]=s
        if v not in T: ninter+=1
    # live intervals: starts live from 0 to last use; instr values from birth to last use
    ev=collections.Counter()
    for k in range(len(p.starting_values)):
        if ('s',k) in last_use: ev[0]+=1; ev[last_use[('s',k)]+1]-=1
    for idv,b in birth.items():
        e=last_use.get(idv,b); ev[b]+=1; ev[e+1]-=1
    cur=mx=0
    for s in sorted(ev): cur+=ev[s]; mx=max(mx,cur)
    peak.append(mx)
print('v4 total',tot,'targets',ntg,'non-target instructions',ninter,'share',round(ninter/tot,3))
print('tiny(limit<=48) total in v4',tiny)
peak.sort(); print('peak simultaneously-live values: median',peak[500],'p90',peak[900],'max',peak[-1])
