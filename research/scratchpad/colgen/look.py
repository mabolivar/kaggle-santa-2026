import sys; sys.path.insert(0,'src')
from santa.io import *
from santa.path_relinking import lift, closure
import glob
P={p.id:p for p in load_puzzles('data/puzzles.csv')}
subs={}
for f in ['v11_pr','star_match','mitm_fast','bd_search','v10','v8']+[g.split('/')[-1][:-4] for g in glob.glob('submissions/vr128*.csv')]:
    try: subs[f]=load_submission(f'submissions/{f}.csv')
    except Exception as e: print(f,e)
print({f:len(s) for f,s in subs.items()})
import statistics
L=[len(subs['v11_pr'][i]) for i in P]; print(sum(L), statistics.quantiles(L,n=10))
for k in range(5,1000,50):
    i=f'scored_{k:04d}'; p=P[i]
    st=set(p.starting_values); roots=[t for t in p.targets if t not in st]
    row=[];vals=[]
    for f,s in subs.items():
        if i in s:
            d,pos=lift(p,s[i]); c=closure(d,roots,st); row.append(len(s[i])); vals.append(set(c))
    U=set().union(*vals)
    print(i,len(p.starting_values),len(roots),row,len(U), len(vals[0]&vals[1])-len(roots), p.value_limit)
