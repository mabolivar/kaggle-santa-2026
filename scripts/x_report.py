"""Lane X report tables (formatting only; written after the runs started, outside the frozen hash list).

Reads X_manifest.json, X_results.jsonl, X_ledger.jsonl, E_ledger.jsonl (lane E, read-only) and E_runs depth
records for the baseline's time to a bound. Writes docs/plans/frontier/X_summary.json and prints markdown.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FR = ROOT / "docs/plans/frontier"
EFR = Path("/home/user/wt3/fE/docs/plans/frontier")
ARMS = ("arm1", "arm2", "arm3")


def sim(starts, targets, limit, registers, prog):
    """Independent replay (no santa imports): returns instruction count; raises on any illegal step."""
    regs = [None] * registers
    for k, v in enumerate(starts):
        regs[k] = v
    rem = set(targets) - set(starts)
    for op, i, j, d in prog:
        a, b = regs[i], regs[j]
        assert a is not None and b is not None, "undefined source"
        if op == "+":
            v = a + b
        elif op == "-":
            v = a - b
        elif op == "*":
            v = a * b
        else:
            assert b != 0 and a % b == 0, "inexact division"
            v = a // b
        assert 0 < v <= limit, "value out of range"
        regs[d] = v
        rem.discard(v)
    assert not rem, "targets missing"
    return len(prog)


def original(pid):
    import csv
    for r in csv.DictReader(open(ROOT / "data/practice_puzzles.csv")):
        if r["id"] == pid:
            return (json.loads(r["starting_values"]), json.loads(r["targets"]), int(r["value_limit"]),
                    int(r["registers"]))
    raise KeyError(pid)


def replay(case, r):
    """Original-puzzle replay of the certified program: E incumbent (prefix + suffix) or the arm's new program."""
    pid, _, t = case["id"].partition("@")
    inc = [tuple(i) for i in json.load(open(FR / "E_inc" / f"{pid}.json"))["program"]]
    t = int(t) if t else 0
    full = [tuple(i) for i in r["new_program_full"]] if r.get("new_program_full") else inc
    assert full[:t] == inc[:t], "prefix changed"
    st, tg, lim, regs = original(pid)
    tot = sim(st, tg, lim, regs, full)
    return dict(total=tot, prefix=t, suffix_writes=tot - t)


