"""U6 integration (parallel Pulse plan): U1 alternative families x U2 union selection on U4 cuts.

Opt-in research adapter. Nothing here is used by a default path. U1 (`pulse_families`), U2
(`pulse_union`) and U4 (`pulse_overlap`) are called as libraries and are not modified.

Per exported U4 cut (fixture v1 record + sidecar meta):

  1. validate     the record (U2 `load_fixture` and U4 `validate_record`, both replay every plan),
                  then rebuild the cut from the verified incumbent (`DagState`, `Cut`, `describe`)
                  and require S, D, k and |N| to equal the record and sidecar ("replay validation").
  2. generate     U1 `gen_plans(S, goal, limit, hmax, node_cap)` once per goal in D, witnesses by
                  `witness_for_set`; identical generation feeds both families.
  3. retain       per goal, K plans under `shortest` and under `helper_div` (U1 `retain`), with
                  T = D. Optionally the cut's own baseline plan is added outside K.
  4. select       U2 `build_options` (incidental prefixes on), `greedy_select` and `exact_select`
                  on the identical options; the union witness is replayed by `replay_union`.
  5. physical     a union with <= |N| - 1 writes is spliced into the incumbent with U4 `splice`
                  (acyclic check), allocated by `virtual_registers.squeeze` (48 registers) and
                  verified with `check_program` on the whole puzzle; kept only if strictly shorter.

The control is U4's original repair on the same cut (`pulse_overlap.try_cut`, the exact relaxed
helper oracle) under a deadline equal to the arm's end-to-end CPU on that cut.

Cost of a union = distinct writes; a strict local improvement needs cost <= |N| - 1. On a cut that
the exact oracle proved infeasible at its k, such a union contradicts the oracle and is reported
as a correctness discrepancy (blocks the arm).
"""
from __future__ import annotations

import json
import time

from . import pulse_families as pf
from . import pulse_overlap as po
from . import pulse_union as pu
from .pulse_dag import DagState
from .pulse_types import Limits, Recipe, replay_recipes
from .verify import check_program
from .virtual_registers import squeeze

FAMILIES = ("shortest", "helper_div")
SELECTORS = ("greedy", "exact")
META_KEYS = {"id", "puzzle", "N", "k", "baseline_writes", "removed_targets", "anchor", "roots",
             "kind", "with_anchor", "differs_from_control", "incumbent_len", "oracle_status"}


class ValidationError(ValueError):
    pass


# --------------------------------------------------------------------------- inputs
def load_exchange(cuts_path, meta_path):
    """[(record, meta)] with every record validated and replayed by two independent loaders."""
    with open(cuts_path) as fh:
        recs = [json.loads(line) for line in fh]
    metas = {}
    with open(meta_path) as fh:
        meta_lines = fh.readlines()
    for line in meta_lines:
        m = json.loads(line)
        if m["id"] in metas:
            raise ValidationError(f"duplicate meta id {m['id']}")
        metas[m["id"]] = m
    out, seen = [], set()
    for r in recs:
        validate_pair(r, metas.get(r.get("id")))
        if r["id"] in seen:
            raise ValidationError(f"duplicate record id {r['id']}")
        seen.add(r["id"])
        out.append((r, metas[r["id"]]))
    if set(metas) != seen:
        raise ValidationError("meta ids do not match record ids")
    return out


def validate_pair(rec, meta):
    if meta is None:
        raise ValidationError(f"no sidecar meta for {rec.get('id')}")
    missing = META_KEYS - set(meta)
    if missing:
        raise ValidationError(f"{rec['id']}: meta misses {sorted(missing)}")
    try:
        pu.load_fixture(rec)          # U2 loader: keys, ranges, sorted arrays, replay, no dup writes
        po.validate_record(rec)       # U4 loader: same checks, independent code path
    except (pu.FixtureError, ValueError) as e:
        raise ValidationError(f"{rec['id']}: {e}") from e
    if sorted(p["goal"] for p in rec["plans"]) != rec["D"]:
        raise ValidationError(f"{rec['id']}: not exactly one baseline plan per goal")
    if meta["baseline_writes"] != len(meta["N"]):
        raise ValidationError(f"{rec['id']}: baseline_writes != |N|")
    if meta["k"] != len(meta["N"]) - 1 - len(rec["D"]):
        raise ValidationError(f"{rec['id']}: k != |N| - 1 - |D|")
    wr = set()
    for p in rec["plans"]:
        wr |= {s[0] for s in p["steps"]}
    if wr != set(meta["N"]):
        raise ValidationError(f"{rec['id']}: baseline plans do not write exactly N")
    if not set(rec["D"]) <= set(meta["N"]):
        raise ValidationError(f"{rec['id']}: D not within N")


