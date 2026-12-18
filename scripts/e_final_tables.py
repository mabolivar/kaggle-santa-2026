"""Lane E final tables per owner closeout notes (7839191077, 7839621002). Reads only committed artifacts."""
import collections
import json
import resource
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FR = ROOT / "docs/plans/frontier"
sys.path.insert(0, str(ROOT / "scripts"))
from e_frontier import BAND_NAMES  # noqa: E402


def jl(p):
    return [json.loads(x) for x in open(p)] if Path(p).exists() else []


def main():
    man = json.load(open(FR / "E_manifest.json"))
    inst = man["instances"]
    hard = {i for i, v in inst.items() if v["band"] == "13+"} | set(man["tiers"]["extension_ids"])
    r1 = {r["id"]: r for r in jl(FR / "E_results.jsonl")}
    r2 = {r["id"]: r for r in jl(FR / "E_retry_results.jsonl")}
    certs = jl(FR / "E_certified.jsonl")
    trans = jl(FR / "E_transitions.jsonl")
    quar = jl(FR / "E_transitions_quarantine.jsonl")
    P = print
    # reconciliation
    missing = [i for i in inst if i not in r1]
    extra = [i for i in r1 if i not in inst]
    paths = {p.name for p in (FR / "E_paths").glob("*.json")}
    nopath = [i for i in r1 if f"{i.replace('@', '_at_')}.json" not in paths]
    nopath2 = [i for i in r2 if f"{i.replace('@', '_at_')}.retry.json" not in paths]
    P(f"## Reconciliation\nmanifest 300; first-pass rows {len(r1)}; not run {len(missing)}; unknown ids {len(extra)}; "
      f"retry rows {len(r2)}; rows without path record: first {len(nopath)} {nopath[:5]}, retry {len(nopath2)}; "
      f"quarantined {len(quar)}")
    if missing:
        P("not run (first pass): " + ", ".join(missing))

    def best(i):
        a, b = r1.get(i), r2.get(i)
        if b and b["proved"]:
            return b
        return a
    # proofs per cohort/tier/band, by attempt
    P("\n## Proofs by cohort, tier and band (each ID once; physical replay with L == U)\n")
    P("| cohort | tier | band | N | run | proved total | trivial | certified incumbent | newly shorter | "
      "proved in attempt 1 | proved in retry | unresolved | not run |")
    P("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for co in ("W", "R"):
        for tier in ("tiny", "nontiny"):
            for b in BAND_NAMES:
                ids = [i for i, v in inst.items() if v["cohort"] == co and v["tier"] == tier and v["band"] == b]
                if not ids:
                    continue
                run = [i for i in ids if i in r1]
                pr = [i for i in run if best(i)["proved"]]
                k = collections.Counter(best(i)["kind"] for i in pr)
                P(f"| {co} | {tier} | {b} | {len(ids)} | {len(run)} | {len(pr)} | {k['trivial']} | "
                  f"{k['newly_certified_existing_incumbent']} | {k['newly_shorter_proven']} | "
                  f"{sum(1 for i in pr if r1[i]['proved'])} | {sum(1 for i in pr if not r1[i]['proved'])} | "
                  f"{len(run) - len(pr)} | {len(ids) - len(run)} |")
    # tiers reached unresolved, proofs after 120/300, truncation vs full-cap
    P("\n## Per cohort and attempt: tier reached unresolved, late proofs, truncations\n")
    P("| cohort | attempt | rows | proved | proved after 120 s | proved after 300 s | unresolved at cap 120 | "
      "at 300 | at 600 | other cap | unresolved budget-truncated | unresolved full-cap timeouts | "
      "relaxed opt without physical match |")
    P("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for co in ("W", "R"):
        for att, rows in ((1, r1), (2, r2)):
            rs = [r for r in rows.values() if inst[r["id"]]["cohort"] == co]
            if not rs:
                continue

            def late(r, c):
                v = (r.get("checkpoints") or {}).get(f"{float(c)}")
                return r["proved"] and r["stop"] != "trivial" and v is not None and v < r["U"]
            un = [r for r in rs if not r["proved"]]
            caps = collections.Counter(int(r["cap"]) for r in un)
            trunc = [r for r in un if r.get("truncated")]
            P(f"| {co} | {att} | {len(rs)} | {sum(r['proved'] for r in rs)} | {sum(late(r, 120) for r in rs)} | "
              f"{sum(late(r, 300) for r in rs)} | {caps[120]} | {caps[300]} | {caps[600]} | "
              f"{sum(v for c, v in caps.items() if c not in (120, 300, 600))} | {len(trunc)} | "
              f"{sum(1 for r in un if r['stop'] == 'cpu_timeout' and not r.get('truncated'))} | "
              f"{sum(1 for r in un if r['stop'] == 'relaxed_optimum_no_matching_physical')} |")
    # retry accounting
    snap = json.load(open(FR / "E_retry_snapshot.json"))
    P(f"\nRetry snapshot {snap['utc']}: started {snap['started']}, retry rows {len(r2)}, newly proved "
      f"{sum(r['proved'] for r in r2.values())}, unresolved {sum(not r['proved'] for r in r2.values())}, resumed 0 "
      f"(all fresh), retry CPU {round(sum(r['cpu_s'] for r in r2.values()), 1)}")
    # hardest proof / easiest open
    P("\n## Frontier")
    for co in ("W", "R"):
        pr = [best(i) for i in r1 if inst[i]["cohort"] == co and best(i)["proved"] and best(i)["stop"] != "trivial"]
        op = [best(i) for i in r1 if inst[i]["cohort"] == co and not best(i)["proved"]]
        if pr:
            h = max(pr, key=lambda r: (r["U_in"] - r["n"], r["U"], r["cpu_s"]))
            P(f"- hardest {co} proof: {h['id']} (band {h['band']}, U-n={h['U_in'] - h['n']}, n={h['n']}, "
              f"L=U={h['U']}, attempt {h.get('attempt', 1)}, {h['cpu_s']} CPU-s, {h['kind']})")
        if op:
            e = min(op, key=lambda r: (r["U_in"] - r["n"], r["n"], r["id"]))
            P(f"- easiest open {co}: {e['id']} (band {e['band']}, U-n={e['U_in'] - e['n']}, n={e['n']}, "
              f"L={e['L']}, U={e['U']}, cap {e['cap']}, {e['stop']})")
    # shorter programs
    sh = {c["replay_sha"]: c for c in certs if c["kind"] == "newly_shorter_proven"}
    P(f"\nDistinct newly shorter proven programs: {len(sh)}: " +
      ", ".join(f"{c['id']} {c['U_before']}->{c['U']} ({c['cohort']})" for c in sh.values()))
    feas = [r for r in list(r1.values()) + list(r2.values()) if not r["proved"] and r["U"] is not None
            and r["U"] < r["U_in"]]
    P(f"Shorter feasible but unproved: {len(feas)} {[r['id'] for r in feas]}")
    # training parents
    P("\n## Distinct eligible TRAIN parents with certified labels (E_transitions.jsonl)\n")
    P("| band (of instance) | whole (initial-state) parents | late-suffix parents | whole transitions | "
      "suffix transitions |")
    P("|---|---|---|---|---|")
    for b in BAND_NAMES:
        tw = [t for t in trans if t["split"] == "train" and inst[t["instance"]]["band"] == b
              and t["proof_scope"] == "whole"]
        ts = [t for t in trans if t["split"] == "train" and inst[t["instance"]]["band"] == b
              and t["proof_scope"] == "residual_suffix"]
        if tw or ts:
            P(f"| {b} | {len({t['parent'] for t in tw})} | {len({t['parent'] for t in ts})} | {len(tw)} | {len(ts)} |")
    tw = {t["parent"] for t in trans if t["split"] == "train" and t["proof_scope"] == "whole"}
    ts = {t["parent"] for t in trans if t["split"] == "train" and t["proof_scope"] == "residual_suffix"}
    P(f"| all | {len(tw)} | {len(ts)} | union {len(tw | ts)} parents | |")
    ev = {t["parent"] for t in trans if t["split"] == "eval"}
    P(f"Eval parents with labels (not for fitting): {len(ev)}")
    # CPU by phase
    led = collections.defaultdict(float)
    for r in jl(FR / "E_ledger.jsonl"):
        led[r.get("phase", "other")] += r["cpu_s"]
    P(f"\n## CPU by phase (s)\n{ {k: round(v, 1) for k, v in sorted(led.items())} } total {round(sum(led.values()), 1)}; "
      f"search {round(led['search'], 1)} of 47,520")
    ru = resource.getrusage(resource.RUSAGE_SELF)
    with open(FR / "E_ledger.jsonl", "a") as fh:
        fh.write(json.dumps(dict(label="final_tables", cpu_s=round(ru.ru_utime + ru.ru_stime, 3), phase="report"),
                            separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
