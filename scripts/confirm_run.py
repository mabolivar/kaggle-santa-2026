"""modA confirmation batches (owner comments 7859605948 and 7867218069 on PR #1).

Eligible IDs, frozen before outcomes: practice `train_pool` (docs/plans/rank_manifest.json) minus
sealed sources (`fwd_pulse_gate.sealed_ids`), minus the 12-parent panel, minus family "tiny", in ID
order, first 120. Batches of 12. Per parent: A (matched beam, `recipes_b.run_arm3`) once for
30 CPU-s, then ctrl (A + value_lns) and modA (A + value_lns_sq), 270 CPU-s each, seed 1, the same
A program as input (hash-checked). Each worker's whole rusage CPU must be <= its cap (no
tolerance). Before each batch the expected wall time plus a reporting reserve must fit before
--stop-at. Stop after 24 pairs if cumulative net savings (ctrl - modA) are nonpositive, and on
any budget, replay, input or seed failure. Practice data only; nothing here reads scored files.

  python3 scripts/confirm_run.py --out <dir> --stop-at 2026-12-19T14:52:00Z [--workers 4]
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import fwd_pulse_gate as gate  # noqa: E402
import lns_screen  # noqa: E402
import three_arm_run  # noqa: E402

A_CAP = 30.0
LNS_CAP = 270.0
BATCH = 12
MAX_IDS = 120
REPORT_RESERVE_S = 900.0
BATCH_WALL_S = 12 * A_CAP / 4 + 24 * LNS_CAP / 4 + 120     # ideal + scheduling slack


def eligible():
    rk = json.load(open(ROOT / "docs/plans/rank_manifest.json"))["splits"]
    pr = {r["id"]: r for r in csv.DictReader(open(ROOT / "data/practice_puzzles.csv"))}
    panel = set(json.load(open(ROOT / "docs/plans/fwd_pulse/three_arm/run/config.json"))["ids"])
    sealed = gate.sealed_ids()
    el = sorted(i for i in rk["train_pool"] if i in pr and i not in sealed and i not in panel
                and pr[i]["family"] != "tiny")
    return el[:MAX_IDS], dict(n_pool=len(el), panel=sorted(panel))


def dispatch(j):
    if j[0] == "A":
        return three_arm_run.job(*j[1:])
    return lns_screen.job(*j[1:])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--stop-at", required=True)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    stop_at = dt.datetime.fromisoformat(a.stop_at.replace("Z", "+00:00")).timestamp()
    ids, info = eligible()
    for i in ids:
        if i in gate.sealed_ids() or i.startswith("scored_"):
            raise SystemExit(f"refused {i}")
    P = gate.load_practice(ids)                       # sha-checked practice CSV only
    a.out.mkdir(parents=True, exist_ok=True)
    cfg_path = a.out / "config.json"
    if not cfg_path.exists():
        cfg_path.write_text(json.dumps(dict(ids=ids, **info, batch=BATCH, a_cap_s=A_CAP,
                                            lns_cap_s=LNS_CAP, seed=lns_screen.SEED,
                                            arms=["ctrl=A+value_lns", "modA=A+value_lns_sq"],
                                            stop_after_24_if_nonpositive=True,
                                            stop_at=a.stop_at), indent=1) + "\n")
    frozen = json.loads(cfg_path.read_text())["ids"]
    if frozen != ids:
        raise SystemExit("eligible list differs from the frozen config")
    ledger = a.out / "results.jsonl"
    done = {}
    if ledger.exists():
        for line in open(ledger):
            r = json.loads(line)
            done[(r["id"], r["arm"])] = r
    from santa import value_lns, value_lns_sq
    warm = None
    gate._dispatch = dispatch
    mem = gate.default_mem_bytes(a.workers)
    status = dict(stopped=None)

    def pairs():
        return [(i, done[(i, "ctrl")]["after"] - done[(i, "modA")]["after"]) for i in ids
                if (i, "ctrl") in done and (i, "modA") in done]

    with open(ledger, "a") as fl:
        def record(rec):
            fl.write(json.dumps(rec) + "\n")
            fl.flush()
            done[(rec["id"], rec["arm"])] = rec

        for b in range(0, len(ids), BATCH):
            batch = ids[b:b + BATCH]
            if all((i, "ctrl") in done and (i, "modA") in done for i in batch):
                continue
            pr = pairs()
            if len(pr) >= 24 and sum(d for _, d in pr) <= 0:
                status["stopped"] = f"cumulative net savings {sum(d for _, d in pr)} <= 0 after {len(pr)} pairs"
                break
            if time.time() + BATCH_WALL_S + REPORT_RESERVE_S > stop_at:
                status["stopped"] = f"batch {b // BATCH + 1} does not fit before {a.stop_at}"
                break
            jobs = [("A", i, "A", A_CAP, P[i]) for i in batch if (i, "A") not in done]
            for rec in gate.run_jobs(jobs, a.workers, mem):
                if rec.get("incomplete") or rec["budget_breach"] or not rec["replay_ok"]:
                    record(dict(rec, arm=rec.get("arm", "A")))
                    status["stopped"] = f"A failure on {rec.get('id')}"
                    break
                record(rec)
            if status["stopped"]:
                break
            if warm is None:
                for m in (value_lns, value_lns_sq):
                    m.warmup(P[batch[0]], [tuple(x) for x in done[(batch[0], "A")]["program"]])
                warm = True
            jobs = []
            for k, i in enumerate(batch):
                order = ["ctrl", "modA"] if k % 2 == 0 else ["modA", "ctrl"]
                jobs += [("LNS", i, arm, LNS_CAP, P[i], done[(i, "A")]["program"])
                         for arm in order if (i, arm) not in done]
            want = {i: lns_screen._sha([tuple(x) for x in done[(i, "A")]["program"]]) for i in batch}
            for rec in gate.run_jobs(jobs, a.workers, mem):
                bad = (rec.get("incomplete") or rec["budget_breach"] or rec["input_sha"] != want[rec["id"]]
                       or rec["after"] > rec["before"] or rec["seed"] != lns_screen.SEED)
                record(rec)
                if bad:
                    status["stopped"] = f"LNS failure on {rec.get('id')} {rec.get('arm')}"
                    break
            if status["stopped"]:
                break
            (a.out / "progress.json").write_text(json.dumps(dict(batches_done=b // BATCH + 1,
                                                                 pairs=len(pairs()),
                                                                 net=sum(d for _, d in pairs()))) + "\n")
    pr = pairs()
    status.update(pairs=len(pr), net_saving=sum(d for _, d in pr), at=time.time())
    (a.out / "summary.json").write_text(json.dumps(status, indent=1) + "\n")
    print(json.dumps(status))
    return 0


if __name__ == "__main__":
    sys.exit(main())
