import time, numpy as np, sys
from numba import njit
BIG=np.iinfo(np.int64).max
SH=44
@njit(inline='always')
def upd(lo,v,c,a,b,Q,T):
    n=Q.shape[0]
    if lo<n:
        g=Q[lo]-v
        if g<T[lo,0]:
            T[lo,0]=g; T[lo,1]=c; T[lo,2]=a; T[lo,3]=b
    if lo>0:
        g=v-Q[lo-1]
        if g<T[lo-1,4]:
            T[lo-1,4]=g; T[lo-1,5]=c; T[lo-1,6]=a; T[lo-1,7]=b
@njit(inline='always')
def probeA(v,c,a,b,Q,T,start,fb,ib):
    n=Q.shape[0]; base=0
    while n>1:
        half=n>>1
        if Q[base+half-1]<v: base+=half
        n-=half
    lo=base+(1 if Q[base]<v else 0)
    upd(lo,v,c,a,b,Q,T)
@njit(inline='always')
def probeB(v,c,a,b,Q,T,start,fb,ib):
    fb[0]=v
    k=ib[0]>>SH
    lo=start[k]; h=start[k+1]
    while lo<h:
        mid=(lo+h)>>1
        if Q[mid]<v: lo=mid+1
        else: h=mid
    upd(lo,v,c,a,b,Q,T)
def mk(probe):
    @njit
    def gen(X,C,LD,L,Q,T,start,fb,ib):
        n=0
        for i in range(X.shape[0]):
            x=X[i]
            for j in range(C.shape[0]):
                s=C[j]
                if x<=L-s: probe(x+s,0,x,s,Q,T,start,fb,ib); n+=1
                if x>s:
                    probe(x-s,1,x,s,Q,T,start,fb,ib); n+=1
                    if np.uint64(x)%np.uint64(s)==0: probe(x//s,4,x,s,Q,T,start,fb,ib); n+=1
                elif s>x:
                    probe(s-x,2,x,s,Q,T,start,fb,ib); n+=1
                    if np.uint64(s)%np.uint64(x)==0: probe(s//x,5,x,s,Q,T,start,fb,ib);n+=1
                if x<=LD[j]: probe(x*s,3,x,s,Q,T,start,fb,ib); n+=1
        return n
    return gen
rng=np.random.default_rng(0)
L=1<<41
F2=np.unique(rng.integers(1,L,136000)); S=np.unique(rng.integers(1,L,48))
LD=L//S
fb=np.zeros(1,np.float64); ib=fb.view(np.int64)
for nm,pr in (('A',probeA),('B',probeB)):
    gen=mk(pr)
    for nq in (30,20000,1000000):
        Q=np.unique(rng.integers(1,L,nq)); n=len(Q)
        keys=(Q.astype(np.float64).view(np.int64)>>SH)
        start=np.searchsorted(keys,np.arange((1<<20)+2)).astype(np.int64)  # start[k]=first idx with key>=k
        T=np.zeros((n,8),np.int64); T[:,0]=BIG; T[:,4]=BIG
        gen(F2[:10],S,LD,L,Q,T,start,fb,ib)
        c=time.process_time(); g=gen(F2,S,LD,L,Q,T,start,fb,ib); print(nm,nq,g,time.process_time()-c, T[:,0].sum()%1000003)
