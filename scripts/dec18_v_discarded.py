"""Dec18 lane V: value of the openings discarded by J's retained pair (descriptive measurement only).
Protocol: docs/plans/dec18/V_manifest.json (frozen before any outcome on the three F parents).

Per parent (one isolated child process each, sequential, core 0, SCHED_IDLE, 2 GiB address-space cap):
  1. Reproduce F exactly: J.Search(p, 360).root_pass() and the pair-selection lines of J.Search.stage2 (verbatim,
     as in F), then F's layer-1/layer-2 enumeration on the same S.gen in F's order (alt, base, remaining first
     choices in menu order; second menus in menu order). Pair, root plans, L1 keys/menus and every L2
     (plan id, succ_key, state_key, content_key) are compared with F's frozen records
     docs/plans/night/F_eval/records/<parent>.jsonl. Any mismatch stops that parent's comparison (no completions).
  2. Complete every L2 state (inside the pair and outside) with J's exact path S.evaluate(...): W.check_plan,
     W.apply, J.CovCompletion (unchanged builder rollout via w5_contract.builder_step, shared per-parent cache as in
     J), W.finish (schedule_squeeze) and check_program. S.ceiling is set to +inf after the pair is selected (the 360
     CPU-s ceiling applies only to the root pass, as in F). One fsynced row per state.
  3. Best inside / best outside = min (replayed len, full program sha256) over verified (status ok) states of each
     pool. value_lns.improve 30 s (J.run_lns: wall-clock limit; CPU and wall recorded, >10% mismatch flagged), seeds
     2, 3, 4, after a 2 s numba warm-up on practice_0038 in the same process. Order per seed: inside first for
     parent index 0 and 2, outside first for parent index 1; identical programs share one run.

Usage (driver; never run two V processes at once):
  python scripts/dec18_v_discarded.py drive --mode test --parents practice_0038 --out docs/plans/dec18/V_test/run1
  python scripts/dec18_v_discarded.py drive --mode eval
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import resource
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEC = ROOT / "docs/plans/dec18"
NIGHT = ROOT / "docs/plans/night"
LEDGER = DEC / "V_ledger.jsonl"
MANIFEST = DEC / "V_manifest.json"
EVAL_PARENTS = ["practice_0075", "practice_0158", "practice_0111"]
DEBUG_PARENT = "practice_0038"
F_RECORDS = {"eval": NIGHT / "F_eval/records", "test": NIGHT / "F_test/run2/records"}
J_CEILING = 360.0
MENU_MAX = 8
SEEDS = [2, 3, 4]
LNS_S = 30.0
AS_CAP = 2 << 30                                 # 2 GiB address space per process
RELIEF_VMSIZE_KB = int(1.6 * 1024 * 1024)        # clear completion caches above this (outcome-neutral)
MEM_MIN_KB = 4 * 1024 * 1024
ADMIT_BY = dt.datetime(2026, 12, 18, 15, 40, tzinfo=dt.timezone.utc)
HARD_DEADLINE = dt.datetime(2026, 12, 18, 16, 0, tzinfo=dt.timezone.utc)
PARENT_PROJ_MIN = 1200.0                         # CPU-s (wall at full core) projection floor per parent
CPU_CORE = 0
BENCH_CORES = {1, 2, 3}
ENV1 = {"OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "NUMBA_NUM_THREADS": "1",
        "PYTHONHASHSEED": "0"}
THROUGHPUT_MIN = 0.90


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def meminfo() -> dict:
    d = {}
    for l in open("/proc/meminfo"):
        k, v = l.split(":", 1)
        d[k] = int(v.split()[0])
    return d


def mem_available_kb() -> int:
    return meminfo().get("MemAvailable", 0)


def vm_status() -> dict:
    out = {}
    for l in open("/proc/self/status"):
        if l.startswith(("VmPeak", "VmSize", "VmRSS", "VmHWM")):
            k, v = l.split(":", 1)
            out[k] = int(v.split()[0])
    return out


def file_sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def append(path: Path, recs):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        for r in recs:
            f.write(json.dumps(r) + "\n")
        f.flush()
        os.fsync(f.fileno())


def ledger_total() -> float:
    return sum(json.loads(l)["cpu_s"] for l in LEDGER.read_text().splitlines() if l.strip())


# ------------------------------------------------------------------------------------------ overlap sampling
def bench_snapshot() -> dict:
    """Python processes currently on cores 1-3 with ps %CPU and cumulative utime+stime (/proc)."""
    tick = os.sysconf("SC_CLK_TCK")
    out = subprocess.run(["ps", "-eo", "pid,psr,pcpu,etime,args"], capture_output=True, text=True).stdout
    procs = []
    for line in out.splitlines()[1:]:
        parts = line.split(None, 4)
        if len(parts) < 5:
            continue
        pid, psr, pcpu, etime, args = parts
        if int(psr) not in BENCH_CORES or "python" not in args:
            continue
        try:
            st = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()
            cpu = (int(st[11]) + int(st[12])) / tick
        except OSError:
            cpu = None
        procs.append({"pid": int(pid), "psr": int(psr), "pcpu": float(pcpu), "etime": etime,
                      "args": args[:160], "cpu_s": cpu})
    return {"utc": now_utc().isoformat(), "wall": time.time(), "mem_available_kb": mem_available_kb(),
            "procs": procs}


def throughput(a: dict, b: dict) -> list:
    dw = b["wall"] - a["wall"]
    A = {p["pid"]: p for p in a["procs"]}
    out = []
    for p in b["procs"]:
        q = A.get(p["pid"])
        if q and q["cpu_s"] is not None and p["cpu_s"] is not None and dw > 0:
            out.append({"pid": p["pid"], "psr": p["psr"], "args": p["args"][:80], "busy_at_start": q["pcpu"] >= 50,
                        "cpu_per_wall": round((p["cpu_s"] - q["cpu_s"]) / dw, 3)})
    return out


def interference(a: dict, b: dict) -> list:
    """Benchmark processes busy at window start (ps %CPU >= 50) running < 0.90 CPU-s/wall-s over >= 10 s."""
    if b["wall"] - a["wall"] < 10.0:
        return []
    return [t for t in throughput(a, b) if t["busy_at_start"] and t["cpu_per_wall"] < THROUGHPUT_MIN]


def window(a: dict, b: dict) -> dict:
    return {"start_utc": a["utc"], "end_utc": b["utc"], "wall_s": round(b["wall"] - a["wall"], 2),
            "mem_available_kb": [a["mem_available_kb"], b["mem_available_kb"]],
            "ps_start": [{k: p[k] for k in ("pid", "psr", "pcpu", "etime", "args")} for p in a["procs"]],
            "bench_cpu_per_wall": throughput(a, b), "interference": interference(a, b)}


# ------------------------------------------------------------------------------------------ child
class Abort(BaseException):
    pass


def check_isolation():
    aff = os.sched_getaffinity(0)
    pol = os.sched_getscheduler(0)
    soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    ok = aff == {CPU_CORE} and pol == os.SCHED_IDLE and 0 < hard <= AS_CAP and 0 < soft <= AS_CAP
    for k, v in ENV1.items():
        ok = ok and os.environ.get(k) == v
    return ok, {"affinity": sorted(aff), "sched_idle": pol == os.SCHED_IDLE, "rlimit_as": [soft, hard]}


def wait_mem(where: str, events: list):
    """Pause (60 s steps) while MemAvailable < 4 GiB; abort if the admission deadline passes while paused."""
    while mem_available_kb() < MEM_MIN_KB:
        events.append({"pause": where, "mem_available_kb": mem_available_kb(), "utc": now_utc().isoformat()})
        if now_utc() >= ADMIT_BY:
            raise Abort(f"memory pause at {where} reached the 15:40 admission deadline")
        time.sleep(60)


def load_f(path: Path):
    recs = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    pair = next(r for r in recs if r["kind"] == "pair")
    l1 = {r["first_index"]: r for r in recs if r["kind"] == "L1"}
    l2 = [r for r in recs if r["kind"] == "L2"]
    return pair, l1, l2


def child(pid: str, k: int, mode: str, out: Path, lns_s: float, limit_states: int | None):
    ok, iso = check_isolation()
    if not ok:
        raise SystemExit(f"isolation not enforced: {iso}")
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(Abort("SIGTERM (hard deadline/stop)")))
    c_start, u_start = time.process_time(), now_utc().isoformat()
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.insert(0, str(ROOT / "scripts"))
    import night_j_two_stage as J          # J's frozen runner (read-only use)
    from santa import w5_contract as W
    from santa.io import load_puzzles
    from santa.verify import check_program
    P = {x.id: x for x in load_puzzles(ROOT / "data/practice_puzzles.csv") if x.id in (pid, DEBUG_PARENT)}
    p = P[pid]
    if mode == "eval":
        rows_f, prog_f = DEC / "V_rows.jsonl", DEC / "V_programs.jsonl"
    else:
        rows_f, prog_f = out / "rows.jsonl", out / "programs.jsonl"
    ev_f = out / "child_events.jsonl"
    events: list = []
    row = {"parent": pid, "index": k, "status": "started", "start_utc": u_start, "isolation": iso,
           "reproduction": None, "incomplete": []}
    cpu = {}
    windows = {}
    fpair, fl1, fl2 = load_f(F_RECORDS[mode] / f"{pid}.jsonl")
    try:
        wait_mem("start", events)
        # ---------------- 1. F reproduction (F's child() sequence: no warm-up, J root pass, verbatim pair lines)
        a = bench_snapshot()
        t = time.process_time()
        S = J.Search(p, J_CEILING)
        S.root_pass()
        st1 = S.st1
        base_i = [i for i, pl in enumerate(S.menu0) if pl.kind == "baseline"]
        pair = {"baseline_index": base_i[0] if base_i else None, "alt_index": None}
        if base_i:
            # --- verbatim from J.Search.stage2 (as in F) ---
            b = base_i[0]
            bkey = st1[b].get("successor_key") if st1[b]["status"] == "ok" else None
            cands = [r for i, r in enumerate(st1) if i != b and r["eligible"] and r.get("successor_key") != bkey]
            alt = min(cands, key=lambda r: (r["len"], r["menu_index"])) if cands else None
            # ---
            pair["alt_index"] = alt["menu_index"] if alt else None
        root_plans = [{"menu_index": r["menu_index"], "plan_id": r["plan"]["plan_id"], "kind": r["plan"]["kind"],
                       "status": r["status"], "eligible": r["eligible"], "len": r.get("len"),
                       "successor_key": r.get("successor_key")} for r in st1]
        cpu["root_pass"] = round(time.process_time() - t, 3)
        windows["root_pass"] = window(a, bench_snapshot())
        mism = []
        if (pair["baseline_index"], pair["alt_index"]) != (fpair["baseline_index"], fpair["alt_index"]):
            mism.append({"what": "pair", "mine": pair, "F": [fpair["baseline_index"], fpair["alt_index"]]})
        fr = [{kk: r[kk] for kk in ("menu_index", "plan_id", "kind", "status", "eligible", "len", "successor_key")}
              for r in fpair["root_plans"]]
        if fr != root_plans:
            mism.append({"what": "root_plans", "mine": root_plans, "F": fr})
        # enumeration in F's order on the same generator
        t = time.process_time()
        pair_idx = [i for i in (pair["alt_index"], pair["baseline_index"]) if i is not None]
        order = pair_idx + [i for i in range(len(S.menu0)) if i not in pair_idx]
        states = []                           # (first_index, s1, j, plan2, in_pair, provenance)
        l1_mine = []
        for i in order:
            plan = S.menu0[i]
            W.check_plan(S.s0, plan)
            s1 = W.apply(S.s0, plan)
            try:
                m1 = S.gen.propose(s1, {"menu_max": MENU_MAX}) if not s1.done else []
            except Exception as e:
                m1 = []
                mism.append({"what": "menu_error", "first_index": i, "error": repr(e)[:200]})
            fr1 = fl1.get(i)
            mine1 = {"first_plan_id": plan.plan_id, "succ_key": J.succ_key(s1), "state_key": s1.state_key,
                     "content_key": s1.content_key(), "menu": [m.plan_id for m in m1]}
            l1_mine.append(i)
            if fr1 is None or any(fr1.get(kk) != v for kk, v in mine1.items()):
                mism.append({"what": "L1", "first_index": i, "mine": mine1,
                             "F": {kk: (fr1 or {}).get(kk) for kk in mine1}})
            for j, pl2 in enumerate(m1):
                s2 = W.apply(s1, pl2)
                prov = {"first_index": i, "first_plan_id": plan.plan_id, "first_kind": plan.kind,
                        "second_index": j, "second_plan_id": pl2.plan_id, "second_kind": pl2.kind,
                        "in_pair": i in pair_idx, "succ_key": J.succ_key(s2), "state_key": s2.state_key,
                        "content_key": s2.content_key()}
                states.append((i, s1, j, pl2, i in pair_idx, prov))
        f2 = [{kk: r.get(kk) for kk in ("first_index", "first_plan_id", "second_index", "second_plan_id",
                                        "in_pair", "succ_key", "state_key", "content_key")} for r in fl2]
        m2 = [{kk: s[5][kk] for kk in ("first_index", "first_plan_id", "second_index", "second_plan_id",
                                       "in_pair", "succ_key", "state_key", "content_key")} for s in states]
        if [i for i in order] != [i for i in fl1]:
            mism.append({"what": "L1 order", "mine": order, "F": list(fl1)})
        l2_bad = [x for x, y in zip(m2, f2) if x != y]
        if len(m2) != len(f2) or l2_bad:
            mism.append({"what": "L2", "n_mine": len(m2), "n_F": len(f2), "first_mismatches": l2_bad[:3]})
        cpu["enumeration"] = round(time.process_time() - t, 3)
        n_in = sum(1 for s in states if s[4])
        row["reproduction"] = {"ok": not mism, "mismatches": mism, "pair": pair, "n_states": len(states),
                               "n_inside": n_in, "n_outside": len(states) - n_in,
                               "F_records": str(F_RECORDS[mode] / f"{pid}.jsonl"),
                               "F_records_sha256": file_sha(F_RECORDS[mode] / f"{pid}.jsonl")}
        append(ev_f, [{"event": "reproduction", "parent": pid, "ok": not mism, "n_mismatch": len(mism),
                       "utc": now_utc().isoformat()}])
        if mism:
            row["status"] = "stopped_reproduction_mismatch"
            raise Abort("F reproduction mismatch; comparison stopped for this parent")
        S.gen = None                          # generator no longer needed
        S.ceiling = math.inf                  # 360 CPU-s ceiling applied to the root pass only

        # ---------------- 2. complete every L2 state (J's evaluate path), streamed
        if limit_states is not None:          # test mode only: first N inside + first N outside
            ins = [s for s in states if s[4]][:limit_states]
            outs = [s for s in states if not s[4]][:limit_states]
            states = [s for s in states if any(s is x for x in ins + outs)]
        t = time.process_time()
        a = bench_snapshot()
        done_rows = []
        reliefs = 0
        for n, (i, s1, j, pl2, inside, prov) in enumerate(states):
            if now_utc() >= HARD_DEADLINE - dt.timedelta(minutes=10):
                raise Abort("completion loop reached 15:50 UTC")
            wait_mem(f"state {n}", events)
            S.records = []
            w0 = time.time()
            r = S.evaluate(2, s1, pl2, j, "inside" if inside else "outside")
            wall = time.time() - w0
            if "MemoryError" in str(r.get("error", "")):
                raise Abort(f"MemoryError in completion of state {n} (address-space cap)")
            vm = vm_status()
            rr = {"parent": pid, "n": n, **prov, "status": r["status"], "len": r.get("len"),
                  "program_sha256": r.get("program_sha"), "committed_writes": r.get("committed_writes"),
                  "cpu": r.get("cpu"), "wall": round(wall, 3), "end_state_key": r.get("end_state_key"),
                  "rollout_new_states": r.get("rollout_new_states"),
                  "reused_cached_continuation": r.get("reused_cached_continuation"),
                  "reused_finish": r.get("reused_finish"), "covers_flag": r.get("covers_flag"),
                  "error": r.get("error"), "vm_kb": vm, "utc": now_utc().isoformat()}
            if r["status"] == "ok" and r.get("successor_key") != prov["succ_key"]:
                rr["status"] = "key_mismatch"
                rr["error"] = f"evaluate successor_key {r.get('successor_key')} != {prov['succ_key']}"
            append(rows_f, [rr])
            done_rows.append((rr, r.get("program")))
            if vm.get("VmSize", 0) > RELIEF_VMSIZE_KB:
                S.comp.cache.clear()
                S.comp.covers.clear()
                S.fin.clear()
                W._BSTEP.clear()
                reliefs += 1
                events.append({"relief_cache_clear_after_state": n, "vm_kb": vm})
        cpu["completions"] = round(time.process_time() - t, 3)
        windows["completions"] = window(a, bench_snapshot())
        S.records = []
        S.comp = S.fin = None
        row["cache_reliefs"] = reliefs

        # ---------------- 3. pools and best programs
        def pool(inside):
            return [(rr, prog) for rr, prog in done_rows if rr["in_pair"] == inside]

        def best(pl):
            okk = [(rr, prog) for rr, prog in pl if rr["status"] == "ok"]
            return min(okk, key=lambda x: (x[0]["len"], x[0]["program_sha256"])) if okk else (None, None)

        res = {}
        for name, inside in (("inside", True), ("outside", False)):
            pl = pool(inside)
            b_rr, b_prog = best(pl)
            lens = sorted(rr["len"] for rr, _ in pl if rr["status"] == "ok")
            res[name] = {"pool": len(pl), "verified": len(lens),
                         "failed": len(pl) - len(lens),
                         "lens": lens, "best_len": b_rr["len"] if b_rr else None,
                         "best_sha256": b_rr["program_sha256"] if b_rr else None,
                         "best_n": b_rr["n"] if b_rr else None,
                         "best_provenance": ({kk: b_rr[kk] for kk in ("first_index", "first_plan_id", "second_index",
                                                                      "second_plan_id", "succ_key")} if b_rr else None),
                         "completion_cpu": round(sum(rr["cpu"] or 0 for rr, _ in pl), 3)}
            res[name]["_prog"] = b_prog
        complete_pools = all(res[nm]["verified"] == res[nm]["pool"] for nm in res)
        for nm in ("inside", "outside"):
            if res[nm]["_prog"] is not None:
                n2 = check_program(p, res[nm]["_prog"])
                if n2 != res[nm]["best_len"]:
                    raise Abort(f"replay of best {nm} {n2} != {res[nm]['best_len']}")
                append(prog_f, [{"parent": pid, "side": nm, "stage": "pre_lns", "len": n2,
                                 "sha256": res[nm]["best_sha256"], "provenance": res[nm]["best_provenance"],
                                 "program": res[nm]["_prog"]}])
        gap_pre = (res["outside"]["best_len"] - res["inside"]["best_len"]
                   if res["inside"]["best_len"] is not None and res["outside"]["best_len"] is not None else None)

        # ---------------- 4. LNS: seeds 2,3,4; 30 s each side; warm-up first
        lns = {}
        if res["inside"]["_prog"] is not None and res["outside"]["_prog"] is not None:
            from santa import value_lns
            t = time.process_time()
            import w5_g3_root as G3
            value_lns.improve(P[DEBUG_PARENT], [tuple(x) for x in G3.restart(P[DEBUG_PARENT], None)[1]],
                              time_limit=2.0, seed=0)
            cpu["lns_warmup"] = round(time.process_time() - t, 3)
            same = res["inside"]["best_sha256"] == res["outside"]["best_sha256"]
            sides = ["inside", "outside"] if k % 2 == 0 else ["outside", "inside"]
            for s in SEEDS:
                for side in sides:
                    if same and side == sides[1]:
                        lns[f"{side}_s{s}"] = {**lns[f"{sides[0]}_s{s}"], "shared_with": sides[0]}
                        continue
                    if now_utc() + dt.timedelta(seconds=lns_s * 3 + 60) > ADMIT_BY:
                        lns[f"{side}_s{s}"] = {"status": "not_admitted_deadline"}
                        continue
                    wait_mem(f"lns {side} s{s}", events)
                    a = bench_snapshot()
                    try:
                        post, n_post, lcpu, lwall, flags, st = J.run_lns(p, res[side]["_prog"], s, lns_s)
                        if n_post > res[side]["best_len"]:
                            flags.append("post longer than pre")
                        lns[f"{side}_s{s}"] = {"status": "ok", "post_len": n_post, "post_sha256": W.program_sha(post),
                                               "cpu": lcpu, "wall": lwall, "flags": flags, "stats": st}
                        append(prog_f, [{"parent": pid, "side": side, "stage": "post_lns", "seed": s, "len": n_post,
                                         "sha256": W.program_sha(post), "program": post}])
                    except Exception as e:
                        lns[f"{side}_s{s}"] = {"status": "failed", "error": repr(e)[:300]}
                    windows[f"lns_{side}_s{s}"] = window(a, bench_snapshot())
            cpu["lns"] = round(sum(v.get("cpu", 0) for kk, v in lns.items() if "shared_with" not in v), 3)

        def mean(side):
            v = [lns.get(f"{side}_s{s}", {}).get("post_len") for s in SEEDS]
            return sum(v) / len(v) if all(x is not None for x in v) else None
        mi, mo = mean("inside"), mean("outside")
        for nm in res:
            res[nm].pop("_prog")
        row.update(status="complete" if (complete_pools and mi is not None and mo is not None) else "partial",
                   pools=res, complete_pools=complete_pools, gap_pre=gap_pre, lns=lns,
                   post_mean={"inside": mi, "outside": mo},
                   gap_post_mean=(mo - mi) if (mi is not None and mo is not None) else None,
                   gap_post_by_seed={s: (lns[f"outside_s{s}"]["post_len"] - lns[f"inside_s{s}"]["post_len"])
                                     for s in SEEDS if lns.get(f"outside_s{s}", {}).get("post_len") is not None
                                     and lns.get(f"inside_s{s}", {}).get("post_len") is not None})
        if not complete_pools:
            row["incomplete"].append("some completions failed; comparison descriptive only")
    except (Abort, MemoryError, KeyboardInterrupt) as e:
        if row["status"] == "started":
            row["status"] = "partial"
        row["stop"] = repr(e)[:300]
    except Exception as e:
        row["status"] = "failed"
        row["stop"] = repr(e)[:300]
    ru = resource.getrusage(resource.RUSAGE_SELF)
    row.update(cpu_stages=cpu, process_cpu=round(time.process_time() - c_start, 3), peak_rss_kb=ru.ru_maxrss,
               vm_kb=vm_status(), events=events, overlap=windows, end_utc=now_utc().isoformat())
    append(out / "child_rows.jsonl", [row])
    print(json.dumps({kk: row.get(kk) for kk in ("parent", "status", "gap_pre", "gap_post_mean", "process_cpu",
                                                  "peak_rss_kb", "stop")}), flush=True)


# ------------------------------------------------------------------------------------------ driver
def charge(label, cpu, **extra):
    append(LEDGER, [{"label": label, "cpu_s": round(cpu, 3), "utc": now_utc().isoformat(), **extra}])


def drive(mode: str, parents: list, out: Path, lns_s: float, limit_states):
    c_self = time.process_time()
    events = out / "events.jsonl"
    out.mkdir(parents=True, exist_ok=True)
    started = set()
    if events.exists():
        started = {json.loads(l).get("parent") for l in events.read_text().splitlines()
                   if l.strip() and json.loads(l).get("event") == "parent_start"}
    observed = []
    for k, pid in enumerate(parents):
        if pid in started:
            append(events, [{"event": "stop", "reason": f"{pid} started earlier (no reruns)",
                             "utc": now_utc().isoformat()}])
            break
        while mem_available_kb() < MEM_MIN_KB and now_utc() < ADMIT_BY:
            append(events, [{"event": "pause_mem", "before": pid, "mem_kb": mem_available_kb(),
                             "utc": now_utc().isoformat()}])
            time.sleep(60)
        proj = max(PARENT_PROJ_MIN, 1.3 * max(observed, default=0.0)) if mode == "eval" else 120.0
        reason = None
        if now_utc() + dt.timedelta(seconds=proj) > ADMIT_BY:
            reason = f"projected finish {proj:.0f}s from now is after 15:40 UTC admission limit"
        elif mem_available_kb() < MEM_MIN_KB:
            reason = f"MemAvailable {mem_available_kb()} kB < 4 GiB at admission deadline"
        if reason:
            append(events, [{"event": "stop", "before": pid, "reason": reason, "missing": parents[k:],
                             "utc": now_utc().isoformat()}])
            print("STOP", pid, reason, flush=True)
            break
        wall_left = max(60, int((HARD_DEADLINE - now_utc()).total_seconds() - 5 * 60))
        append(events, [{"event": "parent_start", "parent": pid, "ledger": round(ledger_total(), 1), "proj": proj,
                         "wall_timeout_s": wall_left, "mem_kb": mem_available_kb(), "utc": now_utc().isoformat()}])
        env = {**os.environ, **ENV1}
        cmd = ["taskset", "-c", str(CPU_CORE), "chrt", "--idle", "0", "prlimit", f"--as={AS_CAP}",
               sys.executable, str(Path(__file__).resolve()), "child", "--parent", pid, "--index", str(k),
               "--mode", mode, "--out", str(out), "--lns", str(lns_s)]
        if limit_states is not None:
            cmd += ["--limit-states", str(limit_states)]
        ru0 = resource.getrusage(resource.RUSAGE_CHILDREN)
        w0 = time.time()
        try:
            rc = subprocess.run(cmd, env=env, timeout=wall_left).returncode
        except subprocess.TimeoutExpired:
            rc = "wall_timeout"
        ru1 = resource.getrusage(resource.RUSAGE_CHILDREN)
        ccpu = (ru1.ru_utime - ru0.ru_utime) + (ru1.ru_stime - ru0.ru_stime)
        observed.append(ccpu)
        charge(f"{mode} child {pid} (imports, F reproduction, completions, LNS, overlap sampling)", ccpu,
               rc=rc, wall_s=round(time.time() - w0, 1), child_maxrss_kb=ru1.ru_maxrss)
        append(events, [{"event": "parent_end", "parent": pid, "rc": rc, "cpu": round(ccpu, 3),
                         "utc": now_utc().isoformat()}])
        rows = [json.loads(l) for l in (out / "child_rows.jsonl").read_text().splitlines()] \
            if (out / "child_rows.jsonl").exists() else []
        r = next((x for x in rows if x["parent"] == pid), None)
        slow = [t for w in (r or {}).get("overlap", {}).values() for t in w.get("interference", [])]
        if r is None or r["status"] == "failed" or slow:
            why = "no child row" if r is None else (f"child status {r['status']}" if r["status"] == "failed"
                                                     else f"interference: benchmark throughput < {THROUGHPUT_MIN}: "
                                                          f"{slow[:3]}")
            append(events, [{"event": "stop", "after": pid, "reason": why, "missing": parents[k + 1:],
                             "utc": now_utc().isoformat()}])
            print("STOP after", pid, why, flush=True)
            break
    else:
        append(events, [{"event": "complete", "utc": now_utc().isoformat()}])
    charge(f"{mode} driver pid{os.getpid()}", time.process_time() - c_self)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["drive", "child"])
    ap.add_argument("--mode", choices=["eval", "test"], default="eval")
    ap.add_argument("--parents", nargs="*")
    ap.add_argument("--parent")
    ap.add_argument("--index", type=int, default=0)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--lns", type=float, default=LNS_S)
    ap.add_argument("--limit-states", type=int)
    a = ap.parse_args()
    if a.cmd == "child":
        if a.mode == "eval" and (a.lns != LNS_S or a.limit_states is not None):
            raise SystemExit("eval child takes frozen settings only")
        child(a.parent, a.index, a.mode, a.out, a.lns, a.limit_states)
        return
    ok, iso = check_isolation()
    if not ok:
        raise SystemExit(f"driver isolation not enforced: {iso}")
    if not LEDGER.exists():
        append(LEDGER, [{"label": "V ledger opened", "cpu_s": 0.0, "opened_utc": now_utc().isoformat(),
                         "admit_by_utc": ADMIT_BY.isoformat(), "hard_deadline_utc": HARD_DEADLINE.isoformat(),
                         "basis": "process CPU (children via RUSAGE_CHILDREN, driver self)"}])
    if a.mode == "eval":
        if a.parents or a.out or a.lns != LNS_S or a.limit_states is not None:
            raise SystemExit("eval mode takes the frozen settings only")
        man = json.loads(MANIFEST.read_text())
        bad = {k: v for k, v in man["source_hashes"].items() if file_sha(ROOT / k) != v}
        if bad:
            raise SystemExit(f"frozen hash mismatch: {sorted(bad)}")
        drive("eval", EVAL_PARENTS, DEC / "V_eval", LNS_S, None)
    else:
        if a.parents != [DEBUG_PARENT] or a.out is None:
            raise SystemExit("test mode: practice_0038 only, explicit --out")
        drive("test", a.parents, a.out, a.lns, a.limit_states)


if __name__ == "__main__":
    main()
