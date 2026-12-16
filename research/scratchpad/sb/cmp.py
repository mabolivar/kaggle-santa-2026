import json,sys
for f in sys.argv[1:]:
    r=json.load(open(f)); n=len(r)
    tot=lambda k:sum(x[k] for x in r.values() if x.get(k) is not None)
    w=sum(x['raw']<x['v16'] for x in r.values()); l=sum(x['raw']>x['v16'] for x in r.values())
    s=f"{f.split('/')[-1]} n={n} raw={tot('raw')} v16={tot('v16')} W/L={w}/{l} t={tot('t'):.0f}"
    if any('lns' in x for x in r.values()):
        s+=f" lns={tot('lns')} W/L_lns={sum(x['lns']<x['v16'] for x in r.values())}/{sum(x['lns']>x['v16'] for x in r.values())}"
    fits=sum(1 for x in r.values() if all(q[2] for q in x['runs']))
    print(s, 'exactfit',fits)
