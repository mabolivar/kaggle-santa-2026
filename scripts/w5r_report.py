"""Builds docs/plans/w5r_data/report_tables.md from the saved data (reads only; not part of the frozen code hashes)."""
import json
from pathlib import Path


def jl(p):
    return [json.loads(l) for l in open(p)] if Path(p).exists() else []


def tbl(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def coverage(rows, label):
    d1 = [r for r in rows if r["depth"] == 1]
    comp = [r for r in rows if r.get("complete")]
    states = {r["state_key"] for r in comp}
    pairs = [r for r in comp if r.get("pair")]
    ties = [r for r in comp if r.get("tie")]
    wins = [r for r in comp if r.get("proposal_status") == "p_wins"]
    prev = [r for r in comp if r.get("prevention_correction")]
    sec = [r for r in comp if r.get("second_decision_correction")]
    hits = sum(1 for r in rows for q in r.get("queried", []) if str(q.get("provenance", "")).startswith(("cache", "reused")))
    fresh = sum(1 for r in rows for q in r.get("queried", []) if q.get("provenance") == "fresh")
    miss = sum(1 for r in rows if r["depth"] and not r.get("complete") and r.get("retention_reason") not in ("terminal", "singleton_menu"))
    ret = sum(1 for r in rows if r.get("retention") == "retained")
    return [label, len(d1), len(states), len(pairs), len(ties), len(wins), len(prev), len(sec), fresh, hits, miss, ret]


def build(DATA, m, ROOT):
    DATA = Path(DATA)
    out = []
    cov = []
    r0 = jl(DATA / "visits_r0.jsonl")
    if r0:
        qs = [q for r in r0 for q in r["queried"]]
        pairs0 = 0
        for r in r0:
            ok = [q for q in r["queried"] if q["status"] == "ok"]
            pairs0 += sum(1 for i in range(len(ok)) for j in range(i + 1, len(ok)) if ok[i]["length"] != ok[j]["length"])
        cov.append(["r0 shared", len(r0), len({r["state_key"] for r in r0}), pairs0, "-", "-", "-", "-",
                    sum(1 for q in qs if q["provenance"] == "fresh"), sum(1 for q in qs if q["provenance"] != "fresh"),
                    sum(1 for q in qs if q["status"] != "ok"), "-"])
    arms = {}
    for r in (1, 2):
        for arm in ("S", "D"):
            rows = jl(DATA / f"visits_r{r}_{arm}.jsonl")
            arms[(r, arm)] = rows
            if rows:
                cov.append(coverage(rows, f"r{r} {arm}"))
    out.append("## Coverage per round and arm\n")
    out.append(tbl(["round/arm", "visits", "distinct states", "strict pairs", "ties", "p wins", "prevention corr.",
                    "2nd-decision corr.", "fresh Qrolls", "cache hits/reuse", "missing labels", "retained rows"], cov))
    st = DATA / "round0_sign_table.json"
    if st.exists():
        t = json.load(open(st))
        out.append("\n## Round-0 sign table\n")
        out.append(tbl(["parent", "menu", "baseline", "alt lens", "improves", "worse"],
                       [[r["parent"], r["menu_size"], r["baseline_len"], r["alt_lens"], r["improves"], r["worse"]] for r in t["rows"]]))
        out.append(f"\nparents improving {t['parents_improving']}, parents worse {t['parents_worse']}, gate pass {t['gate_pass']}")
    ck = []
    from santa.w5r_features import FEATURE_NAMES
    for n in ("w0", "S_w1", "D_w1", "S_w2", "D_w2"):
        p = DATA / f"ckpt/{n}.json"
        if p.exists():
            c = json.load(open(p))
            ck.append([n, c["checkpoint_hash"][:12], c["n_pairs"], round(c["objective_first"], 4), round(c["objective_last"], 4)] + [round(x, 3) for x in c["w"]])
    if ck:
        out.append("\n## Checkpoints and coefficients\n")
        out.append(tbl(["ckpt", "hash", "pairs", "obj0", "obj400"] + list(FEATURE_NAMES), ck))
    tp = m["trace_parent"]["id"]
    out.append(f"\n## Same-parent trace: {tp}\n")
    tr = []
    for r in r0:
        if r["parent"] == tp:
            tr.append(["0", "shared", 1, "-", "-", [(q["index"], q["length"], q["provenance"]) for q in r["queried"]], "-", "-"])
    for (r, arm), rows in sorted(arms.items()):
        for x in rows:
            if x["parent"] == tp:
                tr.append([r, arm, x["depth"], x.get("policy_hash", "")[:8] if x.get("policy_hash") else "",
                           f"p#{x.get('proposed_index')} e#{x.get('executed_index', '-')} mix={x.get('mix', '-')}",
                           [(q["index"], q["reason"], q.get("length"), q.get("provenance")) for q in x.get("queried", [])],
                           x.get("proposal_status"), x.get("state_key", "")[:8]])
    out.append(tbl(["round", "arm", "depth", "ckpt", "proposal/exec", "queried (idx, reason, len, prov)", "status", "state"], tr))
    rec = [(r, arm, x["parent"]) for (r, arm), rows in arms.items() for x in rows if x.get("recovery_after_mistake")]
    out.append(f"\nrecovery-after-mistake traces observed: {rec if rec else 'none'}")
    cr = DATA / "checks_results.json"
    if cr.exists():
        c = json.load(open(cr))
        names = ["B", "U0", "U1", "U2", "S2", "D2", "D-root"]
        rows = []
        for par, res in c["parents"].items():
            rows.append([par] + [f"{res[n]['length']}{'' if res[n]['status']=='ok' else '!'+res[n]['status']}" for n in names] +
                        [res["B"]["incumbent_len"], res["B"]["matches_incumbent"]])
        out.append("\n## Check parents: paired raw replay lengths\n")
        out.append(tbl(["parent"] + names + ["incumbent", "B==incumbent sha"], rows))
        for n in ("S2", "D2", "D-root", "U"):
            w = t_ = l = 0
            sav = []
            for par, res in c["parents"].items():
                B = res["B"]["length"]
                L = (sum(res[f"U{s}"]["retained_length"] for s in range(3)) / 3) if n == "U" else res[n]["retained_length"]
                raw = (sum(res[f"U{s}"]["length"] if res[f"U{s}"]["length"] is not None else B for s in range(3)) / 3) if n == "U" else (res[n]["length"] if res[n]["length"] is not None else B)
                w += raw < B; t_ += raw == B; l += raw > B
                sav.append(max(0, B - raw))
            sens = sum(sav) - max(sav) if sav else 0
            out.append(f"- {n} vs B: W/T/L {w}/{t_}/{l}; retained savings {sum(sav):.2f}; without largest win {sens:.2f}")
    lg = jl(DATA / "ledger.jsonl")
    ph = {}
    for r in lg:
        ph[r["phase"]] = ph.get(r["phase"], 0) + r["cpu_s"]
    out.append("\n## Ledger CPU by phase\n")
    out.append(tbl(["phase", "cpu_s"], [[k, round(v, 2)] for k, v in ph.items()] + [["TOTAL", round(sum(ph.values()), 2)]]))
    (DATA / "report_tables.md").write_text("\n".join(out) + "\n")
    print("\n".join(out))
