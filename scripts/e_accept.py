"""Lane E acceptance check (owner 7839104377): a fresh reader with no solver imports.

Reloads every docs/plans/frontier/E_paths/*.json, re-reads the original puzzle from data/practice_puzzles.csv
(checksum pinned in the record), replays from the original start with an independent calculator, reconstructs
every pre-write state (ordered registers with empties, targets ever achieved, outstanding targets, cost, limits),
checks the residual boundary, legal writes, final goals, length and L == U for the certified segment, and exports
one state/action row per certified write to E_transitions.jsonl (unproved prefix excluded; overlapping suffixes
deduplicated; parent split kept). Failures go to E_transitions_quarantine.jsonl. Idempotent: rewrites both files.
"""
import csv
import resource
import glob
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FR = ROOT / "docs/plans/frontier"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def replay(start, targets, limit, nreg, prog):
    """Yields (k, regs_before, achieved_before, outstanding_before, instr, value); raises ValueError if illegal."""
    regs = [None] * nreg
    for k, v in enumerate(start):
        regs[k] = v
    T = set(targets)
    achieved = T & set(start)
    states = []
    for k, ins in enumerate(prog):
        if len(ins) != 4:
            raise ValueError(f"write {k}: malformed")
        op, i, j, d = ins
        if op not in ("+", "-", "*", "/") or any(type(r) is not int or not 0 <= r < nreg for r in (i, j, d)):
            raise ValueError(f"write {k}: bad op/register {ins}")
        a, b = regs[i], regs[j]
        if a is None or b is None:
            raise ValueError(f"write {k}: undefined source")
        if op == "+":
            v = a + b
        elif op == "-":
            v = a - b
        elif op == "*":
            v = a * b
        else:
            if b == 0 or a % b:
                raise ValueError(f"write {k}: inexact division")
            v = a // b
        if not 0 < v <= limit:
            raise ValueError(f"write {k}: value {v} out of range")
        states.append((k, list(regs), set(achieved), T - achieved, list(ins), v))
        regs[d] = v
        if v in T:
            achieved.add(v)
    return states, regs, achieved