def rebuild_cut(st: DagState, rec, meta):
    """Recompute the cut from the incumbent and require it to match the exported record."""
    c = po.Cut(meta["N"], meta["anchor"], meta["roots"], meta["kind"], meta["with_anchor"])
    if not c.N <= set(st.defs):
        raise ValidationError(f"{rec['id']}: N not in the incumbent DAG")
    po.describe(st, c, check_control=False)
    if c.reason:
        raise ValidationError(f"{rec['id']}: rebuilt cut invalid ({c.reason})")
    if sorted(c.S) != rec["S"] or sorted(c.D) != rec["D"] or c.k != meta["k"]:
        raise ValidationError(f"{rec['id']}: rebuilt S/D/k differ from the record")
    if len(st.program) != meta["incumbent_len"]:
        raise ValidationError(f"{rec['id']}: incumbent length differs")
    if [p["steps"] for p in c.plans] != [p["steps"] for p in sorted(rec["plans"], key=lambda p: p["goal"])]:
        raise ValidationError(f"{rec['id']}: rebuilt baseline plans differ")
    return c


# --------------------------------------------------------------------------- generation
def generate(S, D, limit, hmax, node_cap):
    """U1 generation once per goal. Returns {goal: gen dict with 'plans' and 'witness' lists}."""
    out = {}
    for g in D:
        t = time.process_time()
        res = pf.gen_plans(S, g, limit, hmax, node_cap)
        wit = []
        for P in res["plans"]:
            w = pf.witness_for_set(S, P, g, limit)
            if w is None:
                raise ValidationError(f"no witness for generated plan of {g}")
            wit.append(w)
        res["witness"] = wit
        res["cpu"] = time.process_time() - t
        out[g] = res
    return out


def retain_family(gens, D, policy, K):
    """{goal: [steps]} keeping K plans per goal by U1 `retain` with T = D."""
    pb = {g: gens[g]["plans"] for g in D}
    bit, masks = pf.plan_masks(pb, [g for g in D if pb[g]])
    T = sum(bit.get(v, 0) for v in D)
    fam = {}
    for g in D:
        if not pb[g]:
            fam[g] = []
            continue
        by_mask = {m: w for m, w in zip(masks[g], gens[g]["witness"])}
        fam[g] = [by_mask[m] for m in pf.retain(masks[g], bit[g], T, K, policy)]
    return fam


def family_fixture(rec, fam, with_baseline: bool, tag: str):
    plans = []
    for g in rec["D"]:
        for w in fam.get(g, []):
            plans.append({"goal": g, "steps": [list(s) for s in w]})
    if with_baseline:
        plans += [{"goal": p["goal"], "steps": p["steps"]} for p in rec["plans"]]
    return {"version": 1, "id": f"{rec['id']}#{tag}", "limit": rec["limit"], "S": rec["S"],
            "D": rec["D"], "T": rec["D"], "plans": plans}


# --------------------------------------------------------------------------- selection
def select(fixture: dict, selector: str, node_cap: int = 200_000):
    """Run a U2 selector; returns dict(status, cost, witness, nodes, cpu). The witness is replayed."""
    t = time.process_time()
    fx = pu.load_fixture(fixture)
    opts = pu.build_options(fx)
    if selector == "greedy":
        sel = pu.greedy_select(opts)
    elif selector == "exact":
        sel = pu.exact_select(opts, Limits(max_nodes=node_cap))
    else:
        raise ValueError(selector)
    out = {"status": sel.status, "cost": sel.cost, "nodes": sel.nodes, "witness": None}
    if sel.cost is not None:
        w = pu.union_witness(fx, sel.choice)
        n = pu.replay_union(fx, w)
        if n != sel.cost:
            raise ValidationError(f"{fixture['id']}: replayed {n} writes, claimed {sel.cost}")
        out["witness"] = w
    out["cpu"] = time.process_time() - t
    return out


# --------------------------------------------------------------------------- physical
def physical(st: DagState, cut, witness):
    """Splice, squeeze (48 registers), verify. Returns dict(stage, length, program)."""
    pz = st.puzzle
    recs = tuple(Recipe(op, a, b, r) for r, op, a, b in witness)
    held = replay_recipes(cut.S, recs, pz.value_limit)
    if not cut.D <= held or len({r.result for r in recs}) != len(recs):
        return {"stage": "witness_bad"}
    sp = po.splice(st, cut, recs)
    if sp is None:
        return {"stage": "cyclic"}
    defs, pos, needed = sp
    info: dict = {}
    prog = squeeze(pz, defs, pos, info)
    if prog is None:
        return {"stage": "alloc_fail", "virtual": [len(st.defs), len(needed)]}
    try:
        check_program(pz, prog)
    except Exception as e:  # noqa: BLE001
        return {"stage": "verify_fail", "error": str(e)}
    stage = "verified_shorter" if len(prog) < len(st.program) else "no_strict_gain"
    return {"stage": stage, "length": len(prog), "virtual": [len(st.defs), len(needed)],
            "exact_fit": info.get("exact_fit"), "program": [list(i) for i in prog]}


