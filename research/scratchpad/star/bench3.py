import time, numpy as np
from numba import njit
BIG=np.iinfo(np.int64).max
@njit
def probe(v,c,a,b,Q,lg,lc,la,lb,hg,hc,ha,hb):
    n=Q.shape[0]; lo=0; h=n
    while lo<h:
        mid=(lo+h)>>1
        if Q[mid]<v: lo=mid+1
        else: h=mid
    if lo<n:
        g=Q[lo]-v
        if g<lg[lo]:
            lg[lo]=g; lc[lo]=c; la[lo]=a; lb[lo]=b
    if lo>0:
        g=v-Q[lo-1]
        if g<hg[lo-1]:
            hg[lo-1]=g; hc[lo-1]=c; ha[lo-1]=a; hb[lo-1]=b
@njit
def gen(X,C,LD,L,Q,lg,lc,la,lb,hg,hc,ha,hb):
    n=0
    for i in range(X.shape[0]):
        x=X[i]
        for j in range(C.shape[0]):
            s=C[j]
            if x<=L-s: probe(x+s,0,x,s,Q,lg,lc,la,lb,hg,hc,ha,hb); n+=1
            if x>s:
                probe(x-s,1,x,s,Q,lg,lc,la,lb,hg,hc,ha,hb); n+=1
                if np.uint64(x)%np.uint64(s)==0: probe(x//s,4,x,s,Q,lg,lc,la,lb,hg,hc,ha,hb); n+=1
            elif s>x:
                probe(s-x,2,x,s,Q,lg,lc,la,lb,hg,hc,ha,hb); n+=1
                if np.uint64(s)%np.uint64(x)==0: probe(s//x,5,x,s,Q,lg,lc,la,lb,hg,hc,ha,hb);n+=1
            if x<=LD[j]: probe(x*s,3,x,s,Q,lg,lc,la,lb,hg,hc,ha,hb); n+=1
    return n
rng=np.random.default_rng(0)
L=1<<41
F2=np.unique(rng.integers(1,L,136000)); S=np.unique(rng.integers(1,L,48))
LD=L//S
for nq in (30,20000,1000000):
    Q=np.unique(rng.integers(1,L,nq)); n=len(Q)
    tabs=(Q,np.full(n,BIG),np.zeros(n,np.int8),np.zeros(n,np.int64),np.zeros(n,np.int64),np.full(n,BIG),np.zeros(n,np.int8),np.zeros(n,np.int64),np.zeros(n,np.int64))
    gen(F2[:10],S,LD,L,*tabs)
    c=time.process_time(); g=gen(F2,S,LD,L,*tabs); print(nq,g,time.process_time()-c)
