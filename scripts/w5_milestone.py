"""G1 milestone: student -> decision -> successor -> expert correction -> rewind, on a practice parent.

Rolls the student from the root with fresh generator menus at every actual state. Takes the FIRST ordinary
student decision that is nonbaseline (never forced), then runs w5_loop.correct there:
  - the teacher labels the pre-decision menu and a fresh menu at the actual successor;
  - rewind to the pre-decision state (the parent object), execute the teacher's choice;
  - both branches are completed with the same continuation chooser, finished with the common allocator and
    replayed with check_program.
Saves both trajectories, all decision records (state/plan hashes and full menus), labels with proof status,
program records and the programs themselves to docs/plans/w5_milestone/<parent>/ with SHA256SUMS.

usage: python scripts/w5_milestone.py PARENT --student MOD:FACTORY[:ARG] --teacher MOD:CLASS [--rollout]
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa import w5_contract as W  # noqa: E402
from santa import w5_loop as LP  # noqa: E402
from santa.io import load_puzzles  # noqa: E402


def load_obj(spec, **kw):
    mod, name = spec.split(":")
    obj = getattr(importlib.import_module(mod), name)
    return obj(**kw) if callable(obj) else obj


class MultiTeacher:
    """Proof teacher rows plus separate rollout rows; correct() picks the expert from the rows it is given."""

    def __init__(self, proof, rollout, expert_from: str):
        self.proof, self.rollout, self.expert_from = proof, rollout, expert_from
        self.name = f"{proof.name}+{rollout.name}"
        self.extra = []

    def label(self, state, plans, caps):
        pr = self.proof.label(state, plans, caps)
        rr = self.rollout.label(state, plans, caps) if self.rollout else []
        self.extra += rr
        return pr if self.expert_from == "proof" else rr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("parent")
    ap.add_argument("--generator", default="santa.w5_generate:GroupGenerator")
    ap.add_argument("--student", required=True)
    ap.add_argument("--student-seed", type=int, default=None)
    ap.add_argument("--teacher", required=True, help="MOD:CLASS taking (puzzle) or ()")
    ap.add_argument("--rollout", action="store_true", help="also emit rollout rows (NOT_A_PROOF)")
    ap.add_argument("--expert-from", default="proof", choices=["proof", "rollout"])
    ap.add_argument("--continuation", default="student", choices=["student", "baseline"])
    ap.add_argument("--out", default=str(ROOT / "docs/plans/w5_milestone"))
    a = ap.parse_args()
    t0 = time.process_time()
    pz = {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}[a.parent]
    man = json.load(open(ROOT / "docs/plans/w5_manifest.json"))
    if a.parent not in man["parents"]["dev_split"]["fit"]:
        raise SystemExit("milestone parents must be fit parents")
    base_len = man["parents"]["incumbent"]["per_parent"][a.parent]["len"]
    gen = load_obj(a.generator)
    student = load_obj(a.student, **({} if a.student_seed is None else {"seed": a.student_seed}))
    mod, cls = a.teacher.split(":")
    T = getattr(importlib.import_module(mod), cls)
    try:
        proof = T(pz)
    except TypeError:
        proof = T()
    from santa.w5_stubs import RolloutTeacher
    rollout = RolloutTeacher(pz) if (a.rollout or a.expert_from == "rollout") else None
    teacher = MultiTeacher(proof, rollout, a.expert_from)
    caps = {"menu_max": man["menu"]["menu_max"], "query_cpu_s": man["teacher"]["per_query_cpu_cap_s"]}

    states, recs = LP.run_episode(gen, student, W.root_state(pz), caps, episode="g1", trajectory="student_full")
    _, full_rec = LP.program_record(pz, states[-1], "student_full", base_len)
    pick = None
    for k, r in enumerate(recs):
        base_id = next(m["plan_id"] for m in r["menu"] if m["kind"] == "baseline")
        if r["chooser"] == "student" and r["chosen"] != base_id:
            pick = k
            break
    out_dir = Path(a.out) / a.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    summary = {"parent": a.parent, "generator": gen.name, "student": getattr(student, "name", a.student),
               "teacher": teacher.name, "student_seed": a.student_seed, "expert_from": a.expert_from, "continuation": a.continuation,
               "baseline_len": base_len, "student_full": {k: full_rec[k] for k in ("committed_writes", "replayed_len",
                                                                                  "program_sha")},
               "student_steps": len(recs),
               "nonbaseline_student_decisions": sum(
                   1 for r in recs if r["chosen"] != next(m["plan_id"] for m in r["menu"] if m["kind"] == "baseline"))}
    files = {"student_trajectory.jsonl": [W.dumps(r) for r in recs]}
    if pick is None:
        summary["blocker"] = "student made no nonbaseline decision on this parent"
    else:
        pre = states[pick]
        chosen_rec = next(m for m in recs[pick]["menu"] if m["plan_id"] == recs[pick]["chosen"])
        chosen = W.make_plan([tuple(w) for w in chosen_rec["writes"]], chosen_rec["kind"], chosen_rec["source"],
                             chosen_rec["covers"], chosen_rec["meta"])
        assert chosen.plan_id == recs[pick]["chosen"] and W.apply(pre, chosen).state_key == states[pick + 1].state_key
        res = LP.correct(pz, gen, student, teacher, pre, chosen, caps, episode="g1c", continuation=a.continuation,
                         baseline_len=base_len)
        summary.update(decision_step=pick, pre_state=pre.state_key, student_plan=chosen.plan_id,
                       student_plan_kind=chosen.kind, successor=states[pick + 1].state_key,
                       expert_plan=res["expert"], rewound_to=res["rewound_to"],
                       programs={r["trajectory"]: {k: r[k] for k in ("committed_writes", "replayed_len",
                                                                     "program_sha")} for r in res["programs"]},
                       labels_pre=[{k: l.get(k) for k in ("plan_id", "k", "scope", "proof_status", "regret_lo",
                                                          "regret_hi")} for l in res["labels_pre"]],
                       labels_succ_status=[l["proof_status"] for l in res["labels_succ"]])
        files["labels_pre.jsonl"] = [W.dumps(r) for r in res["labels_pre"]]
        files["labels_succ.jsonl"] = [W.dumps(r) for r in res["labels_succ"]]
        files["rollout_labels.jsonl"] = [W.dumps(r) for r in teacher.extra]
        files["branch_decisions.jsonl"] = [W.dumps(r) for r in res["decisions"]]
        files["programs.jsonl"] = [W.dumps(r) for r in res["programs"]]
        files["programs_replayable.json"] = [json.dumps(res["program_lists"])]
        files["menus.json"] = [json.dumps({"pre_menu": res["menu_pre"], "succ_menu": res.get("menu_succ")})]
        files["states.json"] = [json.dumps({"pre": pre.record(), "successor": states[pick + 1].record()})]
    summary["cpu_s"] = round(time.process_time() - t0, 2)
    files["summary.json"] = [json.dumps(summary, indent=1)]
    sums = []
    for name, lines in files.items():
        data = ("\n".join(lines) + "\n").encode()
        (out_dir / name).write_bytes(data)
        sums.append(f"{hashlib.sha256(data).hexdigest()}  {name}")
    (out_dir / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
