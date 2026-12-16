import json,sys
D='/tmp/claude-0/s/919499637705/scratchpad/sb/'
b=json.load(open(D+'la_l0.json'))
for f in sys.argv[1:]:
    try: d=json.load(open(D+f))
    except Exception: continue
    ks=[k for k in d if k in b]
    raw=sum(d[k]['raw'] for k in ks); br=sum(b[k]['raw'] for k in ks)
    vd=sum(d[k]['runs'][0][1] for k in ks); bv=sum(b[k]['runs'][0][1] for k in ks)
    w=sum(d[k]['raw']<b[k]['raw'] for k in ks); l=sum(d[k]['raw']>b[k]['raw'] for k in ks)
    t=sum(d[k]['t'] for k in ks)/len(ks); bt=sum(b[k]['t'] for k in ks)/len(ks)
    ex=sum(bool(d[k]['runs'][0][2]) for k in ks)
    print(f"{f}: n={len(ks)} raw {raw} vs {br} ({100*(raw-br)/br:+.2f}%) W/L {w}/{l}  vals@K128 {vd} vs {bv} ({100*(vd-bv)/bv:+.2f}%) exact {ex}  s/p {t:.1f} vs {bt:.1f}", ('lns %d'%sum(d[k]['lns'] for k in ks) if all('lns' in d[k] for k in ks) else ''))
