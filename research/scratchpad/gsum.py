import json, sys
from collections import defaultdict
R=[json.loads(l) for f in sys.argv[1:] for l in open(f)]
d=defaultdict(dict)
for r in R: d[r['policy']][r['id']]=r
ids=set.intersection(*map(set,d.values()))
S=[json.loads(l) for l in open('scored.jsonl')]
ref={(r['policy'],r['id']):r['len'] for r in S}
v12=sum(ref[('v12',i)] for i in ids); lv=sum(ref[('learned_v2_vr128',i)] for i in ids)
print(len(ids),'puzzles; v12',v12,'learned_v2_vr128',lv)
for p in d:
    rs=[d[p][i] for i in ids]
    tot=sum(r['len'] for r in rs)
    w=sum(r['len']<ref[('v12',r['id'])] for r in rs); l=sum(r['len']>ref[('v12',r['id'])] for r in rs)
    ns=sum(len(r.get('starts',[])) for r in rs)/len(rs)
    best0=sum(min(s[1] if isinstance(s,list) else s for s in r['starts']) for r in rs) if all(r.get('starts') for r in rs) else None
    print(f"{p:32s} {tot:6d} vs v12 {100*(tot-v12)/v12:+.1f}%  W/L vs v12 {w}/{l}  starts/puzzle {ns:.1f}")
