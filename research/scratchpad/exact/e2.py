import sys, math, collections
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
R='/home/user/kaggle-santa-2026/data/'
lg=math.log2
def lC(n,k): return (math.lgamma(n+1)-math.lgamma(k+1)-math.lgamma(n-k+1))/math.log(2)
def count_lb(k,n,bits_inst, conf_bits=10):
    """smallest L such that log2(#programs of length L * C(L+k,n)) >= bits_inst - conf_bits
    => at most 2^-conf_bits of instances have optimum < L"""
    tot=0.0; L=0
    while True:
        if L>=n and tot+lC(L+k,n) >= bits_inst-conf_bits: return L
        m=min(48,k+L); tot+=lg(2*m*m+1)+(lg(48) if k+L>=48 else 0); L+=1
ps=load_puzzles(R+'practice_puzzles.csv')
agg=collections.defaultdict(lambda:[0,0,0])
for p in ps:
    T=sorted(set(p.targets)-set(p.starting_values)); n=len(T); k=len(p.starting_values)
    if n<2: continue
    # model A: uniform on [1,limit]; model B: uniform on [min,max] observed
    bitsA=lC(p.value_limit,n); bitsB=lC(max(2*n,T[-1]-T[0]),n)
    a=agg[p.family]; a[0]+=n; a[1]+=count_lb(k,n,bitsA); a[2]+=count_lb(k,n,bitsB)
for f,(n,A,B) in agg.items(): print(f,'trivial',n,'counting-LB modelA',A,round(A/n,2),'modelB',B,round(B/n,2))
