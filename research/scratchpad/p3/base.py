import sys, time, json
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.solver import solve as v1
from santa.cheapest_next import solve as v2
from santa.verify import check_program
ps=load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')[::4]
out={}
for p in ps:
    t=time.time(); a=v1(p,budget=1000,beam=3); t1=time.time()-t
    t=time.time(); b=v2(p,budget=1000,score_budget=300,beam=3); t2=time.time()-t
    check_program(p,a); check_program(p,b)
    out[p.id]=dict(fam=p.family,lb=len(set(p.targets)-set(p.starting_values)),v1=len(a),v2=len(b),t1=t1,t2=t2)
json.dump(out,open('base.json','w'))
print(sum(o['v1'] for o in out.values()), sum(o['v2'] for o in out.values()), sum(o['t2'] for o in out.values())/len(out))
