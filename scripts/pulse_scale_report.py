"""Night lane P report: tables from docs/plans/night/P_rows.jsonl + ledger (markdown to stdout)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
N = ROOT / "docs/plans/night"
man = json.load(open(N / "P_manifest.json"))
rows = [json.loads(l) for l in open(N / "P_rows.jsonl")]
fin = {r["id"]: r for r in rows if r["kind"] == "final"}
cps = {}
for r in rows:
    if r["kind"] == "checkpoint":
        cps.setdefault(r["id"], {})[r["checkpoint_s"]] = r
led = [json.loads(l) for l in open(N / "P_ledger.jsonl")]
tot = sum(float(l.get("cpu_s") or 0) for l in led)
inc = {r["id"]: r for r in man["incumbents"]["rows"]}
ids = man["ids"]
out = []
w = out.append

w("| id | U | n | U−n | kmax | n+13 ceiling | exh@5 | exh@30 | exh@120 | exh@600/final | L final | U final | gap | stop | nodes | peak RSS MB |")
w("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for i in sorted(ids, key=lambda i: inc[i]["gap"]):
    f = fin.get(i)
    c = cps.get(i, {})
    if f is None:
        w(f"| {i[-4:]} | {inc[i]['U']} | {inc[i]['n']} | {inc[i]['gap']} | {inc[i]['kmax']} | {inc[i]['ceiling12_counterfactual']} | not run | | | | | | | | | |")
        continue
    if "n" not in f:
        w(f"| {i[-4:]} | {inc[i]['U']} | {inc[i]['n']} | {inc[i]['gap']} | | | failed | | | | | | | {f.get('stop')} | | |")
        continue
    e = [c.get(t, {}).get("exhausted") for t in (5.0, 30.0, 120.0)]
    w(f"| {i[-4:]} | {f['U_in']} | {f['n']} | {f['gap_in']} | {f['kmax']} | {f['ceiling12']} | {e[0]} | {e[1]} | {e[2]} | "
      f"{f['exhausted']} | {f['L']} | {f['U']} | {f['gap']} | {f['stop']} | {f['stats']['nodes']} | {f['peak_rss_mb']} |")
w("")
w("Per-depth completion (budget: CPU s / nodes), one continuous search per puzzle:")
w("")
for i in ids:
    f = fin.get(i)
    if not f or "depths" not in f:
        continue
    w(f"- {i[-4:]}: " + ", ".join(f"b{d['budget']}: {d['cpu_s']}s/{d['nodes']}" for d in f["depths"] if d["budget"] >= 3))
w("")
after = [i for i in ids if i in fin and "depths" in fin[i] and (
    any(d["cpu_s"] > 120 for d in fin[i]["depths"]) or fin[i]["stop"] != "cpu_timeout" and fin[i]["cpu_s"] > 120
    or fin[i].get("score_gain", 0) > 0 and fin[i]["cpu_s"] > 120)]
w(f"SUMS: L {sum(fin[i]['L'] for i in fin if 'L' in fin[i])}, U {sum(fin[i]['U'] for i in fin if 'U' in fin[i])}, "
  f"n {sum(fin[i]['n'] for i in fin if 'n' in fin[i])}, score gain {sum(fin[i].get('score_gain', 0) for i in fin)}, "
  f"proved {sum(bool(fin[i].get('proved')) for i in fin)}")
w(f"PUZZLES WITH NEW EVENT AFTER 120 s: {[i[-4:] for i in after]}")
w(f"LEDGER TOTAL CPU-s: {tot:.1f}")
print("\n".join(out))