def main():
    man = json.load(open(FR / "X_manifest.json"))
    res = {}
    for l in open(FR / "X_results.jsonl"):
        r = json.loads(l)
        res[(r["id"], r["arm"])] = r
    rows = []
    for c in man["cases"]:
        row = dict(id=c["id"], parent=c["parent"], band=c["band"], n=c["n"], U=c["U"], cohort=c["cohort"],
                   retry_selected=c["baseline"]["retry_selected"], bound_active=c["arm3_bound_active"],
                   E=dict(proved=c["baseline"]["proved"], L=c["baseline"]["L"], cpu_s=c["baseline"]["cpu_s"],
                          attempt=c["baseline"]["attempt"]))
        for a in ARMS:
            r = res.get((c["id"], a))
            if r is None:
                row[a] = dict(status="not_run")
                continue
            rp = None
            if r.get("proved") or r.get("new_program_full"):
                try:
                    rp = replay(c, r)
                    rp["ok"] = rp["suffix_writes"] == r.get("U") and (not r.get("proved") or r.get("L") == r.get("U"))
                except AssertionError as e:
                    rp = dict(ok=False, error=str(e))
            row[a] = dict(status=r["status"], replay=rp, stats=r.get("stats"), stop=r.get("stop"), proved=bool(r.get("proved")), L=r.get("L"), U=r.get("U"),
                          cpu_s=r.get("cpu_s"), cpu_to_L_s=r.get("cpu_to_L_s"), kind=r.get("kind"),
                          setup_cpu_s=r.get("setup_cpu_s"), depths=r.get("depths"),
                          checkpoints=r.get("checkpoints"), discrepancy=r.get("discrepancy"))
        rows.append(row)
    # paired proofs, matched cases (both arms ran a complete-or-capped search; unsupported excluded)
    pairs = {}
    for i, a in enumerate(ARMS):
        for b in ARMS[i + 1:]:
            m = [r for r in rows if r[a]["status"] not in ("unsupported", "not_run")
                 and r[b]["status"] not in ("unsupported", "not_run")]
            wa = [r["id"] for r in m if r[a]["proved"] and not r[b]["proved"]]
            wb = [r["id"] for r in m if r[b]["proved"] and not r[a]["proved"]]
            both = [r["id"] for r in m if r[a]["proved"] and r[b]["proved"]]
            cpu_both = {r["id"]: (r[a]["cpu_s"], r[b]["cpu_s"]) for r in m if r[a]["proved"] and r[b]["proved"]}
            pairs[f"{a}_vs_{b}"] = dict(matched=len(m), both_proved=len(both), a_only=wa, b_only=wb,
                                        cpu_both_proved=cpu_both)
    sup = lambda r, a: r[a]["status"] not in ("unsupported", "not_run")  # noqa: E731
    common = [r for r in rows if all(sup(r, a) for a in ARMS)]
    pairs["common_intersection"] = dict(ids=[r["id"] for r in common],
                                        proved={a: sum(r[a]["proved"] for r in common) for a in ARMS},
                                        cpu_s={a: round(sum(r[a]["cpu_s"] or 0 for r in common), 1) for a in ARMS})
    unres = [r for r in rows if r["cohort"] == "R" and not r["E"]["proved"]]
    primary = {a: dict(cases=len(unres), supported=sum(sup(r, a) for r in unres),
                       gained_proof=[r["id"] for r in unres if r[a].get("proved")]) for a in ARMS}
    lost = {a: [r["id"] for r in rows if r["E"]["proved"] and sup(r, a) and not r[a].get("proved")] for a in ARMS}
    tot = {a: dict(proved=sum(r[a].get("proved", False) for r in rows),
                   unsupported=[r["id"] for r in rows if r[a]["status"] == "unsupported"],
                   interrupted=[r["id"] for r in rows if r[a]["status"] == "interrupted"],
                   not_run=[r["id"] for r in rows if r[a]["status"] == "not_run"],
                   cpu_s=round(sum(r[a].get("cpu_s") or 0 for r in rows), 1),
                   shorter=[r["id"] for r in rows if r[a].get("kind") == "newly_shorter_proven"],
                   discrepancies=[r["id"] for r in rows if r[a].get("discrepancy")]) for a in ARMS}
    xl = [json.loads(l) for l in open(FR / "X_ledger.jsonl")]
    el = sum(float(json.loads(l).get("cpu_s") or 0) for l in open(EFR / "E_ledger.jsonl"))
    xcpu = sum(float(r.get("cpu_s") or 0) for r in xl)
    out = dict(primary_unresolved=primary, solved_lost=lost, rows=rows, pairs=pairs, totals=tot, ledger=dict(E_cpu_s=round(el, 1), X_cpu_s=round(xcpu, 1),
                                                               remaining=round(47520 - el - xcpu, 1)))
    (FR / "X_summary.json").write_text(json.dumps(out, indent=1) + "\n")
    print("| # | case | band | n | U | E base (att, proved, L, cpu) | arm1 | arm2 | arm3 |")
    print("|---|---|---|---|---|---|---|---|---|")

    def cell(x):
        if x["status"] in ("unsupported", "not_run"):
            return x["status"]
        return f"{'P' if x['proved'] else x['status']} L={x['L']} {x['cpu_s']}s"
    for i, r in enumerate(rows):
        e = r["E"]
        print(f"| {i} | {r['id']}{' (retry-sel)' if r['retry_selected'] else ''} | {r['band']} | {r['n']} | {r['U']} | "
              f"a{e['attempt']} {'P' if e['proved'] else 'T'} L={e['L']} {e['cpu_s']}s | "
              + " | ".join(cell(r[a]) for a in ARMS) + " |")
    print(json.dumps(dict(primary=primary, lost=lost, pairs=pairs, totals=tot, ledger=out["ledger"]), indent=1))


if __name__ == "__main__":
    main()
