#!/usr/bin/env python
"""Dec18 lane S: select for response to LNS on a fixed common pool (practice development screen).

Directive: PR#1 owner comment 7829934764, section "S", background 7829880754. Frozen manifest:
docs/plans/dec18/S_manifest.json (written by --mode freeze before any of the nine parents runs).

Pool per parent: the distinct pre-LNS programs J saved (plain_R0, A = matched restart, B = two-stage),
read from docs/plans/night/J_eval/programs.jsonl, replayed with check_program, full sha256 recomputed
(W.program_sha) and matched to J's recorded sha (programs.jsonl and rows.jsonl); dedup by sha.

Per seed s in (2,3,4):
  (a) shortest pool program (tie: lexicographically smallest full sha256), value_lns.improve 30 s, seed s
  (b) J arm A's pre-LNS program, value_lns.improve 30 s, seed s
  (c) probe every pool program (order: ascending sha256) with value_lns.improve 3 s, seed s; select the best
      probe output by (replayed len, candidate sha); continue from the selected probe's OUTPUT program with
      value_lns.improve for (30 - measured probe CPU) s and a fresh deterministic seed
      int(sha256(f"S|{s}|{parent}|{candidate_sha}")[:8], 16) (improve() cannot resume engine state);
      final = shortest replayed program among all probe outputs and the continuation (tie: smaller sha).
  Singleton pool: no selection is possible, so (c) is defined as (a) (shared run, scored as a tie).
  Identical runs (same input program, same call) are run once and charged once.
"""
from __future__ import annotations

import argparse
import atexit
import datetime as dt
import hashlib
import json
import os
import signal
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from santa import value_lns  # noqa: E402
from santa import w5_contract as W  # noqa: E402
from santa.io import load_puzzles  # noqa: E402
from santa.verify import check_program  # noqa: E402

EVAL_PARENTS = ["practice_0075", "practice_0158", "practice_0111", "practice_0094", "practice_0046",
                "practice_0059", "practice_0007", "practice_0060", "practice_0012"]
DEBUG_PARENT = "practice_0038"
SEEDS = [2, 3, 4]
LNS_S = 30.0
PROBE_S = 3.0
POOL_ARMS = ["plain_R0", "A", "B"]
ADMIT_BY = dt.datetime(2026, 12, 18, 15, 40, tzinfo=dt.timezone.utc)
HARD_DEADLINE = dt.datetime(2026, 12, 18, 16, 0, tzinfo=dt.timezone.utc)
PARENT_PROJ_MIN_S = 360.0
MEM_MIN_KB = 4 * 1024 * 1024
DEC18 = ROOT / "docs/plans/dec18"
NIGHT = ROOT / "docs/plans/night"
J_PROGRAMS = NIGHT / "J_eval/programs.jsonl"
J_ROWS = NIGHT / "J_eval/rows.jsonl"
MANIFEST = DEC18 / "S_manifest.json"
LEDGER = DEC18 / "S_ledger.jsonl"
ROWS = DEC18 / "S_rows.jsonl"
PROGRAMS = DEC18 / "S_programs.jsonl"
EVENTS = DEC18 / "S_events.jsonl"
HASHED = ["scripts/dec18_s_select.py", "src/santa/value_lns.py", "src/santa/verify.py", "src/santa/w5_contract.py",
          "src/santa/io.py", "src/santa/__init__.py", "scripts/w5_g3_root.py", "src/santa/split_beam.py",
          "docs/plans/night/J_eval/programs.jsonl", "docs/plans/night/J_eval/rows.jsonl",
          "docs/plans/night/J_ledger.jsonl"]


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def mem_available_kb() -> int:
    for l in open("/proc/meminfo"):
        if l.startswith("MemAvailable:"):
            return int(l.split()[1])
    return 0


def append(path: Path, recs):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        for r in recs:
            f.write(json.dumps(r) + "\n")


