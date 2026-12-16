import sys, math, random, json
sys.path.insert(0,'src')
from santa.io import *
P=load_puzzles('data/puzzles.csv')
def mb(p): 
    ts=[t for t in p.targets if t not in p.starting_values]
    return sum(math.log2(t) for t in ts)/len(ts)
worst=['scored_0051','scored_0218','scored_0321','scored_0263','scored_0729','scored_0982','scored_0369','scored_0269','scored_0255','scored_0094','scored_0553']
rng=random.Random(0)
out=list(worst)
for lo,hi,n in ((30,40,8),(40,50,7),(50,70,4)):
    c=[p.id for p in P if lo<=mb(p)<hi and p.id not in out]
    out+=rng.sample(c,n)
print(len(out), len([p for p in P if mb(p)>=30]))
json.dump(out,open('/tmp/claude-0/s/919499637705/scratchpad/sb/subset.json','w'))
