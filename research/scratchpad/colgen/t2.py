import sys, time
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
from santa import colgen
import scipy.optimize as so
R='/home/user/kaggle-santa-2026/'
P={p.id:p for p in load_puzzles(R+'data/puzzles.csv')}
i='scored_0355'
pool=[load_submission(R+f'submissions/{f}.csv')[i] for f in ['v11_pr','star_match','mitm_fast']]
cg=colgen._CG(P[i],pool,{})
cg.expand(); 
orig=so.linprog
import scipy.optimize
def lp(*a,**k):
    out=None
    for m in ['highs-ds','highs-ipm','highs']:
        for pre in [True,False]:
            k2=dict(k); k2['method']=m; k2['options']={'presolve':pre}
            t=time.time(); r=orig(*a,**k2); print(m,pre,round(time.time()-t,3),round(r.fun,3),r.nit, k['A_ub'].shape)
            if out is None: out=r
    return out
scipy.optimize.linprog=lp
cg.solve_lp()
scipy.optimize.linprog=orig
for _ in range(8):
    cg.price(); t=time.time(); cg.solve_lp(); print(time.time()-t, cg.z_rmp)
scipy.optimize.linprog=lp
cg.solve_lp()
