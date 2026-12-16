import sys, numpy as np, math
sys.path.insert(0,'src')
from santa.io import *
P={p.id:p for p in load_puzzles('data/puzzles.csv')}
v=load_submission('submissions/v16.csv')
def p1(V, L):
    V=list(V); s=set(V)
    for i,a in enumerate(V):
        for b in V[i:]:
            for x in (a+b, abs(a-b), a*b, a//b if a%b==0 else 0, b//a if b%a==0 else 0):
                if 0<x<=L: s.add(x)
    return s
for pid in ['scored_0051','scored_0553']:
    p=P[pid]; prog=v[pid]; L=p.value_limit
    regs=[None]*48
    for k,s in enumerate(p.starting_values): regs[k]=s
    made=set()
    for k,(op,i,j,d) in enumerate(prog):
        a,b=regs[i],regs[j]
        regs[d]={'+':a+b,'-':a-b,'*':a*b,'/':a//b if b else 0}[op]; made.add(regs[d])
        if k==len(prog)//2: break
    R=set(x for x in regs if x)
    rem=[t for t in p.targets if t not in made]
    P1=p1(R,L); A=np.array(sorted(P1),dtype=np.int64); Rv=np.array(sorted(R),dtype=np.int64)
    print(pid,len(R),len(P1),'remaining',len(rem))
    for t in rem[:12]:
        best={}
        for nm,X in (('R*R',Rv),('R*P1',Rv),('P1*P1',A)):
            Y = Rv if nm=='R*R' else A
            q=t//X; idx=np.searchsorted(Y,q)
            bb=1<<70
            for d in (-1,0):
                ii=np.clip(idx+d,0,len(Y)-1); yy=Y[ii]
                res=np.abs(t - X.astype(object)*yy.astype(object))
                bb=min(bb,int(min(res)))
            best[nm]=round(math.log2(bb+1),1)
        # sum: t - e, e in P1
        i=np.searchsorted(A,t); e=min(abs(t-int(A[max(0,min(len(A)-1,i+d))])) for d in(-1,0))
        print(f"  t {t.bit_length()}b  RR {best['R*R']} RP1 {best['R*P1']} P1P1 {best['P1*P1']} nearP1 {round(math.log2(e+1),1)}")
