"""U4 step 4 report: implements the frozen definitions of U4_manifest.json (written after the
freeze; not in the frozen hashes). Replays every saved program."""
import json, sys, collections
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from santa.io import load_puzzles
from santa.verify import check_program
import hashlib
D = ROOT / "docs/plans/dec18"
man = json.load(open(D / "U4_manifest.json"))
order = man["parents"]["order"]
start_total = man["parents"]["start_total"]
rows = {}
for l in open(D / "U4_rows.jsonl"):
    r = json.loads(l); rows[r["parent"]] = r
P = {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv") if p.id in order}
sha = lambda p: hashlib.sha256(json.dumps([list(i) for i in p], separators=(",", ":")).encode()).hexdigest()
replayed = bad = 0
if (D / "U4_programs.jsonl").exists():
    for l in open(D / "U4_programs.jsonl"):
        r = json.loads(l); prog = [tuple(i) for i in r["program"]]
        check_program(P[r["parent"]], prog)
        bad += sha(prog) != r["sha256"] or len(prog) != r["len"]
        replayed += 1
ev = collections.Counter(); qcpu = collections.defaultdict(float)
if (D / "U4_events.jsonl").exists():
    for l in open(D / "U4_events.jsonl"):
        e = json.loads(l); ev[(e["stratum"], e["status"])] += 1; qcpu[e["stratum"]] += e.get("q_cpu", 0)
done = [p for p in order if p in rows]
out = []
out.append("| parent | start | repair | LNS | repair saved | LNS saved | adv (LNS-repair) | repair acc (strata) | repair CPU | LNS CPU | queries k4/k3/low | flags/errors |")
out.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
tot = collections.Counter(); advs = {}
for p in done:
    r = rows[p]; rp, ln = r["repair"], r["lns"]; s = rp["stats"]
    acc = s.get("accepted", [])
    q = s.get("queries_by_stratum", {})
    flags = (ln["stats"].get("flags") or []) + [x for x in (rp["error"], ln["error"]) if x]
    advs[p] = r["advantage"]
    tot["start"] += r["start_len"]; tot["repair"] += rp["len"]; tot["lns"] += ln["len"]
    tot["rcpu"] += rp["cpu"]; tot["lcpu"] += ln["cpu"]
    out.append(f"| {p[-4:]} | {r['start_len']} | {rp['len']} | {ln['len']} | {rp['saved']} | {ln['saved']} | {r['advantage']:+d} | "
               f"{len(acc)} ({','.join(sorted(set(a['stratum'] for a in acc))) or '-'}) | {rp['cpu']:.1f} | {ln['cpu']:.1f} | "
               f"{q.get('k4',0)}/{q.get('k3',0)}/{q.get('low',0)} | {flags or '-'} |")
rsave = tot["start"] - tot["repair"]; lsave = tot["start"] - tot["lns"]
wins = [p for p in done if advs[p] > 0]; losses = [p for p in done if advs[p] < 0]
total_adv = sum(advs.values())
largest = max(advs.values()) if advs else 0
llo = total_adv - (largest if largest > 0 else 0)
complete = len(done) == len(order)
gate = (rsave >= 0.10 * start_total, len(wins) >= 3, llo > 0)
summary = {
 "parents_complete": len(done), "missing": [p for p in order if p not in rows],
 "start_total_complete": tot["start"], "repair_retained_savings": rsave, "lns_savings": lsave,
 "repair_pct_of_1528": round(100 * rsave / start_total, 2),
 "matched_lns_advantage_total": total_adv, "wins": [w[-4:] for w in wins], "losses": [x[-4:] for x in losses],
 "ties": len(done) - len(wins) - len(losses), "leave_largest_out": llo,
 "repair_cpu": round(tot["rcpu"], 1), "lns_cpu": round(tot["lcpu"], 1),
 "cpu_per_saved_write_repair": round(tot["rcpu"] / rsave, 1) if rsave else None,
 "cpu_per_saved_write_lns": round(tot["lcpu"] / lsave, 1) if lsave else None,
 "gates": {"savings>=10%": gate[0], "wins>=3": gate[1], "positive_excl_largest": gate[2]},
 "decision": ("primary 10% candidate" if all(gate) and complete else
              ("descriptive only (incomplete coverage)" if not complete else "not a primary candidate: preserve useful rows, stop scaling")),
 "programs_replayed": replayed, "program_hash_mismatches": bad,
 "events_by_stratum_status": {f"{a}/{b}": c for (a, b), c in sorted(ev.items())},
 "query_cpu_by_stratum": {k: round(v, 1) for k, v in qcpu.items()},
}
print("\n".join(out)); print(); print(json.dumps(summary, indent=1))

# ---- owner reporting requirements (PR comment 7830390450): coverage from existing logs ----
# Original instruction IDs are traced by regenerating the frozen family on each frozen start
# program (deterministic, no oracle calls) and mapping logged cut IDs of regeneration 1 to N minus D;
# the removed values are mapped to their defining instruction index in the start program.
# Cuts logged on later regenerations (changed states) are counted separately, untraced.
import importlib.util
spec = importlib.util.spec_from_file_location("u4", ROOT / "scripts/u4_larger_cuts.py")
u4 = importlib.util.module_from_spec(spec); spec.loader.exec_module(u4)
from santa.pulse_dag import DagState
from santa import pulse_overlap as po
src = json.load(open(D / "U4_sources.json"))["parents"]
jprog = [json.loads(l) for l in open(ROOT / src[order[0]]["source"])]
E = collections.defaultdict(list)
if (D / "U4_events.jsonl").exists():
    for l in open(D / "U4_events.jsonl"):
        e = json.loads(l); E[e["parent"]].append(e)
cov = {}
agg = collections.Counter()
for p in done:
    prog = [tuple(i) for i in jprog[src[p]["line"]]["program"]]
    st = DagState(P[p], prog)
    cuts = {u4.cut_id(c.N): c for c in u4.enumerate_cuts(st, po.Overlap(st), po.new_funnel())}
    ceil_ids = set()
    for c in cuts.values():
        ceil_ids |= set(c.N) - set(c.D)
    att, res, att34, res34 = set(), set(), set(), set()
    later = collections.Counter(); untraced = 0
    q = collections.Counter()
    for e in E[p]:
        hit = e.get("cache") == "hit"
        q["total"] += 1; q["cache_hit"] += hit
        q[e["status"]] += 1
        if e["status"] not in ("feasible", "infeasible") and e.get("q_cpu", 0) >= 9.9:
            q["unknown_at_10s_cap"] += 1
        if e["regen"] != 1:
            later[e["status"]] += 1; continue
        c = cuts.get(e["cut"])
        if c is None:
            untraced += 1; continue
        rem = set(c.N) - set(c.D)
        att |= rem
        if e["k"] in (3, 4): att34 |= rem
        if e["status"] in ("feasible", "infeasible"):
            res |= rem
            if e["k"] in (3, 4): res34 |= rem
    cov[p] = {"ceiling": len(ceil_ids), "attempted": len(att), "resolved": len(res),
              "attempted_k34": len(att34), "resolved_k34": len(res34),
              "later_regen_queries": dict(later), "untraced": untraced, "queries": dict(q)}
    for k in ("ceiling", "attempted", "resolved", "attempted_k34", "resolved_k34", "untraced"):
        agg[k] += cov[p][k]
    for k, v in q.items():
        agg["q_" + k] += v
    for k, v in later.items():
        agg["later_" + k] += v
print("\n| parent | ceiling |∪N∖D| | attempted | resolved | attempted k3/4 | resolved k3/4 | queries | feasible | infeasible | unknown | unknown at 10 s cap | cache hits | later-regen queries |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for p in done:
    c = cov[p]; q = c["queries"]
    print(f"| {p[-4:]} | {c['ceiling']} | {c['attempted']} | {c['resolved']} | {c['attempted_k34']} | {c['resolved_k34']} | "
          f"{q.get('total',0)} | {q.get('feasible',0)} | {q.get('infeasible',0)} | {q.get('unknown',0)} | "
          f"{q.get('unknown_at_10s_cap',0)} | {q.get('cache_hit',0)} | {sum(c['later_regen_queries'].values())} |")
print(json.dumps({"coverage_totals": dict(agg)}, indent=1))
