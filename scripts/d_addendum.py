"""Lane D report addendum (analysis only): per-round episode counts, static matching, unmeasured split,
co-completed eval comparison. Writes docs/plans/frontier/D_report_addendum.json."""
import json
from collections import Counter
from pathlib import Path
FR = Path(__file__).resolve().parents[1] / "docs/plans/frontier"
R = FR / "D_run"
eps = [json.loads(l) for l in open(R / "episodes.jsonl")]
ev = json.load(open(R / "eval.json"))
sav = json.load(open(R / "savings.json"))
evs = [json.loads(l) for l in open(R / "events.jsonl")]
st = next(e for e in evs if e.get("phase") == "static" and "fit" in e)
nat = [m for e in eps for m in e["mistakes"][:1]]
out = dict(
    episodes_per_round=dict(Counter(e["round"] for e in eps)),
    static_matched=dict(budget_s=st["budget"], extra_spent_s=st["expert_cpu_extra"], matched=False,
                        note="static deadline passed before any extra query; static == fit0 labels"),
    natural_unmeasured=dict(n=len(nat), measured=sum(m.get("cont") is not None and m.get("r_succ") is not None for m in nat),
                            censored_continuation=sum(m.get("cont") is None for m in nat),
                            uncertified_successor_only=sum(m.get("cont") is not None and m.get("r_succ") is None for m in nat)),
    final_learner_reaches_r_succ=sorted({x["parent"] for x in sav if x["kind"] == "natural" and x["new"] is not None
                                         and x.get("r_succ") is not None and x["new"] == x["r_succ"]}),
)
ids = [x["id"] for x in ev["dagger"]]
co = [i for i, x in enumerate(ev["dagger"]) if x["completed"] and ev["static"][i]["completed"]]
out["co_completed_dagger_static"] = dict(n=len(co), dagger=sum(ev["dagger"][i]["len"] for i in co),
                                         static=sum(ev["static"][i]["len"] for i in co),
                                         builder=sum(ev["builder"][i]["len"] for i in co), ids=[ids[i] for i in co])
cd = [i for i, x in enumerate(ev["dagger"]) if x["completed"]]
out["dagger_completed_vs_builder"] = dict(n=len(cd), dagger=sum(ev["dagger"][i]["len"] for i in cd),
                                          builder=sum(ev["builder"][i]["len"] for i in cd))
json.dump(out, open(FR / "D_report_addendum.json", "w"), indent=1)
print(json.dumps(out))
