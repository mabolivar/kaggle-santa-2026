import json, sys, collections
from pathlib import Path
D = Path(__file__).resolve().parents[1] / "docs/plans/w5h_data"
for split in ("dev", "check"):
    rows = [json.loads(l) for l in open(D / f"{split}_results.jsonl")]
    print("==", split, len(rows))
    for r in rows:
        g = r["group"]; c = g.get("chosen") or {}
        gen = r.get("gen") or {}
        print(r["parent"], r["family"][:4], "B/S/I/J", [r[a]["len"] for a in "BSIJ"], "rel", c.get("relation"), "score", c.get("score"), "span", c.get("span"),
              "J(uniq,trunc,unc)", (gen.get("J_sel") or {}).get("total_unique"), (gen.get("J_sel") or {}).get("truncated"), (gen.get("J_sel") or {}).get("uncovered"),
              "I", (gen.get("I_sel") or {}).get("total_unique"), (gen.get("I_sel") or {}).get("uncovered"), "coincide", r.get("S", {}).get("coincide"),
              "relatedPairs", g["n_related"], "/", g["n_pairs"])
    for cmp, (x, y) in {"S-B": ("S", "B"), "I-B": ("I", "B"), "J-B": ("J", "B"), "J-S": ("J", "S"), "J-I": ("J", "I")}.items():
        d = [r[x]["len"] - r[y]["len"] for r in rows]
        w = sum(v < 0 for v in d); l = sum(v > 0 for v in d); t = len(d) - w - l
        sav = [-v for v in d if v < 0]
        retained = sum(max(0, -v) for v in d) if y == "B" else None
        agg = sum(-v for v in d)
        agg_drop = agg - (max(sav) if sav else 0) if sav else agg
        print(cmp, "W/T/L", w, t, l, "sum(saved)", agg, "retained", retained, "drop-largest-win agg", agg_drop)
    for a in "SIJ":
        fb = collections.Counter(r[a].get("stage") for r in rows if r[a].get("fallback"))
        print(a, "fallbacks", dict(fb), "timeouts", fb.get("timeout", 0))
    for a in "SIJ":
        xs = [r[a] for r in rows if r.get("status") == "ok" and not r[a].get("fallback")]
        print(a, "n", len(xs), "helper_in_closure", sum(1 for x in xs if x.get("helper_in_closure")), "both_consume", sum(1 for x in xs if x.get("both_consume")),
              "helper_deleted", sum(1 for x in xs if x.get("helper_deleted")), "downstream", sum(x.get("downstream_reuse", 0) for x in xs), "rebuilds", sum(x.get("rebuilds", 0) for x in xs),
              "produced_demands", [len(x.get("produced_demands", [])) for x in xs], "commit", [x["commit_writes"] for x in xs],
              "cpu max", max(x["cpu"] for x in xs))
    print("rejections", [(r["parent"], r["gen"]["joint_rejected"], r["gen"]["indep_rejected"]) for r in rows if r.get("gen")])
    print("same_plan_J_I", sum(r.get("same_plan_J_I", False) for r in rows), "identical J/I sha", sum(r["J"].get("program_sha") == r["I"].get("program_sha") for r in rows))
