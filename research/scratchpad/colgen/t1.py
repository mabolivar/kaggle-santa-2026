import sys, time
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
from santa import colgen
R='/home/user/kaggle-santa-2026/'
P={p.id:p for p in load_puzzles(R+'data/puzzles.csv')}
i='scored_0355'
pool=[load_submission(R+f'submissions/{f}.csv')[i] for f in ['v11_pr','star_match','mitm_fast']]
orig_lp=colgen._CG.solve_lp; orig_pr=colgen._CG.price; orig_ex=colgen._CG.expand; orig_dec=colgen._CG.decode
acc={}
def wrap(name,fn):
    def g(*a,**k):
        t=time.time(); c=time.process_time()
        try: return fn(*a,**k)
        finally:
            w=acc.setdefault(name,[0,0,0]); w[0]+=time.time()-t; w[1]+=time.process_time()-c; w[2]+=1
    return g
for n in ['solve_lp','price','expand','decode','solve_ip','price_primal','_incidence','bounds']:
    setattr(colgen._CG,n,wrap(n,getattr(colgen._CG,n)))
st={}; t=time.time(); c=time.process_time()
prog=colgen.improve(P[i],pool,30,stats=st)
print(time.time()-t, time.process_time()-c, acc)
