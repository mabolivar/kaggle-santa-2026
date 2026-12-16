import sys, time, numpy as np
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.star_match import _pairs, _BIG
rng=np.random.default_rng(0)
L=1<<41
F2=np.unique(rng.integers(1,L,136000)); S=np.unique(rng.integers(1,L,48))
for nq in (30,20000):
    Q=np.unique(rng.integers(1,L,nq)); n=len(Q)
    tabs=(Q,np.full(n,_BIG),np.zeros(n,np.int8),np.zeros(n,np.int64),np.zeros(n,np.int64),np.full(n,_BIG),np.zeros(n,np.int8),np.zeros(n,np.int64),np.zeros(n,np.int64))
    _pairs(F2,0,10,S,False,L,*tabs)
    w=time.perf_counter();c=time.process_time()
    g=_pairs(F2,0,len(F2),S,False,L,*tabs)
    print(nq,g,'wall',time.perf_counter()-w,'cpu',time.process_time()-c)
