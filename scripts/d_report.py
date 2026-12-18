"""Lane D reporting (owner 7839310742 interpretation rules; analysis only, frozen protocol untouched).

Reads docs/plans/frontier/D_run/* (+ E_certified/E_split for label origins, train rows only) and writes
docs/plans/frontier/D_report.json and D_report.md.

Rules applied here:
  * expert coverage measured before any label injection (fit0 coverage, unassisted menu);
    menu misses kept apart from proven ranking errors
  * per round and per distinct parent: visited / eligible / queried / certified / abstained states;
    out-of-scope (>8 targets, outside priority window) apart from timeouts
  * a strict error = certified worse (1 + L(chosen successor) > U(state), the better write replayed);
    disagreements without that proof are not mistakes
  * forced probes: diagnostic only; natural recovery counts, savings gates and unassisted eval exclude them;
    recovery = learner-only continuation from the same naturally mistaken prefix; no continuation -> unmeasured
  * labels split: whole demonstrations (first write / later steps), late suffixes, learner corrections
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from santa import frontier_d as F  # noqa: E402

import os  # noqa: E402

FR = Path(os.environ.get("D_OUT", ROOT / "docs/plans/frontier"))
RUN = FR / "D_run"
EFR = Path(os.environ.get("D_EFR", "/home/user/wt3/fE/docs/plans/frontier"))


def jl(p):
    if not p.exists():
        return []
    out = []
    for line in open(p):
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def jload(p, default=None):
    try:
        return json.load(open(p))
    except Exception:  # noqa: BLE001
        return default


def origins(split, P):
    """state key (regs, rem) of every certified train write -> W0 (first write of a whole demo), W (later step
    of a whole demo) or R (late suffix)."""
    org = {}
    for c in jl(EFR / "E_certified.jsonl"):
        if c.get("split") != "train" or c.get("parent") not in split["train"]:
            continue
        p = P.get(c["parent"])
        if p is None:
            continue
        full = [tuple(i) for i in c["program"]]
        try:
            canon, states = F.canonicalize(p, full)
        except Exception:  # noqa: BLE001
            continue
        k = c["prefix_len"]
        for t in range(k, len(full)):
            s = states[t]
            key = (tuple(s.regs), tuple(sorted(s.rem)))
            tag = ("W0" if t == 0 else "W") if k == 0 else "R"
            if key not in org or (org[key] == "R" and tag != "R"):
                org[key] = tag
    return org


def main():
    final = jload(RUN / "final.json", {})
    events = jl(RUN / "events.jsonl")
    dec = jl(RUN / "decisions.jsonl")
    eps = jl(RUN / "episodes.jsonl")
    sav = jload(RUN / "savings.json", []) or []
    ev = jload(RUN / "eval.json", {}) or {}
    labels = jl(RUN / "labels.jsonl")
    queries = jl(RUN / "queries.jsonl")
    split = json.load(open(EFR / "E_split.json"))
    rep = {}

    # ---- coverage before label injection (fit0 event) and menu misses
    fit0 = next((e for e in events if e.get("phase") == "fit0"), {})
    rep["expert_coverage_unassisted"] = fit0.get("coverage")
    rep["ingest"] = next((e for e in events if e.get("phase") == "ingest"), {})

    # ---- per round / per parent state accounting
    acc = defaultdict(lambda: defaultdict(int))
    parents_r = defaultdict(set)
    first_mis = {}
    for d in dec:
        k = (d["round"], d["ep"])
        if d.get("status") == "mistake" and d.get("executed") == "learner" and k not in first_mis:
            first_mis[k] = d["step"]
    for d in dec:
        r = d["round"]
        nrem = len(d["state"]["rem"])
        q = d.get("expert_query")
        row = acc[r]
        row["visited"] += 1
        parents_r[r].add(d["parent"])
        if q == "cached":
            row["eligible"] += 1
            row["certified_cached"] += 1
        elif isinstance(q, dict):
            row["eligible"] += 1
            row["queried"] += 1
            if q.get("exact"):
                row["certified_fresh"] += 1
            elif q.get("stop") in ("cpu_cap", "memory"):
                row["timeout"] += 1
            else:
                row["query_not_exact"] += 1
        else:
            fm = first_mis.get((r, d["ep"]))
            if nrem > 8:
                row["out_of_scope_targets_gt8"] += 1
            elif fm is not None and d["step"] - fm >= 4:
                row["out_of_scope_priority_window"] += 1
            else:
                row["not_queried_other"] += 1
        st = d.get("status")
        row["status_" + st] += 1
        if st in ("abstain", "unknown"):
            row["abstained"] += 1
        if d.get("expert_menu_miss"):
            row["expert_menu_miss"] += 1
        if st == "mistake":
            row["strict_error_executed" if d.get("executed") == "learner" else "strict_error_prevented"] += 1
        elif st == "unknown":
            row["disagreement_unproven"] += 1
    per_parent = defaultdict(lambda: defaultdict(int))
    for d in dec:
        pp = per_parent[f'{d["round"]}|{d["parent"]}']
        pp["visited"] += 1
        q = d.get("expert_query")
        pp["certified"] += int(q == "cached" or (isinstance(q, dict) and bool(q.get("exact"))))
        pp["queried"] += int(isinstance(q, dict))
        pp["strict_errors"] += int(d.get("status") == "mistake")
        pp["abstained"] += int(d.get("status") in ("abstain", "unknown"))
    rep["per_round"] = {r: dict(v, distinct_parents=len(parents_r[r])) for r, v in sorted(acc.items())}
    rep["per_round_parent"] = {k: dict(v) for k, v in sorted(per_parent.items())}

    # ---- recoveries: natural only (forced = diagnostic)
    nat, forced = [], []
    for e in eps:
        for mk in e.get("mistakes", [])[:1]:
            nat.append(dict(parent=e["parent"], round=e["round"], cont=mk.get("cont"), r_succ=mk.get("r_succ"),
                            recovered=mk.get("recovered"),
                            measured=mk.get("cont") is not None and mk.get("r_succ") is not None))
        if "forced" in e:
            mk = e["forced"]
            forced.append(dict(parent=e["parent"], round=e["round"], cont=mk.get("cont"), r_succ=mk.get("r_succ"),
                               recovered=mk.get("recovered")))
    nat_rec_parents = sorted({x["parent"] for x in nat if x["recovered"]})
    rep["natural_mistakes"] = dict(n=len(nat), measured=sum(x["measured"] for x in nat),
                                   unmeasured=sum(not x["measured"] for x in nat),
                                   recovered=sum(bool(x["recovered"]) for x in nat),
                                   recovered_parents=nat_rec_parents, rows=nat)
    rep["forced_probes_diagnostic"] = dict(n=len(forced), recovered=sum(bool(x["recovered"]) for x in forced),
                                           note="diagnostic only; excluded from recovery gates and evaluation")
    nsav = [x for x in sav if x.get("kind") == "natural"]
    vals = sorted((x["saving"] for x in nsav if x.get("saving") is not None), reverse=True)
    rep["savings_natural"] = dict(n=len(nsav), measured=len(vals), unmeasured=len(nsav) - len(vals),
                                  total=sum(vals), excl_best=sum(vals[1:]) if vals else 0,
                                  parents_positive=sorted({x["parent"] for x in nsav if (x.get("saving") or 0) > 0}),
                                  rows=nsav)

    # ---- evaluation (unassisted, same menu for every learned policy)
    n_items_total = len(split["eval"]) + sum(1 for i, s in split.get("instances", {}).items()
                                             if s == "eval" and "@" in i)
    evs = {}
    for k, v in ev.items():
        evs[k] = dict(n=len(v), completed=sum(bool(x["completed"]) for x in v),
                      replayed_incl_fallback=sum(x["replayed"] for x in v),
                      whole=dict(n=sum("@" not in x["id"] for x in v),
                                 replayed=sum(x["replayed"] for x in v if "@" not in x["id"]),
                                 completed=sum(bool(x["completed"]) for x in v if "@" not in x["id"])),
                      suffix=dict(n=sum("@" in x["id"] for x in v),
                                  replayed=sum(x["replayed"] for x in v if "@" in x["id"]),
                                  completed=sum(bool(x["completed"]) for x in v if "@" in x["id"])))
    rep["eval"] = dict(items_total=n_items_total, items_evaluated=(evs.get("dagger") or {}).get("n", 0),
                       complete=bool(evs) and evs.get("dagger", {}).get("n", 0) == n_items_total, by_policy=evs)
    d_, s_ = evs.get("dagger"), evs.get("static")
    beats_static = None if not (d_ and s_) else (d_["replayed_incl_fallback"] < s_["replayed_incl_fallback"])

    # ---- labels by origin
    import importlib.util
    spec = importlib.util.spec_from_file_location("fd", ROOT / "scripts/frontier_d.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    load_ids = m.load_ids
    P = load_ids(sorted(set(split["train"])))
    org = origins(split, P)
    lab = defaultdict(lambda: defaultdict(int))
    for x in labels:
        st = x["state"]
        key = (tuple(st["regs"]), tuple(sorted(st["rem"])))
        o = org.get(key, "learner_correction")
        lab[o]["states"] += 1
        lab[o]["pos"] += len(x["pos"])
        lab[o]["neg"] += len(x["neg"])
        lab[o]["pair_states"] += int(bool(x["pos"]) and bool(x["neg"]))
    par = defaultdict(set)
    for x in labels:
        st = x["state"]
        par[org.get((tuple(st["regs"]), tuple(sorted(st["rem"]))), "learner_correction")].add(x["parent"])
    rep["labels_by_origin"] = {k: dict(v, parents=len(par[k])) for k, v in lab.items()}
    rep["labels_by_origin_legend"] = dict(W0="whole demonstration, first write", W="whole demonstration, later step",
                                          R="late suffix certificate", learner_correction="learner-visited state")
    rep["queries"] = dict(n=len(queries), timeouts=sum(q.get("stop") in ("cpu_cap", "memory") for q in queries),
                          exact=sum(bool(q.get("exact")) for q in queries),
                          cpu_s=round(sum(q.get("cpu_s", 0) for q in queries), 2))
    rep["gates"] = dict(natural_recovery_parents=len(nat_rec_parents),
                        savings_natural_excl_best=rep["savings_natural"]["excl_best"],
                        beats_matched_static=beats_static,
                        eval_complete=rep["eval"]["complete"])
    rep["gates"]["advance"] = bool(len(nat_rec_parents) >= 3 and rep["savings_natural"]["excl_best"] > 0
                                   and beats_static is True)
    rep["gates"]["verdict"] = ("advance" if rep["gates"]["advance"] else
                               ("inconclusive (incomplete comparison)" if not rep["eval"]["complete"]
                                else "no advancement"))
    rep["frozen_final_summary"] = {k: v for k, v in final.items() if k != "savings"}
    rep["first_correction"] = jload(RUN / "first_correction.json", {})
    json.dump(rep, open(FR / "D_report.json", "w"), indent=1, default=str)
    print(json.dumps(dict(gates=rep["gates"], eval=rep["eval"]["by_policy"], labels=rep["labels_by_origin"],
                          per_round={r: {k: v for k, v in x.items() if k in ("visited", "eligible", "queried",
                                                                             "certified_cached", "certified_fresh",
                                                                             "abstained", "timeout",
                                                                             "strict_error_executed")}
                                     for r, x in rep["per_round"].items()},
                          natural=dict((k, v) for k, v in rep["natural_mistakes"].items() if k != "rows"),
                          coverage=rep["expert_coverage_unassisted"]), default=str))


if __name__ == "__main__":
    main()