class Ledger:
    """Each entry charges the process CPU since the previous entry (process CPU basis)."""

    def __init__(self, path: Path, tag: str):
        self.path, self.tag, self.mark = path, tag, 0.0
        if not path.exists():
            append(path, [{"label": "S ledger opened", "cpu_s": 0.0, "opened_utc": now_utc().isoformat(),
                           "basis": "process CPU", "cap": "none (expected ~2,430 CPU-s + overhead)",
                           "admit_by_utc": ADMIT_BY.isoformat(), "hard_deadline_utc": HARD_DEADLINE.isoformat()}])
        atexit.register(self.close)
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))

    def charge(self, label: str, **extra):
        now = time.process_time()
        rec = {"label": f"{self.tag}: {label}", "cpu_s": round(now - self.mark, 3), "utc": now_utc().isoformat(),
               **extra}
        self.mark = now
        append(self.path, [rec])
        return rec["cpu_s"]

    def close(self):
        if time.process_time() - self.mark > 0.0005:
            self.charge("process tail (residual CPU to exit)")
        self.mark = time.process_time()


def wait_mem(L):
    waited = 0
    while mem_available_kb() < MEM_MIN_KB:
        if now_utc() >= HARD_DEADLINE:
            raise SystemExit("memory pressure past hard deadline")
        time.sleep(10)
        waited += 10
    if waited:
        L.charge(f"paused {waited}s for MemAvailable >= 4 GiB")


def run_lns(p, prog, seed: int, lns_s: float, L, label: str):
    """J's call form: value_lns.improve(p, program, time_limit, seed, stats); process CPU measured per call."""
    wait_mem(L)
    st: dict = {}
    w0, c0 = time.time(), time.process_time()
    err = None
    try:
        out = value_lns.improve(p, [tuple(i) for i in prog], time_limit=lns_s, seed=seed, stats=st)
    except Exception as e:  # noqa: BLE001
        out, err = None, repr(e)[:300]
    cpu, wall = time.process_time() - c0, time.time() - w0
    flags = []
    if abs(cpu - lns_s) > 0.1 * lns_s:
        flags.append(f"cpu {cpu:.2f} vs limit {lns_s:.2f}")
    if wall > 0 and abs(cpu - wall) > 0.1 * wall:
        flags.append(f"cpu {cpu:.2f} vs wall {wall:.2f}")
    if st.get("errors"):
        err = f"engine errors={st['errors']} last={st.get('last_error')}"[:300]
    n = None
    if out is not None and err is None:
        try:
            n = check_program(p, out)
        except Exception as e:  # noqa: BLE001
            err = "replay: " + repr(e)[:280]
    L.charge(label, lns_cpu=round(cpu, 3), lns_wall=round(wall, 3))
    stats = {k: v for k, v in st.items() if isinstance(v, (int, float, str))}
    return {"ok": err is None, "err": err, "len": n, "program": [list(i) for i in out] if out is not None else None,
            "sha256": W.program_sha(out) if out is not None else None, "seed": seed, "time_limit": round(lns_s, 4),
            "cpu": round(cpu, 3), "wall": round(wall, 3), "flags": flags, "stats": stats}


def cont_seed(s: int, pid: str, cand_sha: str) -> int:
    return int(hashlib.sha256(f"S|{s}|{pid}|{cand_sha}".encode()).hexdigest()[:8], 16)


