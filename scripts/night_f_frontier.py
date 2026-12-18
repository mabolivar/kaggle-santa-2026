"""Night lane F: exploratory two-layer frontier measurement on J's frozen G menu (feasibility only).
Protocol: docs/plans/night/F_manifest.json (frozen before any outcome on the three practice parents).

Per parent (one isolated child process each, sequential, core 0, SCHED_IDLE, 1 GiB address-space cap):
  1. J's retained pair, computed with J's frozen code: J.Search(p, 360).root_pass() (R0 completions), then the
     selection lines of J.Search.stage2 verbatim (baseline + best distinct nonbaseline by (len, menu_index) among
     eligible root plans whose succ_key differs from the baseline successor). No stage-2 completions.
  2. Layer 1: every legal root menu choice (same menu object, same GroupGenerator instance S.gen) is applied.
     Layer 2: the menu is regenerated at each actual successor with S.gen.propose(s1, {"menu_max": 8}) (J's call,
     J's handling of s1.done and of propose exceptions) and every second choice is applied (check_plan + apply).
     Order: J's pair branches first (alt, then base, as J generates them), then the remaining first choices in
     menu order. Streamed: one provenance record per state is appended to disk as it is produced; only key sets
     are held in memory. No pruning, no completions of layer-2 states, no scores.
  3. Counts under three identity keys: succ_key = sha(state_key, covers) (primary, J's exact successor identity),
     state_key (prefix + commit boundaries), content_key (values/remaining; equivalence for the future NOT proven,
     reported separately as a diagnostic). inside = layer-2 states reachable via a pair opening, outside = via a
     non-pair opening; shared = inside & outside; only_outside = outside - inside.

Usage (driver; never run two F processes at once):
  python scripts/night_f_frontier.py drive --mode test --parents practice_0038 --out docs/plans/night/F_test/run1
  python scripts/night_f_frontier.py drive --mode eval
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import resource
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NIGHT = ROOT / "docs/plans/night"
LEDGER = NIGHT / "F_ledger.jsonl"
MANIFEST = NIGHT / "F_manifest.json"
EVAL_PARENTS = ["practice_0075", "practice_0158", "practice_0111"]
DEBUG_PARENT = "practice_0038"
CAP, RESERVE = 1800.0, 180.0
LAUNCH_LIMIT = CAP - RESERVE                    # 1,620
PROJ_MIN = 250.0                                # per-parent projection floor (w5_g3 R0 43-84 CPU-s, x3 margin)
J_CEILING = 360.0                               # J's construction ceiling (root-pass eligibility)
MENU_MAX = 8
AS_CAP = 1 << 30                                # 1 GiB address space, whole F workload (one process at a time)
MEM_MIN_KB = 4 * 1024 * 1024
DEADLINE = dt.datetime(2026, 12, 18, 7, 0, tzinfo=dt.timezone.utc)
REPORT_WALL = 15 * 60
CPU_CORE = 0
BENCH_CORES = {1, 2, 3}
ENV1 = {"OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "NUMBA_NUM_THREADS": "1",
        "PYTHONHASHSEED": "0"}
THROUGHPUT_MIN = 0.90                           # benchmark CPU-s per wall-s over an F window; below -> stop


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def mem_available_kb() -> int:
    for l in open("/proc/meminfo"):
        if l.startswith("MemAvailable:"):
            return int(l.split()[1])
    return 0


def swap_used_kb() -> int:
    d = {}
    for l in open("/proc/meminfo"):
        k, v = l.split(":", 1)
        d[k] = int(v.split()[0])
    return d.get("SwapTotal", 0) - d.get("SwapFree", 0)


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
    """Processes currently on cores 1-3 with %CPU (ps lifetime average) and cumulative utime+stime (/proc)."""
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
            "swap_used_kb": swap_used_kb(), "procs": procs}


def throughput(a: dict, b: dict) -> list:
    """CPU-s per wall-s for each benchmark pid present in both snapshots."""
    dw = b["wall"] - a["wall"]
    A = {p["pid"]: p for p in a["procs"]}
    out = []
    for p in b["procs"]:
        q = A.get(p["pid"])
        if q and q["cpu_s"] is not None and p["cpu_s"] is not None and dw > 0:
            out.append({"pid": p["pid"], "psr": p["psr"], "args": p["args"][:80],
                        "cpu_per_wall": round((p["cpu_s"] - q["cpu_s"]) / dw, 3)})
    return out


# ------------------------------------------------------------------------------------------ child
class Abort(BaseException):   # not swallowed by J.evaluate's `except Exception`
    pass


def check_isolation():
    aff = os.sched_getaffinity(0)
    pol = os.sched_getscheduler(0)
    soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    ok = aff == {CPU_CORE} and pol == os.SCHED_IDLE and 0 < hard <= AS_CAP and 0 < soft <= AS_CAP
    for k, v in ENV1.items():
        ok = ok and os.environ.get(k) == v
    return ok, {"affinity": sorted(aff), "sched_idle": pol == os.SCHED_IDLE, "rlimit_as": [soft, hard]}


def child(pid: str, out: Path):
    ok, iso = check_isolation()
    if not ok:
        raise SystemExit(f"isolation not enforced: {iso}")

    def on_xcpu(*_):
        raise Abort("SIGXCPU: F CPU budget reached")
    signal.signal(signal.SIGXCPU, on_xcpu)
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(Abort("SIGTERM (deadline/stop)")))

    c_start, u_start = time.process_time(), now_utc().isoformat()
    snap0 = bench_snapshot()
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.insert(0, str(ROOT / "scripts"))
    import night_j_two_stage as J          # J's frozen runner: Search / succ_key / CovCompletion (read-only use)
    from santa import w5_contract as W
    from santa.io import load_puzzles
    P = {x.id: x for x in load_puzzles(ROOT / "data/practice_puzzles.csv") if x.id == pid}
    p = P[pid]
    rec_f = out / "records" / f"{pid}.jsonl"
    row = {"parent": pid, "status": "started", "start_utc": u_start, "isolation": iso, "incomplete": []}
    cpu = {}
    mem_events = []

    def memcheck(where):
        m, sw = mem_available_kb(), swap_used_kb()
        if m < MEM_MIN_KB or sw > 0:
            mem_events.append({"where": where, "mem_available_kb": m, "swap_used_kb": sw})
            raise Abort(f"memory stop at {where}: MemAvailable {m} kB, swap {sw} kB")

    S = None
    try:
        memcheck("start")
        # ---- 1. J's retained pair (J's frozen code; root pass completes every root plan, ceiling 360)
        t = time.process_time()
        S = J.Search(p, J_CEILING)
        S.root_pass()
        cpu["root_pass_pair_selection"] = round(time.process_time() - t, 3)
        st1 = S.st1
        base_i = [i for i, pl in enumerate(S.menu0) if pl.kind == "baseline"]
        pair = {"baseline_index": base_i[0] if base_i else None, "alt_index": None, "note": None}
        if not base_i:
            pair["note"] = "no baseline plan in root menu"
        else:
            # --- verbatim from J.Search.stage2 ---
            b = base_i[0]
            bkey = st1[b].get("successor_key") if st1[b]["status"] == "ok" else None
            cands = [r for i, r in enumerate(st1) if i != b and r["eligible"] and r.get("successor_key") != bkey]
            alt = min(cands, key=lambda r: (r["len"], r["menu_index"])) if cands else None
            # ---
            pair["alt_index"] = alt["menu_index"] if alt else None
            if alt is None:
                pair["note"] = "no eligible distinct nonbaseline plan; pair = baseline only"
        near = [r["menu_index"] for r in st1 if r.get("done_cpu") is not None and abs(r["done_cpu"] - J_CEILING) < 60]
        pair["root_plans"] = [{"menu_index": r["menu_index"], "plan_id": r["plan"]["plan_id"],
                               "kind": r["plan"]["kind"], "status": r["status"], "eligible": r["eligible"],
                               "len": r.get("len"), "done_cpu": r.get("done_cpu"),
                               "successor_key": r.get("successor_key")} for r in st1]
        pair["near_ceiling_menu_indices"] = near
        pair["pair_uncertain"] = bool(near) or any(r["status"] != "ok" for r in st1)
        pair["covers_flags"] = len(S.comp.flags)
        row["pair"] = pair
        append(rec_f, [{"kind": "pair", "parent": pid, **pair}])
        memcheck("after root pass")
        # free completion caches: layer enumeration needs only the generator, the root state and the menu
        S.comp = None
        S.fin = None
        S.records = []

        # ---- 2. stream layer 1 -> layer 2
        pair_idx = [i for i in (pair["alt_index"], pair["baseline_index"]) if i is not None]
        order = pair_idx + [i for i in range(len(S.menu0)) if i not in pair_idx]
        t = time.process_time()
        L1 = {}                              # first index -> keys of the layer-1 state
        L2 = {"succ": {}, "state": {}, "content": {}}   # key -> set of first indices reaching it
        sk_covers = {}                       # state_key -> covers seen (collision detector)
        raw2 = valid2 = invalid2 = menus_ok = menus_err = saturated = done1 = 0
        coll = []
        for i in order:
            plan = S.menu0[i]
            c0 = time.process_time()
            r1 = {"kind": "L1", "parent": pid, "first_index": i, "first_plan_id": plan.plan_id,
                  "first_kind": plan.kind, "in_pair": i in pair_idx}
            try:
                W.check_plan(S.s0, plan)
                s1 = W.apply(S.s0, plan)
            except Exception as e:
                r1.update(status="invalid", error=repr(e)[:200])
                append(rec_f, [r1])
                continue
            k1 = {"succ_key": J.succ_key(s1), "state_key": s1.state_key, "content_key": s1.content_key()}
            L1[i] = k1
            if s1.state_key in sk_covers and sk_covers[s1.state_key] != s1.covers:
                coll.append({"layer": 1, "state_key": s1.state_key, "first_index": i})
            sk_covers.setdefault(s1.state_key, s1.covers)
            try:
                m1 = S.gen.propose(s1, {"menu_max": MENU_MAX}) if not s1.done else []
                err = None
            except Exception as e:
                m1, err = [], repr(e)[:300]
            menus_err += err is not None
            menus_ok += err is None
            saturated += len(m1) >= MENU_MAX
            done1 += s1.done
            r1.update(status="ok", **k1, done=s1.done, remaining=len(s1.remaining), menu_len=len(m1),
                      menu_error=err, menu=[m.plan_id for m in m1])
            seconds = []
            for j, pl2 in enumerate(m1):
                raw2 += 1
                r2 = {"kind": "L2", "parent": pid, "first_index": i, "first_plan_id": plan.plan_id,
                      "second_index": j, "second_plan_id": pl2.plan_id, "second_kind": pl2.kind,
                      "in_pair": i in pair_idx}
                try:
                    W.check_plan(s1, pl2)
                    s2 = W.apply(s1, pl2)
                except Exception as e:
                    invalid2 += 1
                    r2.update(status="invalid", error=repr(e)[:200])
                    seconds.append(r2)
                    continue
                valid2 += 1
                k2 = {"succ_key": J.succ_key(s2), "state_key": s2.state_key, "content_key": s2.content_key()}
                if s2.state_key in sk_covers and sk_covers[s2.state_key] != s2.covers:
                    coll.append({"layer": 2, "state_key": s2.state_key, "first_index": i, "second_index": j})
                sk_covers.setdefault(s2.state_key, s2.covers)
                L2["succ"].setdefault(k2["succ_key"], set()).add(i)
                L2["state"].setdefault(k2["state_key"], set()).add(i)
                L2["content"].setdefault(k2["content_key"], set()).add(i)
                r2.update(status="ok", **k2, done=s2.done, remaining=len(s2.remaining))
                seconds.append(r2)
            r1["cpu"] = round(time.process_time() - c0, 4)
            append(rec_f, [r1] + seconds)
            memcheck(f"after first {i}")
        cpu["layers"] = round(time.process_time() - t, 3)

        def split(keymap):
            inside = {k for k, fs in keymap.items() if fs & set(pair_idx)}
            outside = {k for k, fs in keymap.items() if fs - set(pair_idx)}
            return {"distinct": len(keymap), "inside_pair": len(inside), "outside_pair": len(outside),
                    "shared": len(inside & outside), "only_outside": len(outside - inside),
                    "only_inside": len(inside - outside),
                    "multi_opening_states": sum(1 for fs in keymap.values() if len(fs) > 1)}
        l1_valid = len(L1)
        row.update(
            status="complete",
            menu0_len=len(S.menu0), pair_first_indices=pair_idx,
            layer1={"first_choices": len(S.menu0), "valid": l1_valid, "menus_generated": menus_ok,
                    "menu_errors": menus_err, "saturated_menus": saturated, "done_states": done1,
                    "distinct_succ_key": len({v["succ_key"] for v in L1.values()}),
                    "distinct_state_key": len({v["state_key"] for v in L1.values()}),
                    "distinct_content_key": len({v["content_key"] for v in L1.values()})},
            layer2={"raw_successors": raw2, "valid": valid2, "invalid": invalid2,
                    "pair_raw": None,
                    "by_key": {"succ_key (primary, exact)": split(L2["succ"]),
                               "state_key": split(L2["state"]),
                               "content_key (unproven equivalence; diagnostic)": split(L2["content"])}},
            covers_collisions=coll,
            coverage={"first_choices_enumerated": f"{l1_valid}/{len(S.menu0)}",
                      "second_menus_generated": f"{menus_ok}/{l1_valid - done1}",
                      "note": "every legal first choice applied; every second choice of every regenerated menu "
                              "applied; menus are capped at menu_max=8 by J's generator"})
        row["layer2"]["pair_raw"] = sum(
            1 for l in rec_f.read_text().splitlines() if '"kind": "L2"' in l and '"in_pair": true' in l)
    except (Abort, MemoryError, KeyboardInterrupt) as e:
        row["status"] = "partial"
        row["stop"] = repr(e)[:300]
        row["incomplete"].append("layer enumeration interrupted; counts unknown (records on disk are partial)")
    except Exception as e:
        row["status"] = "failed"
        row["stop"] = repr(e)[:300]
    signal.signal(signal.SIGXCPU, signal.SIG_IGN)
    ru = resource.getrusage(resource.RUSAGE_SELF)
    row.update(cpu_stages=cpu, process_cpu=round(time.process_time() - c_start, 3),
               peak_rss_kb=ru.ru_maxrss, mem_events=mem_events, end_utc=now_utc().isoformat())
    snap1 = bench_snapshot()
    row["overlap"] = {"start": snap0, "end": snap1, "bench_cpu_per_wall": throughput(snap0, snap1)}
    append(out / "child_rows.jsonl", [row])
    print(json.dumps({k: row.get(k) for k in ("parent", "status", "process_cpu", "peak_rss_kb")}), flush=True)


# ------------------------------------------------------------------------------------------ driver
def charge(label, cpu, **extra):
    append(LEDGER, [{"label": label, "cpu_s": round(cpu, 3), "utc": now_utc().isoformat(), **extra}])


def drive(mode: str, parents: list, out: Path):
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
            append(events, [{"event": "stop", "reason": f"{pid} started earlier (no reruns)", "utc": now_utc().isoformat()}])
            break
        tot = ledger_total() + (time.process_time() - c_self)
        proj = max(PROJ_MIN, 1.3 * max(observed, default=0.0)) if mode == "eval" else 60.0
        rem_wall = (DEADLINE - now_utc()).total_seconds() - REPORT_WALL
        mem, sw = mem_available_kb(), swap_used_kb()
        reason = None
        if tot + proj > LAUNCH_LIMIT:
            reason = f"ledger {tot:.1f} + projected {proj:.1f} > {LAUNCH_LIMIT}"
        elif rem_wall < proj * 1.5:
            reason = f"remaining wall {rem_wall:.0f}s < 1.5 x projected {proj:.0f}"
        elif mem < MEM_MIN_KB or sw > 0:
            reason = f"MemAvailable {mem} kB / swap {sw} kB"
        if reason:
            append(events, [{"event": "stop", "before": pid, "reason": reason, "missing": parents[k:],
                             "utc": now_utc().isoformat()}])
            print("STOP", pid, reason, flush=True)
            break
        cpu_left = max(1, int(LAUNCH_LIMIT - tot))
        wall_left = max(60, int((DEADLINE - now_utc()).total_seconds() - REPORT_WALL))
        append(events, [{"event": "parent_start", "parent": pid, "ledger": round(tot, 1), "proj": proj,
                         "cpu_rlimit_s": cpu_left, "wall_timeout_s": wall_left, "mem_kb": mem,
                         "utc": now_utc().isoformat()}])
        env = {**os.environ, **ENV1}
        cmd = ["taskset", "-c", str(CPU_CORE), "chrt", "--idle", "0",
               "prlimit", f"--as={AS_CAP}", f"--cpu={cpu_left}:{cpu_left + 30}",
               sys.executable, str(Path(__file__).resolve()), "child", "--parent", pid, "--out", str(out)]
        ru0 = resource.getrusage(resource.RUSAGE_CHILDREN)
        w0 = time.time()
        try:
            rc = subprocess.run(cmd, env=env, timeout=wall_left).returncode
        except subprocess.TimeoutExpired:
            rc = "wall_timeout"
        ru1 = resource.getrusage(resource.RUSAGE_CHILDREN)
        ccpu = (ru1.ru_utime - ru0.ru_utime) + (ru1.ru_stime - ru0.ru_stime)
        observed.append(ccpu)
        charge(f"{mode} child {pid} (incl. imports, J root pass, layers, overlap sampling)", ccpu,
               rc=rc, wall_s=round(time.time() - w0, 1), child_maxrss_kb=ru1.ru_maxrss)
        append(events, [{"event": "parent_end", "parent": pid, "rc": rc, "cpu": round(ccpu, 3),
                         "utc": now_utc().isoformat()}])
        # interference check from the child's overlap window
        rows = [json.loads(l) for l in (out / "child_rows.jsonl").read_text().splitlines()] \
            if (out / "child_rows.jsonl").exists() else []
        r = next((x for x in rows if x["parent"] == pid), None)
        ov = (r or {}).get("overlap", {})
        busy = {q["pid"] for q in ov.get("start", {}).get("procs", []) if q["pcpu"] >= 50.0}
        win = ov.get("end", {}).get("wall", 0) - ov.get("start", {}).get("wall", 0)
        slow = [t for t in ov.get("bench_cpu_per_wall", [])
                if t["pid"] in busy and t["cpu_per_wall"] < THROUGHPUT_MIN] if win >= 10.0 else []
        if r is None or r["status"] != "complete" or slow:
            why = "no child row" if r is None else (f"child status {r['status']}" if r["status"] != "complete"
                                                     else f"benchmark throughput below {THROUGHPUT_MIN}: {slow}")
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
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    if a.cmd == "child":
        child(a.parent, a.out)
        return
    ok, iso = check_isolation()
    if not ok:
        raise SystemExit(f"driver isolation not enforced: {iso}")
    if a.mode == "eval":
        if a.parents or a.out:
            raise SystemExit("eval mode takes the frozen settings only")
        man = json.loads(MANIFEST.read_text())
        bad = {k: v for k, v in man["source_hashes"].items() if file_sha(ROOT / k) != v}
        if bad:
            raise SystemExit(f"frozen hash mismatch: {sorted(bad)}")
        drive("eval", EVAL_PARENTS, NIGHT / "F_eval")
    else:
        if a.parents != [DEBUG_PARENT] or a.out is None:
            raise SystemExit("test mode: practice_0038 only, explicit --out")
        drive("test", a.parents, a.out)


if __name__ == "__main__":
    main()
