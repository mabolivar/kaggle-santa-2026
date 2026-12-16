import json,sys,statistics as st
R=json.load(open(sys.argv[1]))
P=None
for name,d in R.items():
    tot=lambda k:sum(r[k] for r in d.values())
    n=tot('n'); v=tot('values'); T=tot('targets')
    pcs=[x for r in d.values() for x in r['pc']]; ms=[x for r in d.values() for x in r['m']]
    slack=sum(p-m for p,m in zip(pcs,ms) if m<=3 and p>m)
    und=[p for p,m in zip(pcs,ms) if m>=4 and p>4]
    hist={k:sum(1 for p in pcs if (p==k if k<5 else p>=5)) for k in range(6)}
    first=tot_first=sum(r['curve'][0] for r in d.values())
    # increments after first target
    inc=[b-a for r in d.values() for a,b in zip(r['curve'],r['curve'][1:])]
    # second half increments
    inc2=[b-a for r in d.values() for a,b in list(zip(r['curve'],r['curve'][1:]))[len(r['curve'])//2:]]
    print(f"{name}: instr {n} values {v} dead {tot('dead')} targets {T} helpers {tot('helpers')}")
    print(f"  shared {tot('shared')} ({tot('shared')/v:.1%})  private-cone sum {sum(pcs)} ({sum(pcs)/T:.2f}/target)  helpers/target {tot('helpers')/T:.2f}")
    print(f"  pc hist 0..5+: {hist}  targets used as operand {tot('t_operand')}")
    print(f"  proven slack (m<=3<pc) {slack}; undetermined targets (pc>4, no <=3 derivation) {len(und)} holding {sum(und)} values (excess over 4: {sum(und)-4*len(und)})")
    print(f"  reach 1/2-4/5+: {tot('reach1')} / {tot('reach2_4')} / {tot('reach5')}   single-consumer helpers {tot('cons1')} ({tot('cons1')/tot('helpers'):.1%})")
    print(f"  prefix to first target {first}; mean incr after {st.mean(inc):.2f}, median {st.median(inc)}; second-half mean {st.mean(inc2):.2f}")
