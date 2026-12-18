"""Lane E report tables from the frozen manifest, E_results.jsonl, E_certified.jsonl and E_ledger.jsonl."""
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FR = ROOT / "docs/plans/frontier"
sys.path.insert(0, str(ROOT / "scripts"))
from e_frontier import BAND_NAMES  # noqa: E402


def main():
    man = json.load(open(FR / "E_manifest.json"))
    inst = man["instances"]
    res = {}
    for x in open(FR / "E_results.jsonl"):
        r = json.loads(x)
        res[r["id"]] = r
    certs = {json.loads(x)["id"]: json.loads(x) for x in open(FR / "E_certified.jsonl")} \
        if (FR / "E_certified.jsonl").exists() else {}
    out = []
    P = out.append
    P(f"Instances {len(inst)}; completed {len(res)}; certified {len(certs)}\n")
    for co in ("W", "R"):
        for tier in ("tiny", "nontiny"):
            ids = [i for i, v in inst.items() if v["cohort"] == co and v["tier"] == tier]
            if not ids:
                continue
            P(f"\n### Cohort {co}, {tier} ({len(ids)} instances)\n")
            P("| band | N | done | proved@5 | @30 | @120 | @600 | trivial | certified incumbent | shorter proven | "
              "relaxed opt, no physical match | timeout | other stop | not run | sum L-n (done) | sum U-L (open) |")
            P("|---|" + "---|" * 15)
            for b in BAND_NAMES:
                bi = [i for i in ids if inst[i]["band"] == b]
                if not bi:
                    continue
                d = [res[i] for i in bi if i in res]
                pr = [r for r in d if r["proved"]]

                def at(c):
                    return sum(1 for r in pr if r["stop"] == "trivial"
                               or r["checkpoints"].get(f"{float(c)}") == r["U"])
                kinds = collections.Counter(r["kind"] for r in pr)
                nomatch = sum(1 for r in d if r["stop"] == "relaxed_optimum_no_matching_physical")
                to = sum(1 for r in d if r["stop"] == "cpu_timeout")
                other = len(d) - len(pr) - nomatch - to
                sLn = sum((r["L"] or 0) - r["n"] for r in d if r["L"] is not None)
                sUL = sum((r["U"] - r["L"]) for r in d if not r["proved"] and r["L"] is not None)
                ext = [r for r in d if r["cap"] > 120]
                P(f"| {b} | {len(bi)} | {len(d)} | {at(5)} | {at(30)} | {at(120)} | "
                  f"{at(600) if ext else at(120)} | {kinds['trivial']} | "
                  f"{kinds['newly_certified_existing_incumbent']} | {kinds['newly_shorter_proven']} | {nomatch} | "
                  f"{to} | {other} | {len(bi) - len(d)} | {sLn} | {sUL} |")
    # extensions
    P("\n### 600 s extensions (24 preselected)\n")
    P("| id | cohort | band | cap run | L@120 | L final | U | proved | stop |")
    P("|---|---|---|---|---|---|---|---|---|")
    for e in man["tiers"]["extension_ids"]:
        r = res.get(e)
        if not r:
            P(f"| {e} | {inst[e]['cohort']} | {inst[e]['band']} | not run | | | | | |")
            continue
        P(f"| {e} | {r['cohort']} | {r['band']} | {r['cap']:.0f}{' (ext_skipped)' if r.get('note') else ''} | "
          f"{r['checkpoints'].get('120.0')} | {r['L']} | {r['U']} | {r['proved']} | {r['stop']} |")
    # hardest proof / easiest open
    for co in ("W", "R"):
        pr = [r for r in res.values() if r["cohort"] == co and r["proved"] and r["stop"] != "trivial"]
        op = [r for r in res.values() if r["cohort"] == co and not r["proved"]]
        if pr:
            h = max(pr, key=lambda r: (r["U_in"] - r["n"], r["cpu_s"]))
            P(f"\nHardest {co} proof: {h['id']} U-n={h['U_in'] - h['n']} n={h['n']} L=U={h['U']} "
              f"cpu={h['cpu_s']} stop={h['stop']} kind={h['kind']}")
        if op:
            e = min(op, key=lambda r: (r["U_in"] - r["n"], r["n"], r["id"]))
            P(f"Easiest open {co}: {e['id']} U-n={e['U_in'] - e['n']} n={e['n']} L={e['L']} U={e['U']} "
              f"stop={e['stop']} cpu={e['cpu_s']}")
    shorter = {c["replay_sha"] for c in certs.values() if c["kind"] == "newly_shorter_proven"}
    P(f"\nDistinct shorter proven programs: {len(shorter)} "
      f"(W {sum(1 for c in certs.values() if c['kind'] == 'newly_shorter_proven' and c['cohort'] == 'W')}, "
      f"R {sum(1 for c in certs.values() if c['kind'] == 'newly_shorter_proven' and c['cohort'] == 'R')})")
    shorter_unproved = [r for r in res.values() if not r["proved"] and r["U"] is not None and r["U"] < r["U_in"]]
    P(f"Shorter replayed but unproved: {len(shorter_unproved)}")
    fails = [r for r in res.values() if r["rc"] or r.get("certify_error")]
    P(f"Process failures / certify errors: {len(fails)} {[r['id'] for r in fails][:10]}")
    stops = collections.Counter((r["cohort"], r["stop"]) for r in res.values())
    P(f"Stops: {dict(stops)}")
    led = collections.defaultdict(float)
    for x in open(FR / "E_ledger.jsonl"):
        r = json.loads(x)
        led[r.get("phase", "other")] += r["cpu_s"]
    P(f"CPU by phase (s): { {k: round(v, 1) for k, v in led.items()} } total {round(sum(led.values()), 1)}")
    print("\n".join(out))
    import resource
    ru = resource.getrusage(resource.RUSAGE_SELF)
    with open(FR / "E_ledger.jsonl", "a") as fh:
        fh.write(json.dumps(dict(label="report", cpu_s=round(ru.ru_utime + ru.ru_stime, 3), phase="report"),
                            separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
