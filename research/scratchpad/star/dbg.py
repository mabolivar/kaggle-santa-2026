import sys, time
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa import star_match as sm
P=load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')
orig=sm.StarMatcher.match_all
def patched(self,targets,**k):
    t=time.perf_counter(); r=orig(self,targets,**k)
    b=k.get('bounds')
    print('  epoch pool',len(self.S),self.sizes,'rem',len(targets),'improved',len(r),'gain',sum(b[t]-r[t][0] for t in r),'s',round(time.perf_counter()-t,3),'streams',self.stats.get('streams'))
    return r
sm.StarMatcher.match_all=patched
sm.StarMatcher({3,5,7,11},10**6).match_all([999983])
log=[]
p=P[int(sys.argv[1])]
prog=sm.solve(p,log=log,**(eval(sys.argv[2]) if len(sys.argv)>2 else {}))
print(len(prog)); print([(l['planner'],l['star'],l['src'][0],l['emitted']) for l in log])