# ------------------------------------------------------------------------------------------------ pool
def load_pool(p, pid: str):
    """Distinct pre-LNS J programs for pid, replayed and sha-matched. Returns (cands, issues, provenance)."""
    rows = {json.loads(l)["parent"]: json.loads(l) for l in J_ROWS.read_text().splitlines() if l.strip()}
    jr = rows[pid]
    rec_sha = {"plain_R0": jr["plain_R0"]["sha256"], "A": jr["A"]["chosen_sha256"], "B": jr["B"]["chosen_sha256"]}
    entries = {}
    for l in J_PROGRAMS.read_text().splitlines():
        d = json.loads(l)
        if d["parent"] == pid and d["stage"] == "pre_lns" and d["arm"] in POOL_ARMS:
            entries[d["arm"]] = d
    cands, issues, prov = {}, [], {}
    for arm in POOL_ARMS:
        d = entries.get(arm)
        if d is None:
            issues.append(f"{arm}: missing in J programs.jsonl")
            prov[arm] = {"status": "missing"}
            continue
        try:
            n = check_program(p, d["program"])
        except Exception as e:  # noqa: BLE001
            issues.append(f"{arm}: replay failed {e!r}"[:200])
            prov[arm] = {"status": "invalid"}
            continue
        sha = W.program_sha(d["program"])
        ok = sha == d["sha256"] == rec_sha[arm] and n == d["len"]
        prov[arm] = {"status": "ok" if ok else "mismatch", "len": n, "sha256": sha, "j_sha256": d["sha256"],
                     "j_rows_sha256": rec_sha[arm], "j_len": d["len"]}
        if not ok:
            issues.append(f"{arm}: provenance mismatch")
            continue
        c = cands.setdefault(sha, {"sha256": sha, "len": n, "program": d["program"], "sources": []})
        c["sources"].append(arm)
    return cands, issues, prov


def pool_cost(pid: str):
    jr = next(json.loads(l) for l in J_ROWS.read_text().splitlines() if json.loads(l)["parent"] == pid)
    r0 = jr["plain_R0"]["cpu"]
    a = jr["A"]["construction_cpu"]
    b = jr["B"]["construction_cpu_actual"]
    return {"r0_cpu": r0, "A_construction_cpu_incl_r0": a, "B_construction_cpu_incl_r0": b,
            "union_cpu": round(a + b - r0, 3), "source": "J rows.jsonl (not recharged to S)"}


