#!/usr/bin/env python3
"""Aggregate rows_<split>.jsonl into the G report tables (stdout markdown + summary json)."""
import json
import os
import random
import sys

D = os.path.join(os.path.dirname(__file__), "..", "docs/plans/rank_generate-data")


def load(split):
    fn = os.path.join(D, f"rows_{split}.jsonl")
    return [json.loads(x) for x in open(fn)] if os.path.exists(fn) else []


def boot(vals, n=2000, seed=0):
    rng = random.Random(seed)
    k = len(vals)
    s = sorted(sum(vals[rng.randrange(k)] for _ in range(k)) for _ in range(n))
    return s[int(0.025 * n)], s[int(0.975 * n)]


def paired(rows, fam, key):
    """delta = arm - control (negative = arm shorter)."""
    d = {r["puzzle"]: r["arms"][fam][key] - r["control"][key] for r in rows}
    v = list(d.values())
    w = sum(x < 0 for x in v); t = sum(x == 0 for x in v); l = sum(x > 0 for x in v)
    tot = sum(v)
    best = min(d, key=d.get) if d else None
    worst = max(d, key=d.get) if d else None
    drop = tot - d[best] if best and d[best] < 0 else tot
    lo, hi = boot(v) if v else (0, 0)
    return {"n": len(v), "sum": tot, "W/T/L": f"{w}/{t}/{l}", "drop_largest_win": drop,
            "boot95": [lo, hi], "largest_win": (best, d[best]) if best and d[best] < 0 else None,
            "largest_loss": (worst, d[worst]) if worst and d[worst] > 0 else None}


def state_stats(rows, fam):
    S = [s for r in rows for s in r["states"]]
    out = {"states": len(S), "extras_present": 0, "family_commit": 0, "family_commit_differs": 0, "strict_gain": 0,
           "tie_flip": 0, "changed": 0, "local_saving": 0, "n11_changed": 0, "n11_gain": 0}
    fp, cp, ua, tags = set(), set(), set(), {}
    for s in S:
        b, a, n = s["base"], s[fam], s["n11"]
        if a["n_plans"] > b["n_plans"]:
            out["extras_present"] += 1
        ch = a["changed"]
        out["changed"] += ch
        if a["family"]:
            out["family_commit"] += 1
        if a["family"] and ch:
            out["family_commit_differs"] += 1
            fp.add(s["puzzle"])
            tags[a["tag"].split(":")[1] if a["tag"] else "?"] = tags.get(a["tag"].split(":")[1] if a["tag"] else "?", 0) + 1
        if ch:
            cp.add(s["puzzle"])
            ua.add(a["hash"])
        if ch and a["cost"] is not None and b["cost"] is not None and a["cost"] < b["cost"]:
            out["strict_gain"] += 1
            out["local_saving"] += b["cost"] - a["cost"]
        elif ch and not a["family"]:
            out["tie_flip"] += 1
        if n["hash"] != b["hash"]:
            out["n11_changed"] += 1
            if n["cost"] is not None and b["cost"] is not None and n["cost"] < b["cost"]:
                out["n11_gain"] += 1
    out["puzzles_family_commit_differs"] = len(fp)
    out["puzzles_any_changed"] = len(cp)
    out["unique_changed_actions"] = len(ua)
    out["family_commit_tags"] = tags
    out["selection_frequency_given_extras"] = round(out["family_commit"] / max(1, out["extras_present"]), 4)
    return out


def main(split):
    rows = load(split)
    print(f"## {split}: {len(rows)} puzzles")
    ctl = sum(r["control"]["physical"] for r in rows); cv = sum(r["control"]["virtual"] for r in rows)
    ccpu = sum(r["control"]["cpu"] for r in rows)
    print(f"control: virtual {cv}, physical {ctl}, CPU {ccpu:.0f} s, unverified {sum(not r['control']['verified'] for r in rows)}")
    res = {}
    for fam in [f for f in ("chain", "qr") if rows and f in rows[0]["arms"]]:
        ss = state_stats(rows, fam)
        pv, pp = paired(rows, fam, "virtual"), paired(rows, fam, "physical")
        cpu = sum(r["arms"][fam]["cpu"] for r in rows)
        # reversal: local strict gain at the first-change state but final physical worse
        rev, locg = 0, 0
        for r in rows:
            a = r["arms"][fam]
            if not a.get("changed"):
                continue
            st = next(s for s in r["states"] if s[fam].get("first_change"))
            b, x = st["base"]["cost"], st[fam]["cost"]
            if b is not None and x is not None and x < b:
                locg += 1
                rev += a["physical"] > r["control"]["physical"]
        hind = sum(min([r["control"]["physical"]] + [r["arms"][f]["physical"] for f in r["arms"]]) - r["control"]["physical"] for r in rows)
        res[fam] = {"states": ss, "virtual": pv, "physical": pp, "arm_cpu": round(cpu, 1),
                    "puzzles_changed": sum(r["arms"][fam].get("changed", False) for r in rows),
                    "first_change_local_gain_puzzles": locg, "physical_reversals": rev, "hindsight_min_diag": hind,
                    "gen_cpu_tail": round(sum(r["arms"][fam].get("cpu_gen_tail", 0) for r in rows), 2),
                    "verify_cpu": round(sum(r["arms"][fam].get("cpu_verify", 0) for r in rows), 2),
                    "unverified": sum(not r["arms"][fam].get("verified", True) for r in rows)}
    res["control"] = {"virtual": cv, "physical": ctl, "cpu": round(ccpu, 1),
                      "hook_cpu": {k: round(sum(r["control"]["hook_cpu"][k] for r in rows), 1) for k in rows[0]["control"]["hook_cpu"]} if rows else {}}
    # M12 coverage
    mine = m12 = both = st_m = 0
    for r in rows:
        for s in r["states"]:
            a, b = set(s["qr_bundles"]["mine"]), set(s["qr_bundles"]["m12"])
            mine += len(a); m12 += len(b); both += len(a & b); st_m += bool(a)
    res["m12_coverage"] = {"my_bundle_helpers": mine, "m12_helpers": m12, "both": both, "states_with_my_bundle": st_m}
    mot = {}
    for r in rows:
        for k, v in r["control"]["motifs"].items():
            mot[k] = mot.get(k, 0) + v
    res["control_motifs"] = mot
    print(json.dumps(res, indent=1))
    json.dump(res, open(os.path.join(D, f"summary_{split}.json"), "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "train")
