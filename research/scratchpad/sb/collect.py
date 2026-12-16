import sys, math, json, random, time
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import *
from santa import split_beam as sb
P=load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')
def mb(p):
    ts=[t for t in p.targets if t not in p.starting_values]; return sum(math.log2(t) for t in ts)/len(ts)
c=[p for p in P if mb(p)>=30]
random.Random(1).shuffle(c)
n=int(sys.argv[2]); ctg=sys.argv[3] if len(sys.argv)>3 else 'bits'
S=[]; t0=time.time()
for p in c[:n]:
    smp=[]
    pool=sb.construct(p, 128, samples=smp, ctg=ctg)
    S.append({'id':p.id,'family':p.family,'n_defs':len(pool.defs),'samples':smp})
    print(p.id, p.family, len(pool.defs), len(smp), round(time.time()-t0), flush=True)
    json.dump(S,open(sys.argv[1],'w'))
