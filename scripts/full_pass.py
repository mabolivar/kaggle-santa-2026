"""One frozen production pass over the 1,000 supplied scored instances (owner comment 7859624954
on PR #1). Submission preparation only: the Kaggle upload is held for explicit release.

  python3 scripts/full_pass.py validate --data <dir> --baseline <v19b.csv.xz> --out <dir>
  python3 scripts/full_pass.py run      --data <dir> --baseline <v19b.csv.xz> --out <dir>
                                        --config <frozen.json> --dispatch-until <ISO UTC>
  python3 scripts/full_pass.py assemble --data <dir> --baseline <v19b.csv.xz> --out <dir>

Per ID (forked worker, one thread): the frozen initializer builds a program for `construct_s` CPU-s
(`recipes_b.run_arm3`), then the frozen LNS runs from the pool {constructed program, validated
incumbent} with two lineages (half the time on the shorter one) up to the per-ID CPU cap,
including setup and verification. A program is kept only if it replays physically and is strictly
shorter than the incumbent. Limits: process CPU (internal stop + ITIMER_PROF hard stop) and wall
(ITIMER_REAL). The ledger (`ledger.jsonl`) is appended and fsynced per ID; `run` skips IDs already
in it, so a restart never duplicates work. No job starts after --dispatch-until.

Statuses: improved, unchanged, timed_out (CPU or wall stop; incumbent kept), error (incumbent
kept), unattempted (no ledger row; incumbent kept). Fallback rows are never counted as searched.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import resource
import signal
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

V19B_TOTAL = 151941
TARGET = 136746


class _Stop(BaseException):   # not swallowed by improve()'s `except Exception`
    pass


def _cpu():
    ru = resource.getrusage(resource.RUSAGE_SELF)
    return ru.ru_utime + ru.ru_stime


def _sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load_all(a):
    from santa.io import load_puzzles
    from santa.verify import check_program
    from santa.w4_contract import read_v19b_rows
    puzzles = load_puzzles(Path(a.data) / "puzzles.csv")
    tmpl = [r["id"] for r in csv.DictReader(open(Path(a.data) / "sample_submission.csv"))]
    ids = [p.id for p in puzzles]
    if len(ids) != 1000 or len(set(ids)) != 1000 or set(ids) != set(tmpl) or len(tmpl) != 1000:
        raise SystemExit("ID manifest mismatch between puzzles.csv and sample_submission.csv")
    base = read_v19b_rows(a.baseline, ids)            # sha-checked before parsing
    lens = {p.id: check_program(p, base[p.id]) for p in puzzles}
    total = sum(lens.values())
    if total != V19B_TOTAL:
        raise SystemExit(f"baseline total {total} != {V19B_TOTAL}")
    return puzzles, tmpl, base, lens


def cmd_validate(a):
    puzzles, tmpl, base, lens = load_all(a)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    info = dict(n=len(puzzles), baseline_total=sum(lens.values()),
                puzzles_sha256=_sha_file(Path(a.data) / "puzzles.csv"),
                template_sha256=_sha_file(Path(a.data) / "sample_submission.csv"),
                baseline_sha256=_sha_file(a.baseline), template_order_sorted=tmpl == sorted(tmpl))
    (out / "validate.json").write_text(json.dumps(info, indent=1) + "\n")
    print(json.dumps(info))


def job(pid, puzzle, incumbent, cfg):
    """Runs in the forked worker."""
    import importlib
    from santa.recipes_b import run_arm3
    from santa.verify import check_program
    cap = cfg["cpu_cap_s"]
    head = cfg["headroom_s"]

    def stop(*_):
        raise _Stop

    signal.signal(signal.SIGPROF, stop)
    signal.signal(signal.SIGALRM, stop)
    signal.setitimer(signal.ITIMER_PROF, cap - 1.0)       # hard CPU stop before the cap
    signal.setitimer(signal.ITIMER_REAL, cfg["wall_cap_s"])
    c0 = _cpu()
    w0 = time.time()
    inc = [tuple(i) for i in incumbent]
    inc_len = len(inc)
    rec = dict(id=pid, incumbent=inc_len)
    try:
        prog, r = run_arm3(puzzle, cfg["initializer"], cfg["construct_s"])
        rec["constructed"] = r["U"]
        mod = importlib.import_module("santa." + cfg["lns"])
        left = cap - head - (_cpu() - c0)
        wleft = cfg["wall_cap_s"] - head - (time.time() - w0)
        pool = [inc] + ([[tuple(i) for i in prog]] if prog else [])
        st = {}
        out = mod.improve(puzzle, pool, time_limit=max(0.0, min(left, wleft)), seed=cfg["seed"],
                          lineages=2, lineage_gap=10.0, stats=st)
        signal.setitimer(signal.ITIMER_PROF, 0)
        signal.setitimer(signal.ITIMER_REAL, 0)
        n = check_program(puzzle, out)
        rec["candidate"] = n
        if n < inc_len:
            rec.update(status="improved", program=[list(i) for i in out])
        else:
            rec["status"] = "unchanged"
    except _Stop:
        rec["status"] = "timed_out"
    except Exception as e:  # noqa: BLE001
        rec.update(status="error", error=repr(e)[:300])
    finally:
        signal.setitimer(signal.ITIMER_PROF, 0)
        signal.setitimer(signal.ITIMER_REAL, 0)
    rec["cpu_s"] = round(_cpu(), 3)
    rec["wall_s"] = round(time.time() - w0, 3)
    rec["budget_breach"] = rec["cpu_s"] > cap
    return rec


def _dispatch(j):
    _, pid, _arm, _cap, puzzle, incumbent, cfg, until = j
    if time.time() > until:
        return dict(id=pid, status="skipped_deadline")
    return job(pid, puzzle, incumbent, cfg)


def cmd_run(a):
    import fwd_pulse_gate as gate
    puzzles, tmpl, base, lens = load_all(a)
    cfg = json.loads(Path(a.config).read_text())
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    ledger = out / "ledger.jsonl"
    done = set()
    if ledger.exists():
        for line in open(ledger):
            r = json.loads(line)
            if r.get("status") in ("improved", "unchanged", "timed_out", "error"):
                done.add(r["id"])
    until = dt.datetime.fromisoformat(a.dispatch_until.replace("Z", "+00:00")).timestamp()
    from santa import value_lns, value_lns_sq
    p0 = puzzles[0]
    for m in (value_lns, value_lns_sq):
        m.warmup(p0, base[p0.id])
    jobs = [("FULL", p.id, "full", cfg["cpu_cap_s"], p, base[p.id], cfg, until)
            for p in puzzles if p.id not in done]
    (out / f"launch_{int(time.time())}.json").write_text(json.dumps(dict(
        cfg=cfg, already_done=len(done), queued=len(jobs), dispatch_until=a.dispatch_until,
        workers=a.workers), indent=1) + "\n")
    gate._dispatch = _dispatch
    bad = None
    with open(ledger, "a") as fl:
        for rec in gate.run_jobs(jobs, a.workers, gate.default_mem_bytes(a.workers)):
            if rec.get("incomplete"):
                rec = dict(id=rec["id"], status="error", error="worker: " + str(rec["incomplete"]),
                           cpu_s=rec.get("cpu_s"))
            fl.write(json.dumps(rec) + "\n")
            fl.flush()
            os.fsync(fl.fileno())
            if rec.get("budget_breach"):
                bad = f"budget breach on {rec['id']}: {rec['cpu_s']}"
                break
            if rec["status"] == "improved":
                from santa.verify import check_program
                p = next(x for x in puzzles if x.id == rec["id"])
                n = check_program(p, [tuple(i) for i in rec["program"]])
                if n != rec["candidate"] or n >= lens[rec["id"]]:
                    bad = f"integrity failure on {rec['id']}"
                    break
    print(json.dumps(dict(stopped=bad)))
    (out / "run_end.json").write_text(json.dumps(dict(stopped=bad, at=time.time())) + "\n")
    return 0 if bad is None else 1


def cmd_assemble(a):
    from santa.io import load_submission, write_submission
    from santa.verify import check_program, score_submission
    puzzles, tmpl, base, lens = load_all(a)
    out = Path(a.out)
    rows = {}
    for line in open(out / "ledger.jsonl"):
        r = json.loads(line)
        rows[r["id"]] = r                               # last row per ID wins
    by = {p.id: p for p in puzzles}
    progs = {}
    status = {}
    for pid in tmpl:
        r = rows.get(pid)
        st = r["status"] if r else "unattempted"
        if st == "skipped_deadline":
            st = "unattempted"
        prog = base[pid]
        if st == "improved":
            cand = [tuple(i) for i in r["program"]]
            if check_program(by[pid], cand) < lens[pid]:
                prog = cand
            else:
                st = "rejected"
        progs[pid] = prog
        status[pid] = st
    sub = out / "submission.csv"
    write_submission(sub, progs)
    rd = [r["id"] for r in csv.DictReader(open(sub))]
    if rd != tmpl:
        raise SystemExit("submission order differs from the template")
    total = score_submission(puzzles, load_submission(sub))   # independent replay of the file
    counts = {}
    for s in status.values():
        counts[s] = counts.get(s, 0) + 1
    imp = {pid: (lens[pid], len(progs[pid])) for pid in tmpl if status[pid] == "improved"}
    rep = dict(path=str(sub), sha256=_sha_file(sub), verified_total=total, baseline=V19B_TOTAL,
               saved=V19B_TOTAL - total, gap_to_target=total - TARGET, statuses=counts,
               improved=imp, header_ok=open(sub).readline().strip() == "id,program")
    (out / "assemble.json").write_text(json.dumps(rep, indent=1) + "\n")
    print(json.dumps({k: v for k, v in rep.items() if k != "improved"}))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["validate", "run", "assemble"])
    ap.add_argument("--data", required=True)
    ap.add_argument("--baseline", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--config")
    ap.add_argument("--dispatch-until")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    return {"validate": cmd_validate, "run": cmd_run, "assemble": cmd_assemble}[a.cmd](a) or 0


if __name__ == "__main__":
    sys.exit(main())
