"""Coverage/strict-preference/student-error analysis over the exchange rows. Writes docs/plans/w5_teacher-data/analysis.json"""
import json, collections, itertools
D = "docs/plans/w5_exchange/w5_teacher/"
idx = {}
for l in open(D + "states.jsonl"):
    r = json.loads(l); idx[(r["state_key"])] = r
rows = collections.defaultdict(list)
_seen = set()
for l in open(D + "labels.jsonl"):       # a state labelled twice (as a successor and as the next recorded state) counts once
    r = json.loads(l)
    if (r["state_key"], r["plan_id"]) in _seen: continue
    _seen.add((r["state_key"], r["plan_id"])); rows[r["state_key"]].append(r)
def _i(x): return None if x is None else int(x)
def hi(r): return _i(r["regret_hi"])
def lo(r): return _i(r["regret_lo"])
out = {}
for key in ("stratum", "role", "parent"):
    pass
def bucket(name, f):
    agg = collections.defaultdict(lambda: collections.Counter())
    for sk, rs in rows.items():
        st = idx[sk]; b = f(st)
        c = agg[b]; c["states"] += 1
        sep = False
        for r in rs:
            c["plans"] += 1; c["status_" + r["proof_status"]] += 1; c["scope_" + r["scope"] + "_" + r["proof_status"]] += 1
            if r["proof_status"] == "EXACT": c["informative"] += 1
            elif r["proof_status"] == "BOUNDED" and (lo(r) > 0): c["informative"] += 1
            if r["proof_status"] == "EXACT" and lo(r) >= 1: c["exact_regret_ge1"] += 1
            if lo(r) is not None and lo(r) >= 2: c["regret_gt1_certified"] += 1
            if r["proof_status"] == "EXACT" and lo(r) == 0: c["exact_zero"] += 1
            if r["proof_status"] == "BOUNDED" and hi(r) < int(r["k"]) and lo(r) == 0: c["bounded_structural_only"] += 1
        # strict preferences
        for a, b in itertools.permutations(rs, 2):
            if hi(a) is not None and lo(b) is not None and hi(a) < lo(b):
                c["strict_pref_pairs"] += 1; sep = True
        c["states_with_strict_pref"] += sep
        if st["chosen"]:
            ch = [r for r in rs if r["plan_id"] == st["chosen"]]
            if ch and lo(ch[0]) is not None:
                if any(hi(a) is not None and hi(a) < lo(ch[0]) for a in rs if a is not ch[0]): c["student_error_certified"] += 1
            c["states_with_student_row"] += bool(ch)
    return {str(k): dict(v) for k, v in agg.items()}
out["by_stratum_role"] = bucket("sr", lambda st: f'{st["stratum"]}/{st["role"]}')
out["by_stratum"] = bucket("s", lambda st: st["stratum"])
out["by_parent"] = bucket("p", lambda st: st["parent"])
out["all"] = bucket("a", lambda st: "all")
json.dump(out, open("docs/plans/w5_teacher-data/analysis.json", "w"), indent=1, sort_keys=True)
print(json.dumps(out, indent=1, sort_keys=True))