# ------------------------------------------------------------------------------------------------ one parent
def run_parent(p, pid, cands, a_sha, seeds, lns_s, probe_s, L, prog_f):
    order = sorted(cands)                                         # probe order: ascending sha256
    sel_a = min(cands.values(), key=lambda c: (c["len"], c["sha256"]))["sha256"]
    singleton = len(cands) == 1
    out_seeds = {}
    for s in seeds:
        runs = {}
        cache = {}

        def lns(sha, prog, seed, t, label):
            key = (sha, seed, round(t, 6))
            if key not in cache:
                cache[key] = run_lns(p, prog, seed, t, L, f"{pid} s{s}: {label}")
                cache[key]["shared_by"] = []
            cache[key]["shared_by"].append(label)
            return cache[key]

        ra = lns(sel_a, cands[sel_a]["program"], s, lns_s, "a 30s")
        rb = lns(a_sha, cands[a_sha]["program"], s, lns_s, "b 30s")
        rec_c = {"singleton_pool": singleton}
        if singleton:
            rc_final = lns(sel_a, cands[sel_a]["program"], s, lns_s, "c (singleton = a)")
            rec_c.update({"probes": [], "selected": sel_a, "continuation": None, "final_from": "a (shared)"})
        else:
            probes = []
            for sha in order:
                r = lns(sha, cands[sha]["program"], s, probe_s, f"c probe {sha[:12]}")
                probes.append((sha, r))
            ok_probes = [(sha, r) for sha, r in probes if r["ok"]]
            if len(ok_probes) < len(probes):
                rc_final = {"ok": False, "err": "probe failed (arm/seed failed, no continuation)", "len": None}
                rec_c.update({"probes": [summ(sha, r) for sha, r in probes], "selected": None, "continuation": None})
            else:
                sel_sha, sel_r = min(ok_probes, key=lambda x: (x[1]["len"], x[0]))
                rem = lns_s - sum(r["cpu"] for _, r in probes)
                cs = cont_seed(s, pid, sel_sha)
                rcont = None
                if rem > 0:
                    rcont = lns(sel_r["sha256"], sel_r["program"], cs, rem, f"c continuation {rem:.3f}s")
                seen = [(r["len"], r["sha256"], r, f"probe {sha[:12]}") for sha, r in ok_probes]
                if rcont is not None and rcont["ok"]:
                    seen.append((rcont["len"], rcont["sha256"], rcont, "continuation"))
                best = min(seen, key=lambda x: (x[0], x[1]))
                rc_final = dict(best[2])
                if rcont is not None and not rcont["ok"]:
                    rc_final = {"ok": False, "err": "continuation failed: " + str(rcont["err"]), "len": None}
                rec_c.update({"probes": [summ(sha, r) for sha, r in probes], "selected": sel_sha,
                              "selected_probe_len": sel_r["len"], "remainder_s": round(rem, 4),
                              "continuation_seed": cs, "continuation_mode": "fresh seed from probe output (no resume)",
                              "continuation": summ(sel_r["sha256"], rcont) if rcont else None,
                              "final_from": best[3]})
        out_seeds[s] = {
            "a": {"input_sha256": sel_a, **summ(sel_a, ra), "shared_with_b": sel_a == a_sha},
            "b": {"input_sha256": a_sha, **summ(a_sha, rb)},
            "c": {**rec_c, "len": rc_final.get("len"), "ok": rc_final.get("ok"), "err": rc_final.get("err"),
                  "sha256": rc_final.get("sha256")},
            "distinct_lns_calls": len(cache),
            "lns_cpu_charged": round(sum(r["cpu"] for r in cache.values()), 3),
            "c_cpu": round(sum(r["cpu"] for k, r in cache.items()
                                if any(x.startswith("c") for x in r["shared_by"])), 3),
        }
        for k, r in cache.items():
            if r.get("program") is not None:
                append(prog_f, [{"parent": pid, "seed": s, "role": r["shared_by"], "input_sha256": k[0],
                                 "lns_seed": k[1], "time_limit": k[2], "len": r["len"], "sha256": r["sha256"],
                                 "valid": r["ok"], "program": r["program"]}])
    return out_seeds, sel_a, order


def summ(in_sha, r):
    if r is None:
        return None
    return {k: r.get(k) for k in ("ok", "err", "len", "sha256", "seed", "time_limit", "cpu", "wall", "flags",
                                  "stats", "shared_by")} | {"from_sha256": in_sha}


