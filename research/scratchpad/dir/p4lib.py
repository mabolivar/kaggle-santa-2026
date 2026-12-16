"""Sample probe: for targets with private cone >= 5, is there a derivation with exactly 4 new values from W
(all other program values)? Forms checked: (A) t = (x o x') o c, x,x' in P1; (B) t = x o (p o c), x,p in P1.
Not checked: pure chain ((p o c) o c') o c''.  usage: probe4.py out.json name progs[:suffix] nsample"""
import sys, json, random, time
import numpy as np
sys.path.insert(0, 'scripts'); sys.path.insert(0, 'src')
import decompose as D
from santa.io import load_puzzles, load_submission

def pair(t_arr, P1, L):
    """bool per element of t_arr: exists x, x' in P1 with x o x' == t."""
    hit = np.zeros(len(t_arr), bool)
    f = P1.astype(np.float64)
    for k, y in enumerate(t_arr):
        y = int(y)
        c = y - P1; c = c[c > 0]
        if D.isin(c, P1).any(): hit[k] = True; continue
        if D.isin(P1 + y, P1).any(): hit[k] = True; continue       # x - x' = y
        d = P1[(P1 > 1) & (y % P1 == 0)]
        if len(d) and D.isin(y // d, P1).any(): hit[k] = True; continue
        ok = f * y <= L
        if ok.any() and D.isin(P1[ok] * y, P1).any(): hit[k] = True
    return hit

def probe(t, Wset, L):
    W = np.array(sorted(Wset), dtype=np.int64)
    P1 = D.one_op(W, L)
    ta = np.array([t], dtype=np.int64)
    X1 = D.inv(ta, W, L)
    X1 = X1[~D.isin(X1, P1)]
    if pair(X1, P1, L).any():
        return 'A'
    Z = D.inv(ta, P1, L)                       # t = x o z, x in P1
    for i in range(0, len(Z), 20000):
        Y = D.inv(Z[i:i + 20000], W, L)        # z = p o c
        if D.isin(Y, P1).any():
            return 'B'
    return None

