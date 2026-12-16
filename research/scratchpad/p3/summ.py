import json, sys
from collections import defaultdict
base=json.load(open('base.json'))
for fn in sys.argv[1:]:
    rows=[json.loads(l) for l in open(fn)]
    fam=defaultdict(lambda: defaultdict(int))
    tot=defaultdict(float)
    for r in rows:
        b=base[r['id']]; f=fam[r['fam']]
        raw=r.get('raw', r['v2'])
        for k,v in (('v1',b['v1']),('v2',b['v2']),('raw',raw),('final',r['final']),('lb',b['lb'])):
            f[k]+=v; tot[k]+=v
        for k in ('table','fallback','finished_v2','finished_v1','L2','L3','L4','tiebreak_changed'):
            tot[k]+=r.get(k,0)
        tot['wall']+=r['wall']; tot['cpu']+=r['cpu']; tot['crash']+= 'crash' in r
        tot['rawwins']+= raw<r['v2']; tot['rawloss']+= raw>r['v2']
    print(fn, len(rows),'puzzles')
    for k,f in sorted(fam.items()): print(f"  {k:15s} v1={f['v1']:5d} v2={f['v2']:5d} raw={f['raw']:5d} final={f['final']:5d} lb={f['lb']}")
    print({k:(round(v,1)) for k,v in tot.items()}, 's/puz wall %.2f cpu %.2f'%(tot['wall']/len(rows),tot['cpu']/len(rows)))