# ------------------------------------------------------------------------------------------------ freeze
def freeze():
    if MANIFEST.exists():
        raise SystemExit("manifest exists; never overwritten")
    P = {x.id: x for x in load_puzzles(ROOT / "data/practice_puzzles.csv") if x.id in set(EVAL_PARENTS)}
    pools = {}
    for pid in EVAL_PARENTS:
        cands, issues, prov = load_pool(P[pid], pid)
        pools[pid] = {"candidates": [{"sha256": c["sha256"], "len": c["len"], "sources": c["sources"]}
                                     for c in sorted(cands.values(), key=lambda c: c["sha256"])],
                      "provenance": prov, "issues": issues, "construction_cost_cpu_s": pool_cost(pid)}
    man = {
        "lane": "S", "lock": "santa-pr1-dec18-am-v1/S", "directive": ["PR#1 comment 7829934764 (S)",
                                                                       "background 7829880754"],
        "base_commit": "945acc7 (J final head)", "branch": "dec18/select-lns",
        "frozen_utc": now_utc().isoformat(),
        "frozen_note": "written before any of the nine parents ran under S; only debug practice_0038 smoke-tested",
        "parents": {"order": EVAL_PARENTS, "debug_parent_tests_only": DEBUG_PARENT,
                    "source": "data/practice_puzzles.csv filtered to these IDs"},
        "seeds": SEEDS,
        "pool": {"definition": "distinct pre-LNS programs from J (plain_R0, A matched restart, B two-stage), "
                               "J programs.jsonl stage=pre_lns; replayed with check_program; sha = "
                               "w5_contract.program_sha; reused only if replayed sha == J programs.jsonl sha == "
                               "J rows.jsonl sha and replayed len == recorded len; dedup by full sha256",
                 "per_parent": pools,
                 "construction_cost_rule": "reported separately from J rows (r0, A incl r0, B incl r0, union = "
                                           "A + B - r0); never recharged as S CPU"},
        "arms": {
            "a": "shortest pool program (tie: lexicographically smallest full sha256); value_lns.improve "
                 "time_limit=30, seed=s, defaults",
            "b": "J arm A's pre-LNS program (matched restart); value_lns.improve time_limit=30, seed=s, defaults",
            "c": "probe each pool program in ascending-sha order: value_lns.improve time_limit=3, seed=s (any failed probe => "
                 "(c) failed for that seed); select "
                 "best verified probe by (probe output replayed len, candidate sha); continuation: "
                 "value_lns.improve on the selected probe's output program, time_limit = 30 - sum of measured "
                 "probe process CPU, seed = int(sha256('S|{s}|{parent}|{candidate_sha}')[:8], 16); final = "
                 "shortest replayed program among all verified probe outputs and the continuation (tie: smaller "
                 "sha). Singleton pool: (c) == (a), shared run, scored a tie.",
        },
        "resume_rule": "value_lns.improve builds a fresh engine per call and exposes no state, so probes are NOT "
                       "resumed; the continuation is a fresh deterministic seed started from the probe's output "
                       "program",
        "sharing": "an LNS call with identical (input sha, seed, time_limit) within a seed is run once and charged "
                   "once (e.g. a == b when the shortest program is A's; singleton pools)",
        "arm_run_order": "per parent, per seed (2,3,4): a, b, then c probes, then c continuation",
        "failure_rule": "exception, engine errors>0 in improve stats, or replay failure => that arm/seed failed; "
                        "a parent with any failed arm/seed is incomplete; no reruns; failed cases never replaced",
        "cpu_check": "process CPU per improve call; flag |cpu - time_limit| > 10% of limit or |cpu - wall| > 10% "
                     "of wall",
        "scoring": {"per_parent": "seed mean of replayed final len per arm",
                    "saving_vs_control": "control mean - (c) mean (positive = (c) better); win = strictly > 0",
                    "report": "W/T/L, sum, sum excluding largest win, sum excluding top two wins, vs (a) and vs (b)",
                    "advance_rule": "advance only if all 9 parents complete and valid AND, against EACH of (a) "
                                    "and (b): >= 3 winning parents and sum excluding the largest win > 0. No "
                                    "end-to-end speedup claim."},
        "replay": "every pool, selected, probe, continuation and final program replayed with check_program; "
                  "program, len, full sha256 saved in S_programs.jsonl; report re-replays all",
        "deadline_rules": {"admit_by_utc": ADMIT_BY.isoformat(), "hard_deadline_utc": HARD_DEADLINE.isoformat(),
                           "admission": "start a parent only if now + max(360 s, 1.2 x max observed parent "
                                        "wall) <= 15:40 UTC and MemAvailable >= 4 GiB",
                           "memory": "before each LNS call wait until MemAvailable >= 4 GiB (pause logged)",
                           "no_reruns": "a parent with a start event in S_events.jsonl is never rerun"},
        "env": {"OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
                "NUMBA_NUM_THREADS": "1", "cpu_pin": "taskset -c 3"},
        "commands": {
            "freeze": "taskset -c 3 python scripts/dec18_s_select.py --mode freeze",
            "smoke": "OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMBA_NUM_THREADS=1 taskset -c 3 "
                     "python scripts/dec18_s_select.py --mode test --lns 4 --probe 1 --out docs/plans/dec18/S_test",
            "eval": "OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMBA_NUM_THREADS=1 setsid nohup "
                    "taskset -c 3 python scripts/dec18_s_select.py --mode eval > docs/plans/dec18/S_eval.log 2>&1 &",
            "report": "taskset -c 3 python scripts/dec18_s_report.py"},
        "source_hashes": {f: file_sha(ROOT / f) for f in HASHED},
        "outputs": {"ledger": str(LEDGER.relative_to(ROOT)), "rows": str(ROWS.relative_to(ROOT)),
                    "programs": str(PROGRAMS.relative_to(ROOT)), "events": str(EVENTS.relative_to(ROOT)),
                    "results": "docs/plans/dec18/S_results.md"},
        "data_seals": "practice parents above + practice_0038 only; never data/puzzles.csv, v19b, reserved/fresh/"
                      "exposed IDs; J_* files read-only; outputs append-only",
    }
    MANIFEST.write_text(json.dumps(man, indent=1) + "\n")
    print(json.dumps({pid: [(c["len"], c["sha256"][:12], c["sources"]) for c in v["candidates"]] + v["issues"]
                      for pid, v in pools.items()}, indent=1))


