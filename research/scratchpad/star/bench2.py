import time, numpy as np
from numba import njit
@njit
def gen_only(X,C,L):
    n=0; acc=0
    for i in range(X.shape[0]):
        x=X[i]
        for j in range(C.shape[0]):
            s=C[j]
            if x<=L-s: acc^=x+s; n+=1
            if x>s:
                acc^=x-s; n+=1
                if x%s==0: acc^=x//s; n+=1
            elif s>x:
                acc^=s-x; n+=1
                if s%x==0: acc^=s//x;n+=1
            if x<=L//s: acc^=x*s; n+=1
    return n+acc*0
@njit
def gen_u(X,C,LD,L):
    n=0; acc=0
    for i in range(X.shape[0]):
        x=X[i]
        for j in range(C.shape[0]):
            s=C[j]
            if x<=L-s: acc^=x+s; n+=1
            if x>s:
                acc^=x-s; n+=1
                if np.uint64(x)%np.uint64(s)==0: acc^=x//s; n+=1
            elif s>x:
                acc^=s-x; n+=1
                if np.uint64(s)%np.uint64(x)==0: acc^=s//x;n+=1
            if x<=LD[j]: acc^=x*s; n+=1
    return n+acc*0
rng=np.random.default_rng(0)
L=1<<41
F2=np.unique(rng.integers(1,L,136000)); S=np.unique(rng.integers(1,L,48))
LD=L//S
gen_only(F2[:10],S,L); gen_u(F2[:10],S,LD,L)
c=time.process_time(); g=gen_only(F2,S,L); print(g,time.process_time()-c)
c=time.process_time(); g=gen_u(F2,S,LD,L); print(g,time.process_time()-c)
