import sys
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from collections import Counter
from santa.path_relinking import lift
def shapes(p, prog):
    defs,_=lift(p,prog); C=Counter()
    for v,(op,a,b) in defs.items():
        bv=v.bit_length()
        if op=='*':
            k=min(a,b).bit_length()
            C['mul_small' if k<=8 else 'mul_bal' if k>=0.3*bv else 'mul_mid']+=1
        elif op=='/': C['div']+=1
        else:
            ba,bb=a.bit_length(),b.bit_length()
            if min(ba,bb)>=bv-16: C['addsub_big']+=1
            elif min(ba,bb)<=bv-16: C['addsub_corr']+=1
    return C
