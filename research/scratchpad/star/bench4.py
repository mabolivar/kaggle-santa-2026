import time, numpy as np
from numba import njit
@njit
def bs(v,Q):
    n=Q.shape[0]; lo=0; h=n
    while lo<h:
        mid=(lo+h)>>1
        if Q[mid]<v: lo=mid+1
        else: h=mid
    return lo
@njit
def bs2(v,Q):
    n=Q.shape[0]; base=0
    while n>1:
        half=n>>1
        if Q[base+half-1]<v: base+=half
        n-=half
    return base+(1 if Q[base]<v else 0)
@njit
def gen(X,C,Q,mode):
    acc=0
    for i in range(X.shape[0]):
        x=X[i]
        for j in range(C.shape[0]):
            s=C[j]
            if mode==0: acc+=bs(x+s,Q)
            elif mode==1: acc+=bs2(x+s,Q)
            else: acc+=np.searchsorted(Q,x+s)
    return acc
rng=np.random.default_rng(0)
L=1<<41
F2=np.unique(rng.integers(1,L,136000)); S=np.unique(rng.integers(1,L,48))
for nq in (30,20000):
    Q=np.unique(rng.integers(1,L,nq))
    for mode in (0,1,2):
        gen(F2[:10],S,Q,mode)
        c=time.process_time(); g=gen(F2,S,Q,mode); print(nq,mode,g,time.process_time()-c, 'per', (time.process_time()-c)/6.5e6*1e9)
