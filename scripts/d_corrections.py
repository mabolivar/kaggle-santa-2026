"""Lane D correction analysis from existing traces (owner 7841858276). No queries, no replays.

For every executed error (natural first mistakes and forced probes), at the first state after the error s':
 (a) known certified correction available in the learner's unassisted menu? (value match counts: with an
     empty register the canonical empty write is the overwrite-equivalent of a recorded overwrite)
 (b) its rank under the policy that acted, and the learner's choice
 (c) learner's choice vs correction: provably worse / tied / unknown (from logged labels only)
 (d) s' in the demonstrations, newly labelled on rollout, or neither
 (e) natural revisits of the same state across rounds: unassisted proposals by round (training diagnostic)
Evidence sources: decisions.jsonl (natural successors are the next logged decision), first_correction.json,
labels.jsonl, D_weights_*.json (deterministic re-scoring of the logged menu; flagged "recomputed").
Missing evidence -> "unknown".
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from santa import frontier_d as F  # noqa: E402

FR = Path(os.environ.get("D_OUT", ROOT / "docs/plans/frontier"))
RUN = FR / "D_run"

spec = importlib.util.spec_from_file_location("fd", ROOT / "scripts/frontier_d.py")
fd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fd)
spec2 = importlib.util.spec_from_file_location("dr", ROOT / "scripts/d_report.py")
dr = importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(dr)


def key_of(s):
    return (tuple(s.regs), tuple(sorted(s.rem)))


def weights_for_round(rnd):
    name = "D_weights_initial.json" if rnd == 1 else f"D_weights_round{rnd - 1}.json"
    try:
        return F.MLP.from_json(json.loads(open(FR / name).read().strip().splitlines()[-1])), name
    except Exception:  # noqa: BLE001
        return None, name


def main():
    split = json.load(open(dr.EFR / "E_split.json"))
    dec = dr.jl(RUN / "decisions.jsonl")
    eps = dr.jl(RUN / "episodes.jsonl")
    labels = dr.jl(RUN / "labels.jsonl")
    first = dr.jload(RUN / "first_correction.json", {}) or {}
    P = fd.load_ids(sorted(set(split["train"])))
    org = dr.origins(split, P)
    lab = {(tuple(x["state"]["regs"]), tuple(sorted(x["state"]["rem"]))): x for x in labels}
    by_step = {(d["round"], d["ep"], d["step"]): d for d in dec}
    rows = []
    for e in eps:
        items = [("natural", mk) for mk in e.get("mistakes", [])[:1]]
        if "forced" in e:
            items.append(("forced", e["forced"]))
        for kind, mk in items:
            p = P[e["parent"]]
            s1 = fd.state_from_prefix(p, mk["prefix"])
            k1 = key_of(s1)
            row = dict(parent=e["parent"], round=e["round"], ep=e["ep"], kind=kind, step=mk["step"],
                       successor_r=mk.get("r_succ"), succ_L=mk.get("succ_L"), succ_U=mk.get("succ_U"),
                       learner_continuation=mk.get("cont"),
                       continuation="censored (no completion within cap)" if mk.get("cont") is None else "completed",
                       recovered=bool(mk.get("recovered")))
            # known correction + learner choice at s'
            corr, choice, status, src = None, None, "unknown", "unknown"
            nxt = by_step.get((e["round"], e["ep"], mk["step"] + 1)) if kind == "natural" else None
            if nxt is not None and tuple(map(tuple, [nxt["state"]["regs"]]))[0] == tuple(s1.regs):
                src = "logged next decision"
                if nxt.get("expert"):
                    corr = tuple(nxt["expert"])
                choice = tuple(nxt["proposal"])
                status = {"agree": "chose the correction", "tie": "tied (certified)", "mistake": "provably worse",
                          "unknown": "unknown", "abstain": "unknown"}.get(nxt.get("status"), "unknown")
            elif kind == "forced" and first and first.get("parent") == e["parent"] and first.get("round") == e["round"] \
                    and first.get("kind") == "forced" and list(first["learner_action"]) == list(mk["prefix"][-1]):
                cc = (first.get("successor_after_learner") or {}).get("certified_correction")
                if cc:
                    corr = tuple(cc[0])
                    src = "first_correction.json"
            net, wname = weights_for_round(e["round"])
            rank = None
            if net is not None and not s1.done:
                cands, X, n0 = F.candidates(s1)
                sc = net.forward(X)
                order = sorted(range(len(cands)), key=lambda i: (-round(float(sc[i]), 9), i))
                pos = {i: r for r, i in enumerate(order)}
                if choice is None:
                    i0 = order[0]
                    choice = F.make_ins(s1, cands[i0][1], cands[i0][2])
                    src = src + " + learner choice recomputed from " + wname
                if corr is not None:
                    v_c, rec_c, dc_c = F.classify_ins(s1, corr)
                    exact_i = [i for i, c in enumerate(cands) if (c[0], c[2]) == (v_c, dc_c)]
                    val_i = [i for i, c in enumerate(cands) if c[0] == v_c]
                    row["correction_in_menu"] = ("exact write" if exact_i else
                                                 ("value present (overwrite-equivalent destination)" if val_i
                                                  else "absent"))
                    if exact_i or val_i:
                        rank = min(pos[i] for i in (exact_i or val_i)) + 1
                    row["menu_size"] = len(cands)
                    v_l = F.classify_ins(s1, tuple(choice))[0]
                    if status == "unknown" and v_l == v_c:
                        status = "chose the correction value"
                    if status == "unknown":
                        e_l = lab.get(k1)
                        if e_l is not None:
                            dl = F.classify_ins(s1, tuple(choice))[2]
                            if [v_l, list(dl)] in e_l["neg"]:
                                status = "provably worse (labelled)"
                            elif [v_l, list(dl)] in e_l["pos"]:
                                status = "tied (labelled)"
            row.update(correction=list(corr) if corr else "unknown",
                       correction_in_menu=row.get("correction_in_menu", "unknown"),
                       correction_rank=rank if rank is not None else "unknown",
                       learner_choice=list(choice) if choice else "unknown", choice_vs_correction=status,
                       evidence=src,
                       successor_origin=("demonstration (" + org[k1] + ")" if k1 in org else
                                         ("newly labelled on rollout" if k1 in lab else "not labelled")))
            rows.append(row)
    # (e) natural revisits across rounds
    seen = {}
    for d in dec:
        k = (tuple(d["state"]["regs"]), tuple(d["state"]["rem"]))
        seen.setdefault(k, {}).setdefault(d["round"], []).append(dict(proposal=d["proposal"], status=d.get("status"),
                                                                     executed=d.get("executed")))
    revisits = [dict(rounds={r: v for r, v in sorted(rr.items())}) for k, rr in seen.items() if len(rr) > 1]
    changed = sum(1 for x in revisits if len({json.dumps(v[0]["proposal"]) for v in x["rounds"].values()}) > 1)
    nat = [r for r in rows if r["kind"] == "natural"]
    out = dict(rows=rows, n_natural=len(nat), n_forced=len(rows) - len(nat),
               natural_recoveries=sum(r["recovered"] for r in nat),
               revisited_states=len(revisits), revisited_states_with_changed_choice=changed,
               revisit_examples=revisits[:5],
               conclusion=("teacher works on those probes; natural recovery remains unestablished"
                           if not nat or not any(r["recovered"] for r in nat) else
                           "natural recoveries observed: see gates in D_report.json"))
    json.dump(out, open(FR / "D_corrections.json", "w"), indent=1, default=str)
    print(json.dumps({k: v for k, v in out.items() if k not in ("rows", "revisit_examples")}))
    from collections import Counter
    print(Counter((r["kind"], r["correction_in_menu"], r["choice_vs_correction"], r["successor_origin"]) for r in rows))


if __name__ == "__main__":
    main()
