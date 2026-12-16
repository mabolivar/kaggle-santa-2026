import json, sys, collections
rs=[json.loads(l) for l in open(sys.argv[1])]
by=collections.defaultdict(list)
for r in rs: by[r["cfg"]].append(r)
fams=["multiplicative","independent","shared","mixed","tiny"]
keys=["pops","children","completions","prune_bound","prune_bound_extra","prune_dom","prune_dom_pop","prune_rollback","shadow_rollback","extra1","extra2","extra3"]
for c,L in by.items():
    f=collections.Counter()
    for r in L: f[r["fam"]]+=r["L"]
    print(c,len(L),"total",sum(r["L"] for r in L),"v2",sum(r["v2"] for r in L),"inv",sum(r["inv"] for r in L),
      "err",sum("error" in r for r in L),"bad",sum(r.get("tab_bad",0)+r.get("invalid_completion",0)+r.get("final_invalid",0) for r in L),
      dict((x,f[x]) for x in fams))
    print("   ",{k:sum(r.get(k,0) for r in L) for k in keys})
