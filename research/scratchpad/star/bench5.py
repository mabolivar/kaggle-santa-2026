import time, numpy as np
from numba import njit
BIG=np.iinfo(np.int64).max
@njit(inline='always')
def probe(v,c,a,b,Q,T):
    n=Q.shape[0]; lo=0; h=n
    while lo<h:
        mid=(lo+h)>>1
        if Q[mid]<v: lo=mid+1
        else: h=mid
    if lo<n:
        g=Q[lo]-v
        if g<T[lo,0]:
            T[lo,0]=g; T[lo,1]=c; T[lo,2]=a; T[lo,3]=b
    if lo>0:
        g=v-Q[lo-1]
        if g<T[lo-1,4]:
            T[lo-1,4]=g; T[lo-1,5]=c; T[lo-1,6]=a; T[lo-1,7]=b
@njit
def gen(X,C,LD,L,Q,T):
    n=0
    for i in range(X.shape[0]):
        x=X[i]
        for j in range(C.shape[0]):
            s=C[j]
            if x<=L-s: probe(x+s,0,x,s,Q,T); n+=1
            if x>s:
                probe(x-s,1,x,s,Q,T); n+=1
                if np.uint64(x)%np.uint64(s)==0: probe(x//s,4,x,s,Q,T); n+=1
            elif s>x:
                probe(s-x,2,x,s,Q,T); n+=1
                if np.uint64(s)%np.uint64(x)==0: probe(s//x,5,x,s,Q,T);n+=1
            if x<=LD[j]: probe(x*s,3,x,s,Q,T); n+=1
    return n
rng=np.random.default_rng(0)
L=1<<41
F2=np.unique(rng.integers(1,L,136000)); S=np.unique(rng.integers(1,L,48))
LD=L//S
for nq in (30,20000,1000000):
    Q=np.unique(rng.integers(1,L,nq)); n=len(Q)
    T=np.zeros((n,8),np.int64); T[:,0]=BIG; T[:,4]=BIG
    gen(F2[:10],S,LD,L,Q,T)
    c=time.process_time(); g=gen(F2,S,LD,L,Q,T); print(nq,g,time.process_time()-c)