# --------------------------------------------------------------------------- arms
def run_arm(st: DagState, cut, rec, meta, hmax=2, node_cap=128, K=16, sel_nodes=200_000):
    """Generate once, retain two families, two selectors each, with and without baseline plans.
    Returns a JSON row; CPU of generation is reported once and charged to every combination."""
    t0 = time.process_time()
    w0 = time.monotonic()
    base = meta["baseline_writes"]
    gens = generate(rec["S"], rec["D"], rec["limit"], hmax, node_cap)
    gen_cpu = time.process_time() - t0
    row = {"id": rec["id"], "puzzle": meta["puzzle"], "k": meta["k"], "oracle_status": meta["oracle_status"],
           "baseline_writes": base, "incumbent_len": meta["incumbent_len"], "S": len(rec["S"]),
           "hmax": hmax, "node_cap": node_cap, "K": K, "gen_cpu": round(gen_cpu, 4),
           "gen": {str(g): {"status": r["status"], "nodes": r["nodes"], "plans": len(r["plans"]),
                            "min_writes": min((len(p) for p in r["plans"]), default=None),
                            "helpers_complete": r["helpers_complete"], "cpu": round(r["cpu"], 4)}
                   for g, r in gens.items()},
           "goals_with_plans": sum(1 for g in rec["D"] if gens[g]["plans"]), "arms": {}}
    discrepancy = []
    for fam_name in FAMILIES:
        tr = time.process_time()
        fam = retain_family(gens, rec["D"], fam_name, K)
        ret_cpu = time.process_time() - tr
        for wb in (False, True):
            fx = family_fixture(rec, fam, wb, f"{fam_name}{K}{'+b' if wb else ''}")
            for sname in SELECTORS:
                s = select(fx, sname, sel_nodes)
                arm = {"status": s["status"], "cost": s["cost"], "nodes": s["nodes"],
                       "sel_cpu": round(s["cpu"], 5), "ret_cpu": round(ret_cpu, 5),
                       "plans": len(fx["plans"])}
                if s["cost"] is not None and s["cost"] <= base - 1:
                    arm["below_baseline"] = True
                    # writes = |D| + helpers outside D; the oracle excluded helper budgets
                    # 0..exhausted, so a union with <= |D| + exhausted writes contradicts it
                    exh = meta.get("oracle_exhausted", -1)
                    if meta["oracle_status"] == "infeasible" or (
                            meta["oracle_status"] == "unknown" and exh is not None and exh >= 0
                            and s["cost"] <= len(rec["D"]) + exh):
                        discrepancy.append(f"{fam_name}{'+b' if wb else ''}/{sname}")
                    tp = time.process_time()
                    ph = physical(st, cut, s["witness"])
                    arm["phys_cpu"] = round(time.process_time() - tp, 4)
                    arm["stage"] = ph["stage"]
                    arm["length"] = ph.get("length")
                    arm["virtual"] = ph.get("virtual")
                    if ph["stage"] == "verified_shorter":
                        arm["program"] = ph["program"]
                    arm["witness"] = s["witness"]
                row["arms"][f"{fam_name}{'+b' if wb else ''}/{sname}"] = arm
    row["discrepancy"] = discrepancy
    row["negative_control"] = meta["oracle_status"] == "infeasible"
    row["arm_cpu"] = round(time.process_time() - t0, 4)
    row["arm_wall"] = round(time.monotonic() - w0, 4)
    return row


def run_control(st: DagState, cut, seconds: float):
    """U4's original repair on the same cut, deadline = `seconds` (the arm's end-to-end CPU)."""
    t0 = time.process_time()
    w0 = time.monotonic()
    funnel = po.new_funnel()
    ev: list = []
    lim = Limits(deadline=time.monotonic() + seconds)
    try:
        prog = po.try_cut(st, cut, lim, funnel, k2_seconds=seconds, events=ev)
    except po.BudgetExceeded:
        prog = None
    e = ev[-1] if ev else {}
    return {"status": e.get("status"), "fail": e.get("fail"),
            "length": len(prog) if prog is not None else None,
            "verified_shorter": prog is not None, "budget": round(seconds, 4),
            "cpu": round(time.process_time() - t0, 4), "wall": round(time.monotonic() - w0, 4)}
