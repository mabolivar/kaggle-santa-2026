import json,collections,sys
rows=[json.loads(l) for l in open(sys.argv[1])]
agg=collections.Counter(); cs=collections.Counter(); cp=collections.Counter(); lv=collections.Counter()
ep=pr=im=0
for r in rows:
    st=r['stats']; m=st.get('matcher',{})
    for k,v in m.items():
        if isinstance(v,(int,float)):
            if k.endswith('_max'): agg[k]=max(agg[k],v)
            else: agg[k]+=v
    for k,v in m.get('levels',{}).items(): lv[int(k)]+=v
    for k,v in st.get('cost_star',{}).items(): cs[int(k)]+=v
    for k,v in st.get('cost_planner',{}).items(): cp[int(k)]+=v
    ep+=st.get('epochs',0); pr+=st.get('priced',0); im+=st.get('improved',0)
print({k:round(v,1) for k,v in agg.items()})
print('epochs',ep,'priced',pr,'improved',im, 'released',sum(r['stats'].get('pool_released',0) for r in rows),'witness_fail',agg.get('witness_fail',0))
print('emitted star',sum(cs.values()),sorted(cs.items()))
print('emitted planner',sum(cp.values()),sorted(cp.items()))
print('levels',sorted(lv.items()), sum(lv.values()))
print('instr star',sum(k*v for k,v in cs.items()),'planner',sum(k*v for k,v in cp.items()))
by=collections.defaultdict(lambda:[0,0,0,0.0,0,0.0])
for r in rows:
    b=by[r['fam']]; b[0]+=r['v2'];b[1]+=r['star'];b[2]+=1;b[3]+=r['wall']; b[4]+=r['stats'].get('epochs',0); b[5]+=r['cpu']
for f,b in sorted(by.items()): print(f,b[0],b[1],f'{100*(b[1]/b[0]-1):.1f}%',b[2],'wall',round(b[3]/b[2],2),'cpu',round(b[5]/b[2],2),'epochs',b[4])
bb=collections.defaultdict(lambda:[0,0,0])
for r in rows:
    k=(r['bits']-1)//10*10; b=bb[k]; b[0]+=r['v2'];b[1]+=r['star'];b[2]+=1
for k in sorted(bb): print('bits',k+1,k+10,bb[k],f'{100*(bb[k][1]/bb[k][0]-1):.1f}%')
print('worse than v2:',[(r['id'],r['v2'],r['star']) for r in rows if r['star']>r['v2']])
print('TOTAL',sum(r['v2'] for r in rows),sum(r['star'] for r in rows),'wall',round(sum(r['wall'] for r in rows)/len(rows),2),'cpu',round(sum(r['cpu'] for r in rows)/len(rows),2),'max wall',max(r['wall'] for r in rows),'rss',max(r['rss'] for r in rows))
kd=collections.Counter(); ks=collections.Counter(); r0=[0,0,0,0]
for r in rows:
    for k,v in r['stats'].get('matcher',{}).get('kinds',{}).items(): kd[k]+=v
    for k,v in r['stats'].get('kind_star',{}).items(): ks[k]+=v
def grp(c):
    g=collections.Counter()
    for k,v in c.items():
        f,_,res=k.partition('+res')
        g[(f, 'exact' if not res else ('res:%d'%len(res)))]+=v
    return sorted(g.items())
print('kinds all plans',grp(kd)); print('kinds emitted',grp(ks))
ex=sum(v for k,v in ks.items() if '+res' not in k); print('emitted exact',ex,'of',sum(ks.values()), 'with F3 anchor',sum(v for k,v in ks.items() if '3' in k.partition('+res')[2]), 'F3 exact final match',sum(v for k,v in ks.items() if k.startswith('F3')))
