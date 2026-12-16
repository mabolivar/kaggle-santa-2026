import json, sys, numpy as np
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.split_beam import FEATS, CTG_PATH
files=sys.argv[1].split(','); lam=float(sys.argv[2]) if len(sys.argv)>2 else 1.0
D=[]
for f in files: D+=json.load(open(f))
rng=np.random.default_rng(0); ids=sorted({d['id'] for d in D}); rng.shuffle(ids)
val=set(ids[:len(ids)//5])
def mat(sel):
    X=[];y=[]
    for d in D:
        if (d['id'] in val)==sel:
            for f,t in d['samples']: X.append(f); y.append(t)
    return np.array(X),np.array(y)
Xt,yt=mat(False); Xv,yv=mat(True)
mu=Xt.mean(0); sd=Xt.std(0)+1e-9; mu[0]=0; sd[0]=1
def fitw(X,y):
    Z=(X-mu)/sd; Z[:,0]=1
    A=Z.T@Z+lam*np.eye(Z.shape[1]); A[0,0]-=lam
    return np.linalg.solve(A,Z.T@y)
w=fitw(Xt,yt)
def pred(X): Z=(X-mu)/sd; Z[:,0]=1; return np.maximum(0,Z@w)
# baseline bits/7 (not calibrated) and calibrated bits linear
bb=np.polyfit(Xt[:,1],yt,1)
for nm,X,y in (('train',Xt,yt),('val',Xv,yv)):
    print(nm,len(y),'MAE learned',np.abs(pred(X)-y).mean().round(3),'MAE bits-linear',np.abs(np.polyval(bb,X[:,1])-y).mean().round(3),
          'MAE bits/7',np.abs(X[:,1]/7-y).mean().round(3))
print('bits fit',bb)
for n,ww in zip(FEATS,w): print(f'{n:10s} {ww:+.3f}')
# refit on all
X=np.vstack([Xt,Xv]); y=np.concatenate([yt,yv]); w=fitw(X,y)
if len(sys.argv)>3:
    json.dump({'feats':FEATS,'w':w.tolist(),'mu':mu.tolist(),'sd':sd.tolist(),'lam':lam,'n':len(y),
               'source':sys.argv[1].split('/')[-1]},open(CTG_PATH,'w'),indent=1)
    print('saved',CTG_PATH)
