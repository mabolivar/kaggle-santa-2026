import json,sys,re,csv,math,collections
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
nb=json.load(open(sys.argv[1]))
s=nb['cells'][2]['source']; s=''.join(s) if isinstance(s,list) else s
pub={m.group(1):int(m.group(2)) for m in re.finditer(r'(scored_\d{4}),(\d+),http',s)}
print(len(pub),sum(pub.values()))
json.dump(pub,open(sys.argv[2],'w'))
P=load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')
ours={k:len(v) for k,v in load_submission('/home/user/kaggle-santa-2026/submissions/v11.csv').items()}
print('ours',sum(ours.values()))
# buckets by public length
def bucket(n):
    for lo,hi in [(0,20),(20,60),(60,100),(100,150),(150,200),(200,10**9)]:
        if lo<=n<hi: return f'{lo}-{hi if hi<10**8 else "+"}'
B=collections.defaultdict(lambda:[0,0,0,0])
for p in P:
    nt=len(set(p.targets)-set(p.starting_values))
    b=B[bucket(pub[p.id])]; b[0]+=1; b[1]+=pub[p.id]; b[2]+=ours[p.id]; b[3]+=nt
print('bucket(pub len) n pub ours ratio pub/tgt ours/tgt')
for k in sorted(B,key=lambda x:int(x.split('-')[0])):
    n,a,o,t=B[k]; print(k,n,a,o,round(o/a,3),round(a/max(t,1),2),round(o/max(t,1),2))
# by mean target bits
B=collections.defaultdict(lambda:[0,0,0,0])
for p in P:
    nt=len(set(p.targets)-set(p.starting_values))
    mb=sum(t.bit_length() for t in p.targets)/len(p.targets); k=int(mb//10*10)
    b=B[k]; b[0]+=1; b[1]+=pub[p.id]; b[2]+=ours[p.id]; b[3]+=nt
print('meanbits n pub ours ratio pub/tgt ours/tgt')
for k in sorted(B):
    n,a,o,t=B[k]; print(k,n,a,o,round(o/a,3),round(a/max(t,1),2),round(o/max(t,1),2))
r=sorted((ours[p.id]/pub[p.id],p.id,ours[p.id],pub[p.id]) for p in P)
print('best',r[:5]); print('worst',r[-8:])
print('ours<=pub',sum(1 for x in r if x[0]<=1), 'ours<pub',sum(1 for x in r if x[0]<1))
import statistics; print('median ratio',statistics.median(x[0] for x in r))