def main():
    csv_path = ROOT / "data/practice_puzzles.csv"
    csv_sha = sha(csv_path)
    rows = {r["id"]: r for r in csv.DictReader(open(csv_path))}
    trans, quarantine, seen = [], [], {}
    certified_ids = set()
    if (FR / "E_certified.jsonl").exists():
        certified_ids = {(json.loads(x)["id"], json.loads(x).get("attempt", 1))
                         for x in open(FR / "E_certified.jsonl")}
    path_ids = set()
    counts = {}

    def bump(scope, key):
        counts.setdefault(scope, dict(saved=0, replayed_ok=0, certified=0, transitions=0, dup_transitions=0,
                                      quarantined=0, feasible_improvements_ok=0))
        counts[scope][key] += 1

    for f in sorted(glob.glob(str(FR / "E_paths" / "*.json"))):
        rec = json.load(open(f))
        path_ids.add((rec["instance"], rec.get("attempt", 1)))
        scope = rec["proof_scope"] if rec["proved"] else ("whole_unproved" if rec["cohort"] == "W"
                                                           else "residual_unproved")
        bump(scope, "saved")
        try:
            pz = rec["puzzle"]
            if pz["csv_sha256"] != csv_sha:
                raise ValueError("puzzle file checksum mismatch")
            row = rows[pz["id"]]
            start = [int(x) for x in json.loads(row["starting_values"])]
            targets = [int(x) for x in json.loads(row["targets"])]
            limit, nreg = int(row["value_limit"]), int(row["registers"])
            if [str(x) for x in start] != pz["starting_values"] or [str(x) for x in targets] != pz["targets"] \
                    or str(limit) != pz["value_limit"] or nreg != pz["registers"]:
                raise ValueError("pinned puzzle differs from file")
            b = rec["boundary"]
            if len(rec["prefix"]) != b or (rec["cohort"] == "W" and b != 0):
                raise ValueError("boundary mismatch")
            suffix = rec["certified_suffix"] if rec["proved"] else rec["incumbent_suffix"]
            prog = rec["prefix"] + suffix
            states, regs, achieved = replay(start, targets, limit, nreg, prog)
            if achieved != set(targets):
                raise ValueError("final goals not all produced")
            pre_out = states[b][3] if b < len(states) else set()
            if b > 0 and not pre_out:
                raise ValueError("residual boundary is terminal")
            if len(suffix) != rec["U"]:
                raise ValueError(f"suffix length {len(suffix)} != U {rec['U']}")
            bump(scope, "replayed_ok")
            for w in rec.get("feasible_improvements") or []:
                if w.get("suffix_actual"):
                    _, _, ach = replay(start, targets, limit, nreg, rec["prefix"] + w["suffix_actual"])
                    if ach == set(targets) and len(w["suffix_actual"]) == w["len"]:
                        bump(scope, "feasible_improvements_ok")
            if rec["proved"] != ((rec["instance"], rec.get("attempt", 1)) in certified_ids):
                raise ValueError("proved flag does not match E_certified.jsonl stream")
            if not rec["proved"]:
                continue
            if not (rec["L"] == rec["U"] == len(suffix)):
                raise ValueError("certified bounds do not match")
            n_out = len(pre_out) if b < len(states) else 0
            if rec["L"] < n_out:
                raise ValueError("L below outstanding goal count")
            bump(scope, "certified")
            for k, regs_b, ach_b, out_b, ins, v in states[b:]:
                rem_opt = rec["U"] - (k - b)
                key = hashlib.sha256(json.dumps([pz["id"], [None if x is None else str(x) for x in regs_b],
                                                 sorted(str(x) for x in out_b), ins],
                                                separators=(",", ":")).encode()).hexdigest()
                if key in seen:
                    seen[key]["also_from"].append(rec["instance"])
                    bump(scope, "dup_transitions")
                    continue
                t = dict(schema="E_transitions-v1", key=key, parent=rec["parent"], split=rec["split"],
                         instance=rec["instance"], attempt=rec.get("attempt", 1), cohort=rec["cohort"], proof_scope=rec["proof_scope"],
                         puzzle_id=pz["id"], step=k, boundary=b,
                         registers=[None if x is None else str(x) for x in regs_b],
                         achieved=sorted((str(x) for x in ach_b), key=int),
                         outstanding=sorted((str(x) for x in out_b), key=int),
                         cost_so_far=k, value_limit=str(limit), n_registers=nreg,
                         action=ins, result=str(v), optimal_remaining=rem_opt,
                         label="certified_optimal_action (suffix of a proved shortest physical program from this "
                               "exact state)", also_from=[])
                seen[key] = t
                trans.append(t)
                bump(scope, "transitions")
        except Exception as e:  # noqa: BLE001
            quarantine.append(dict(file=os.path.basename(f), instance=rec.get("instance"), error=repr(e)[:300]))
            bump(scope, "quarantined")
    for name, data in (("E_transitions.jsonl", trans), ("E_transitions_quarantine.jsonl", quarantine)):
        tmp = FR / (name + ".tmp")
        with open(tmp, "w") as fh:
            for t in data:
                fh.write(json.dumps(t, separators=(",", ":")) + "\n")
        os.replace(tmp, FR / name)
    for iid in sorted(certified_ids - path_ids):
        quarantine.append(dict(file=None, instance=iid[0], attempt=iid[1], error="certified row without a persisted path record"))
    for name, data in (("E_transitions_quarantine.jsonl", quarantine),):
        tmp = FR / (name + ".tmp")
        with open(tmp, "w") as fh:
            for t in data:
                fh.write(json.dumps(t, separators=(",", ":")) + "\n")
        os.replace(tmp, FR / name)
    xt = {}
    for t in trans:
        k = f"{t['split']}|{t['proof_scope']}"
        xt.setdefault(k, dict(transitions=0, parents=set(), instances=set()))
        xt[k]["transitions"] += 1
        xt[k]["parents"].add(t["parent"])
        xt[k]["instances"].add(t["instance"])
    xt = {k: dict(transitions=v["transitions"], parents=len(v["parents"]), instances=len(v["instances"]))
          for k, v in sorted(xt.items())}
    summary = dict(split_by_scope=xt, certified_stream=len(certified_ids), files=len(glob.glob(str(FR / "E_paths" / "*.json"))), transitions=len(trans),
                   quarantined=len(quarantine), by_scope=counts,
                   transitions_by_split={s: sum(1 for t in trans if t["split"] == s) for s in ("train", "eval")})
    json.dump(summary, open(FR / "E_accept_summary.json", "w"), indent=1)
    print(json.dumps(summary))
    ru = resource.getrusage(resource.RUSAGE_SELF)
    with open(FR / "E_ledger.jsonl", "a") as fh:
        fh.write(json.dumps(dict(label="accept", cpu_s=round(ru.ru_utime + ru.ru_stime, 3), phase="accept"),
                            separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
