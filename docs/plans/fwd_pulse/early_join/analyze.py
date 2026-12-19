import json,sys
from collections import defaultdict
rows=[json.loads(l) for l in open(sys.argv[1])]
by=defaultdict(dict)
for r in rows: by[r["id"]][r["arm"]]=r
print("bad:", [(r["id"],r["arm"]) for r in rows if r.get("incomplete") or not r.get("replay_ok") or r.get("cap_violation") or r.get("join_cap_violation")])
seeds={i:(d["beam"]["seed_U"],d["beam_join"]["seed_U"]) for i,d in by.items()}
print("seed mismatch:", [i for i,(a,b) in seeds.items() if a!=b])
tot={c:[0,0] for c in ("1.0","2.0","30.0")}; diffs=[]
print("id seed | beam 1/2/30 | join 1/2/30 | join: elig dup budget probes covered compl improv final_from_join joincpu | peak")
for i in sorted(by):
    b,j=by[i]["beam"],by[i]["beam_join"]; js=j["join"]; s=js["stats"]
    for c in tot: tot[c][0]+=b["checkpoints"][c]; tot[c][1]+=j["checkpoints"][c]
    diffs.append(j["U"]-b["U"])
    ff = bool(js["join_events"]) and js["join_events"][-1][1]==j["U"] and min(t for t,u in j["events"] if u==j["U"]) == js["join_events"][-1][0]
    print(i, b["seed_U"],"|",[b["checkpoints"][c] for c in tot],"|",[j["checkpoints"][c] for c in tot],"|",
      s.get("eligible_layers",0),s.get("dup_skips",0),s.get("budget_skips",0),s.get("probes",0),s.get("probe_covered",0),s.get("completions",0),s.get("verified_improvements",0),ff,js["join_cpu_s"],"|",b["peak_mb"],j["peak_mb"])
print("totals beam/join:",tot)
w=sum(d<0 for d in diffs); t=sum(d==0 for d in diffs); l=sum(d>0 for d in diffs)
print("join vs beam at 30: wins/ties/losses",w,t,l,"sum diff",sum(diffs),"minus largest win",sum(diffs)-min(diffs) if w else sum(diffs))
for c in ("1.0","2.0"):
    dd=[by[i]["beam_join"]["checkpoints"][c]-by[i]["beam"]["checkpoints"][c] for i in by]
    print(c,"w/t/l",sum(d<0 for d in dd),sum(d==0 for d in dd),sum(d>0 for d in dd),"sum",sum(dd))
print("total cpu", round(sum(r["total_cpu_s"] for r in rows),1))