def verify_freeze():
    man = json.loads(MANIFEST.read_text())
    bad = [f for f, h in man["source_hashes"].items() if file_sha(ROOT / f) != h]
    if bad:
        raise SystemExit(f"frozen source hash mismatch: {bad}")
    return man


# ------------------------------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["freeze", "test", "eval"], required=True)
    ap.add_argument("--lns", type=float, default=LNS_S)
    ap.add_argument("--probe", type=float, default=PROBE_S)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    if a.mode == "freeze":
        return freeze()

    L = Ledger(LEDGER, f"{a.mode} pid{os.getpid()}")
    want = {DEBUG_PARENT} | (set(EVAL_PARENTS) if a.mode == "eval" else set())
    P = {x.id: x for x in load_puzzles(ROOT / "data/practice_puzzles.csv") if x.id in want}
    p38 = P[DEBUG_PARENT]
    import w5_g3_root as G3
    toy = [G3.restart(p38, j)[1] for j in (None, 1, 2)]
    value_lns.improve(p38, [tuple(i) for i in toy[0]], time_limit=2.0, seed=0)   # numba warm-up
    L.charge("setup: imports + toy restarts + value_lns 2 s warm-up on practice_0038")

    if a.mode == "test":
        out = a.out
        if out is None or out.resolve() == DEC18.resolve():
            raise SystemExit("test mode: explicit --out away from eval outputs")
        out.mkdir(parents=True, exist_ok=True)
        # toy pools on the debug parent: 3 distinct (from restarts; one duplicated), 2, and 1 candidates
        mk = lambda progs: {W.program_sha(q): {"sha256": W.program_sha(q), "len": check_program(p38, q),
                                               "program": [list(i) for i in q], "sources": [f"toy{k}"]}
                            for k, q in enumerate(progs)}
        tests = {"pool3_dup": (toy + [toy[1]], toy[1]), "pool2": (toy[:2], toy[1]), "pool1": (toy[:1], toy[0])}
        res = {}
        for name, (progs, a_prog) in tests.items():
            cands = mk(progs)
            seeds_out, sel_a, order = run_parent(p38, DEBUG_PARENT, cands, W.program_sha(a_prog), [2], a.lns,
                                                 a.probe, L, out / "programs.jsonl")
            res[name] = {"pool": [(c["len"], c["sha256"][:12]) for c in cands.values()], "sel_a": sel_a[:12],
                         "seeds": seeds_out}
            append(out / "rows.jsonl", [{"test": name, **res[name]}])
            L.charge(f"test {name} bookkeeping")
            s2 = seeds_out[2]
            print(name, "pool", res[name]["pool"], "a", s2["a"]["len"], s2["a"]["shared_by"], "b", s2["b"]["len"],
                  "c", s2["c"]["len"], s2["c"].get("final_from"), "calls", s2["distinct_lns_calls"],
                  "cpu", s2["lns_cpu_charged"], flush=True)
        return

    # ---- eval
    man = verify_freeze()
    L.charge("freeze hash verification")
    started = set()
    if EVENTS.exists():
        started = {json.loads(l)["parent"] for l in EVENTS.read_text().splitlines()
                   if l.strip() and json.loads(l)["event"] == "start"}
    max_wall = 0.0
    for idx, pid in enumerate(EVAL_PARENTS):
        if pid in started:
            print(pid, "already started; never rerun", flush=True)
            continue
        proj = max(PARENT_PROJ_MIN_S, 1.2 * max_wall)
        if now_utc() + dt.timedelta(seconds=proj) > ADMIT_BY:
            append(EVENTS, [{"parent": pid, "event": "not_admitted", "utc": now_utc().isoformat(),
                             "reason": f"cannot finish by 15:40 UTC (proj {proj:.0f}s)"}])
            continue
        if mem_available_kb() < MEM_MIN_KB:
            wait_mem(L)
        p = P[pid]
        cands, issues, prov = load_pool(p, pid)
        frozen = [c["sha256"] for c in man["pool"]["per_parent"][pid]["candidates"]]
        if sorted(cands) != sorted(frozen):
            issues.append("pool differs from frozen manifest")
        a_sha = prov.get("A", {}).get("sha256") if prov.get("A", {}).get("status") == "ok" else None
        append(EVENTS, [{"parent": pid, "event": "start", "utc": now_utc().isoformat(), "pool": sorted(cands),
                         "issues": issues}])
        L.charge(f"{pid}: pool load + replay")
        w0 = time.time()
        if issues or a_sha is None:
            row = {"parent": pid, "index": idx, "valid": False, "issues": issues, "pool_provenance": prov}
        else:
            for c in cands.values():
                append(PROGRAMS, [{"parent": pid, "role": ["pool"] + c["sources"], "len": c["len"],
                                   "sha256": c["sha256"], "valid": True, "program": c["program"]}])
            seeds_out, sel_a, order = run_parent(p, pid, cands, a_sha, SEEDS, a.lns, a.probe, L, PROGRAMS)
            valid = all(seeds_out[s][k]["ok"] for s in SEEDS for k in "abc")
            mean = lambda k: (sum(seeds_out[s][k]["len"] for s in SEEDS) / len(SEEDS)) if valid else None
            row = {"parent": pid, "index": idx, "valid": valid, "issues": issues, "pool_size": len(cands),
                   "pool": [{"sha256": c["sha256"], "len": c["len"], "sources": c["sources"]}
                            for c in sorted(cands.values(), key=lambda c: c["sha256"])],
                   "pool_provenance": prov, "pool_cost": pool_cost(pid), "a_input": sel_a, "b_input": a_sha,
                   "probe_order": order, "seeds": seeds_out,
                   "a_mean": mean("a"), "b_mean": mean("b"), "c_mean": mean("c"),
                   "lns_cpu_charged": round(sum(seeds_out[s]["lns_cpu_charged"] for s in SEEDS), 3)}
        wall = time.time() - w0
        max_wall = max(max_wall, wall)
        row.update({"parent_wall": round(wall, 3), "end_utc": now_utc().isoformat()})
        append(ROWS, [row])
        append(EVENTS, [{"parent": pid, "event": "end", "utc": now_utc().isoformat(), "valid": row["valid"]}])
        L.charge(f"{pid}: bookkeeping")
        print(pid, "valid", row["valid"], "a/b/c", row.get("a_mean"), row.get("b_mean"), row.get("c_mean"),
              f"wall {wall:.0f}s", flush=True)


if __name__ == "__main__":
    main()
