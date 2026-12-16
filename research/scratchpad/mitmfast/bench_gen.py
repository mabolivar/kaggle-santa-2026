import sys, time
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
import numpy as np, numba as nb
import santa.mitm_fast as mf
from santa.mitm_oracle import PoolMachine, MitmOracle
from santa.io import load_puzzles
from santa.solver import Planner

@nb.njit(inline="always")
def put_old(x, c, L, out, n):
    if x <= L - c:
        out[n] = x + c; n += 1
    if x > c:
        out[n] = x - c; n += 1
    elif c > x:
        out[n] = c - x; n += 1
    if x <= L // c:
        out[n] = x * c; n += 1
    if x % c == 0:
        out[n] = x // c; n += 1
    if c % x == 0:
        out[n] = c // x; n += 1
    return n
@nb.njit
def cross_old(X, C, i0, i1, L, out):
    n = 0
    for i in range(i0, i1):
        x = X[i]
        for c in C:
            n = put_old(x, c, L, out, n)
    return n
@nb.njit
def tri_old(X, i0, i1, L, out):
    n = 0; m = len(X)
    for i in range(i0, i1):
        x = X[i]
        for j in range(i, m):
            n = put_old(x, X[j], L, out, n)
    return n
P = load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')[::4]
buf = np.empty(1 << 24, dtype=np.int64)
def gen_only(cross, tri, F2, S, F1, L):
    t=time.perf_counter(); tot=0
    rows = max(1, len(buf)//(5*len(S)))
    for i in range(0, len(F2), rows): tot+=cross(F2, S, i, min(len(F2),i+rows), L, buf)
    i=0; m=len(F1)
    while i<m:
        r=max(1,len(buf)//(5*(m-i))); tot+=tri(F1,i,min(m,i+r),L,buf); i+=r
    return time.perf_counter()-t, tot
cross_old(np.array([3,5]),np.array([3,5]),0,2,100,buf); tri_old(np.array([3,5]),0,2,100,buf); mf.warmup()
for i in [int(a) for a in sys.argv[1:]]:
    p=P[i]; L=p.value_limit; m=PoolMachine(p)
    if max(p.starting_values) < 2: m.emit('+', p.starting_values[0], p.starting_values[0], set())
    while len(m.values) < 40 and m.remaining:
        t=min(m.remaining); m.emit_tree(Planner(m.values, L, budget=300).plan(t))
    pool=sorted(m.values)[:40]
    o = mf.FastMitmOracle(pool, L, levels=2); S,F1,F2=o.F
    to,no=min(gen_only(cross_old,tri_old,F2,S,F1,L) for _ in range(3))
    tn,nn=min(gen_only(mf._gen_cross,mf._gen_tri,F2,S,F1,L) for _ in range(3))
    t0=time.perf_counter(); f=mf.FastMitmOracle(pool, L); tb=time.perf_counter()-t0
    a=MitmOracle(pool, L, levels=3) if len(sys.argv)<6 else None
    eq = a is None or all(np.array_equal(x,y) for x,y in zip(a.F,f.F))
    print(p.id, p.family, 'cands old/new', no, nn, 'gen s old %.3f new %.3f' % (to, tn), 'full build %.2f'%tb, 'F eq', eq, flush=True)
