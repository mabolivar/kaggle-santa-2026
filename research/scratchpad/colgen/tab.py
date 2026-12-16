import json,sys
rows=json.load(open(sys.argv[1]))
ta=tb=tc=0; tz=0; tl=0;tg=0; imp=0; ts=0
for r in rows:
    s=r['full_st']; b=r.get('seed', r['a'])
    z=s.get('z_rmp'); 
    print(f"| {r['id'][-4:]} | {r['n']} | {r.get('v12','')} | {r['a']} | {b} | {r['full']} | {z:.1f} | {100*(r['full']-z)/r['full']:.1f}% | {s.get('L_H',0):.1f} | {s.get('L_glob',0):.0f} | {s.get('cols')} | {len(s.get('dive_vals',[]))} | {s['seconds']:.0f} | {s.get('error','')}")
    ta+=r['a'];tb+=b;tc+=r['full'];tz+=z;tl+=s.get('L_H',0);tg+=s.get('L_glob',0);imp+=r['full']<r['a'];ts+=s['seconds']
print('tot',ta,tb,tc,round(tz,1),round(tl,1),tg,'improved',imp,'sec/puz',ts/len(rows), 'v12',sum(r.get('v12',0) for r in rows))
