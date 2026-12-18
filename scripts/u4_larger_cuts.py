"""Dec 18 lane U4: larger shared-boundary cuts (k = 3, 4 prioritised) on the nine J practice parents.

Governing text: docs/plans/dec18/owner-comment-7829956939.md ("Execute U4 larger cuts on practice"),
with the reopening spec (7827972857), the original U4 validator report (7808483215) and the Dec 18
safeguards (7829934764). Frozen protocol: docs/plans/dec18/U4_manifest.json.

Reuses the original U4 cut generator and validator (santa.pulse_overlap: generate, describe/validate,
splice) unchanged. New here: process-CPU query caps, k strata with a deterministic alternating order,
a bounded exact-query cache, the step-1 ceiling, and the repair-vs-LNS comparison.

Data seals: reads data/practice_puzzles.csv only, filtered to the nine parents plus the debug
parents. Never opens data/puzzles.csv.

  python scripts/u4_larger_cuts.py sources                  # freeze: starting programs + replay
  python scripts/u4_larger_cuts.py ceiling                  # step 1 (nine parents)
  python scripts/u4_larger_cuts.py run --core N             # step 2 worker (claims parents by lock)
  python scripts/u4_larger_cuts.py debug --parents practice_0038 --arm-seconds 20   # tiny fixtures
  python scripts/u4_larger_cuts.py report                   # step 4
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import resource
import sys
import time
from collections import Counter, OrderedDict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa import pulse_overlap as po  # noqa: E402
from santa.helper_pulse import decide  # noqa: E402
from santa.io import load_puzzles  # noqa: E402
from santa.pulse_dag import DagState  # noqa: E402
from santa.pulse_types import (FEASIBLE, INFEASIBLE, BudgetExceeded, Limits, Query,  # noqa: E402
                               replay_recipes)
from santa.verify import check_program  # noqa: E402
from santa.virtual_registers import squeeze  # noqa: E402

PARENTS = ["practice_0075", "practice_0158", "practice_0111", "practice_0094", "practice_0046",
           "practice_0059", "practice_0007", "practice_0060", "practice_0012"]
DEBUG_PARENTS = ["practice_0038", "practice_0058", "practice_0106"]
PRACTICE_CSV = ROOT / "data/practice_puzzles.csv"
J_PROGRAMS = ROOT / "docs/plans/night/J_eval/programs.jsonl"
J_TEST_PROGRAMS = ROOT / "docs/plans/night/J_test/c20/programs.jsonl"
D18 = ROOT / "docs/plans/dec18"
LEDGER = D18 / "U4_ledger.jsonl"
ROWS = D18 / "U4_rows.jsonl"
PROGRAMS = D18 / "U4_programs.jsonl"
EVENTS = D18 / "U4_events.jsonl"
CEILING = D18 / "U4_ceiling.json"
SOURCES = D18 / "U4_sources.json"
LOCKDIR = Path("/home/user/wt3/queue/locks/santa-pr1-dec18-am-v1/parents")

# ---- frozen parameters (mirrored in U4_manifest.json) ----
CAP = 12                    # cut size cap (original U4 generator)
KMAX = 4                    # largest k in the fixed family
PRIMARY = (4, 3)            # primary strata, alternating; k=4 first (larger potential savings)
LOW = (2, 1, 0)             # secondary stratum (k <= 2), descending k
PATTERN = ("k4", "k3", "low")   # round-robin pattern over strata queues; an empty queue is skipped
QUERY_CPU = 10.0            # per-query cap, process CPU-s
ARM_CPU = 300.0             # per arm per parent, process CPU-s, everything included
LNS_SEED = 2                # continuation seed for value_lns.improve (J used 0 and 1)
CACHE_MAX = 200_000         # bounded cache entries (LRU)
MEM_FLOOR = 4 << 30         # MemAvailable floor (bytes): pause new starts / evict below it
MEM_EVICT = 5 << 30         # evict half the cache when MemAvailable drops below this
ADMIT_UTC = "2026-12-18T15:40:00+00:00"
HARD_UTC = "2026-12-18T16:00:00+00:00"
PARENT_PROJ_S = 15 * 60     # projected wall per parent (2 x 300 CPU-s + generation, replay, margin)


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def program_sha(prog) -> str:
    """Same definition as J (santa.w5_contract.program_sha)."""
    return hashlib.sha256(json.dumps([list(i) for i in prog], separators=(",", ":")).encode()).hexdigest()


def file_sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def append_jsonl(path, row) -> None:
    line = (json.dumps(row, separators=(",", ":")) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        os.write(fd, line)
        os.fsync(fd)
    finally:
        os.close(fd)


def ledger(event: str, **kw) -> None:
    append_jsonl(LEDGER, {"t": now_utc(), "event": event, "pid": os.getpid(), **kw})


def mem_available() -> int:
    for line in open("/proc/meminfo"):
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) * 1024
    return 0


def rss_now() -> int:
    for line in open("/proc/self/status"):
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) * 1024
    return 0


def peak_rss() -> int:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024


def load_practice(ids):
    want = set(ids)
    bad = want - set(PARENTS) - set(DEBUG_PARENTS)
    if bad:
        raise SystemExit(f"sealed: {sorted(bad)} not allowed")
    return {p.id: p for p in load_puzzles(PRACTICE_CSV) if p.id in want}


# --------------------------------------------------------------------------- CPU-capped limits
class CpuLimits(Limits):
    """Limits whose deadline is process CPU (time.process_time), not wall time."""

    def tick(self, n: int = 1) -> None:
        before = self.nodes
        self.nodes += n
        if self.nodes > self.max_nodes:
            raise BudgetExceeded("nodes")
        if (before >> 8) != (self.nodes >> 8) and time.process_time() > self.deadline:
            raise BudgetExceeded("cpu")

    def check(self) -> None:
        if self.nodes > self.max_nodes:
            raise BudgetExceeded("nodes")
        if time.process_time() > self.deadline:
            raise BudgetExceeded("cpu")

    def remaining(self) -> float:
        return self.deadline - time.process_time()


# --------------------------------------------------------------------------- sources (freeze)
def starting_programs(P):
    """Shortest already-replayed J program per parent (immutable committed artifact);
    ties: smallest sha256. Every candidate's stored sha256 is recomputed."""
    best = {}
    with open(J_PROGRAMS) as f:
        for n, line in enumerate(f):
            r = json.loads(line)
            pid = r["parent"]
            if pid not in PARENTS:
                continue
            prog = [tuple(i) for i in r["program"]]
            sha = program_sha(prog)
            if sha != r["sha256"] or len(prog) != r["len"]:
                raise SystemExit(f"hash/len mismatch {pid} line {n}")
            key = (len(prog), sha)
            if pid not in best or key < best[pid][0]:
                best[pid] = (key, {"parent": pid, "len": len(prog), "sha256": sha,
                                   "source": str(J_PROGRAMS.relative_to(ROOT)), "line": n,
                                   "arm": r.get("arm"), "seed": r.get("seed"),
                                   "stage": r.get("stage")}, prog)
    out = {}
    for pid in PARENTS:
        _, meta, prog = best[pid]
        check_program(P[pid], prog)
        meta["replay"] = "check_program ok"
        out[pid] = (meta, prog)
    return out


def debug_programs(P):
    """Debug fixtures only: practice_0038 from J's smoke test (shortest), others constructed."""
    from santa import split_beam
    out = {}
    best = None
    for line in open(J_TEST_PROGRAMS):
        r = json.loads(line)
        if r["parent"] == "practice_0038":
            prog = [tuple(i) for i in r["program"]]
            if best is None or (len(prog), program_sha(prog)) < (len(best), program_sha(best)):
                best = prog
    if "practice_0038" in P:
        out["practice_0038"] = best
    for pid in ("practice_0058", "practice_0106"):
        if pid in P:
            out[pid] = [tuple(i) for i in split_beam.solve(P[pid], K=32)]
    for pid, prog in out.items():
        check_program(P[pid], prog)
    return out


# --------------------------------------------------------------------------- cuts
def cut_id(N) -> str:
    return "u4:" + hashlib.sha256(json.dumps(sorted(int(v) for v in N)).encode()).hexdigest()[:16]


def stratum_of(k: int):
    if k in PRIMARY:
        return f"k{k}"
    if k in LOW:
        return "low"
    return None


def enumerate_cuts(st: DagState, ov, funnel: dict, deadline=None):
    """All valid cuts of the frozen family (0 <= k <= KMAX, cap CAP) of one state, described."""
    out = []
    for N, meta in po.generate(st, ov, cap=CAP, funnel=funnel):
        if deadline is not None and time.process_time() > deadline:
            raise BudgetExceeded("cpu")
        k, _ = ov.k_of(N)
        if k < 0:
            funnel["k_negative"] += 1
            continue
        funnel["by_k"][k] += 1
        if k > KMAX:
            funnel["k_excluded"] += 1
            continue
        c = po.describe(st, po.make_cut(ov, N, meta), CAP, check_control=False)
        if c.reason:
            funnel["invalid"] += 1
            funnel["excluded_reasons"][c.reason] += 1
            continue
        funnel["k_eligible"] += 1
        out.append(c)
    return out


def ordered_queue(cuts):
    """Frozen order: strata queues sorted by descending potential savings (|N| - |D| = k + 1),
    then stable cut ID; consumed round-robin over PATTERN, skipping empty queues."""
    qs = {"k4": [], "k3": [], "low": []}
    for c in cuts:
        s = stratum_of(c.k)
        if s:
            qs[s].append((-(len(c.N) - len(c.D)), cut_id(c.N), c))
    for s in qs:
        qs[s].sort(key=lambda x: x[:2])
    idx = {s: 0 for s in qs}
    while any(idx[s] < len(qs[s]) for s in qs):
        for s in PATTERN:
            if idx[s] < len(qs[s]):
                yield s, qs[s][idx[s]][2]
                idx[s] += 1


def ceiling_of(st: DagState, cuts) -> dict:
    """Optimistic removable writes over the fixed cut set: |union over cuts of (N minus D)|,
    each removed instruction counted once. Also per stratum."""
    allu = set()
    by = {"k4": set(), "k3": set(), "low": set()}
    for c in cuts:
        rem = set(c.N) - set(c.D)
        allu |= rem
        by[stratum_of(c.k)] |= rem
    return {"all": len(allu), "k3_k4": len(by["k3"] | by["k4"]),
            **{s: len(v) for s, v in by.items()}, "cuts": len(cuts),
            "cuts_by_stratum": dict(Counter(stratum_of(c.k) for c in cuts))}


# --------------------------------------------------------------------------- cache
class ProofCache:
    """Bounded LRU of completed oracle decisions. Key: complete boundary (S, D), semantics
    (value limit, k, relaxed helper oracle) and budget (query CPU cap). Only completed results
    (feasible with witness, or infeasible with every budget 0..k excluded) are stored;
    interrupted (unknown) results are never stored."""

    def __init__(self, maxsize=CACHE_MAX):
        self.d = OrderedDict()
        self.maxsize = maxsize
        self.hits = self.misses = self.evictions = self.stored = 0

    @staticmethod
    def key(S, D, limit, k, cap):
        return (frozenset(S), frozenset(D), int(limit), int(k), "relaxed_helper_pulse", float(cap))

    def get(self, key):
        v = self.d.get(key)
        if v is None:
            self.misses += 1
            return None
        self.d.move_to_end(key)
        self.hits += 1
        return v

    def put(self, key, status, recipes):
        if status not in (FEASIBLE, INFEASIBLE):
            return
        self.d[key] = (status, tuple(recipes))
        self.d.move_to_end(key)
        self.stored += 1
        while len(self.d) > self.maxsize:
            self.d.popitem(last=False)
            self.evictions += 1

    def pressure(self):
        """Evict half the entries when host MemAvailable is below MEM_EVICT."""
        if mem_available() < MEM_EVICT and self.d:
            n = len(self.d) // 2 or len(self.d)
            for _ in range(n):
                self.d.popitem(last=False)
            self.evictions += n
            return n
        return 0


# --------------------------------------------------------------------------- repair arm
def try_repair(st, c, pz, cache: ProofCache, arm_end: float, ev: dict, funnel: dict):
    """One query (CPU cap min(QUERY_CPU, arm remainder)) plus splice/squeeze/verify.
    Returns a verified strictly shorter program or None."""
    cap = QUERY_CPU
    key = ProofCache.key(c.S, c.D, pz.value_limit, c.k, cap)
    hit = cache.get(key)
    q0 = time.process_time()
    if hit is not None:
        status, recs = hit
        ev["cache"] = "hit"
        funnel["cache_hits"] = funnel.get("cache_hits", 0) + 1
        if status == INFEASIBLE:
            funnel["skipped_proved_miss"] = funnel.get("skipped_proved_miss", 0) + 1
    else:
        rem = arm_end - q0
        qcap = min(cap, rem)
        if qcap <= 0:
            raise BudgetExceeded("cpu")
        lim = CpuLimits(deadline=q0 + qcap)
        funnel["oracle_called"] += 1
        d = decide(Query(c.S, c.D, c.D, pz.value_limit), c.k, lim)
        status, recs = d.status, tuple(d.recipes)
        ev["exhausted"] = d.exhausted
        ev["nodes"] = lim.nodes
        if qcap < cap and status not in (FEASIBLE, INFEASIBLE):
            ev["truncated_by_arm"] = True
        cache.put(key, status, recs)
    ev["status"] = status
    ev["q_cpu"] = round(time.process_time() - q0, 4)
    if status == INFEASIBLE:
        funnel["infeasible"] += 1
        return None
    if status != FEASIBLE:
        funnel["unknown"] += 1
        return None
    funnel["feasible"] += 1
    try:
        held = replay_recipes(c.S, recs, pz.value_limit)
        if not c.D <= held or len({r.result for r in recs}) != len(recs):
            raise ValueError("witness")
    except ValueError:
        funnel["witness_bad"] += 1
        ev["fail"] = "witness_bad"
        return None
    sp = po.splice(st, c, recs)
    if sp is None:
        funnel["cyclic"] += 1
        ev["fail"] = "cyclic"
        return None
    defs, pos, needed = sp
    ev["virtual"] = [len(st.defs), len(needed)]
    if len(needed) < len(st.defs):
        funnel["virtual_gain"] += 1
        funnel["virtual_saved"] += len(st.defs) - len(needed)
    info: dict = {}
    prog = squeeze(pz, defs, pos, info)
    if prog is None:
        funnel["alloc_fail"] += 1
        ev["fail"] = "alloc_fail"
        return None
    if not info.get("exact_fit"):
        funnel["belady"] += 1
    try:
        check_program(pz, prog)
    except Exception:  # noqa: BLE001
        funnel["replay_fail"] += 1
        ev["fail"] = "replay_fail"
        return None
    ev["physical"] = [len(st.program), len(prog)]
    if len(prog) >= len(st.program):
        funnel["no_strict_gain"] += 1
        ev["fail"] = "no_strict_gain"
        return None
    return [tuple(x) for x in prog]


def repair_arm(pz, start, budget=None, events_out=None, parent_tag=None):
    """Repair arm. Everything (lift, generation, validation, oracle, squeeze, verification) is
    charged to the process-CPU budget. After an accepted repair, all boundaries are regenerated on
    the new state (a superset of the affected ones); exclusions are reused only through the exact
    (S, D, limit, k, cap) cache key, never by cut identity."""
    budget = ARM_CPU if budget is None else budget
    c0, w0 = time.process_time(), time.monotonic()
    end = c0 + budget
    best = [tuple(i) for i in start]
    check_program(pz, best)
    funnel = po.new_funnel()
    cache = ProofCache()
    acc = []
    regens = 0
    stop = "exhausted"
    noop = None
    nq = Counter()
    try:
        st0 = DagState(pz, best)
        info: dict = {}
        p0 = squeeze(pz, st0.defs, st0.pos, info)
        noop = {"start_len": len(best), "defs": len(st0.defs),
                "noop_squeeze_len": len(p0) if p0 else None, "exact_fit": info.get("exact_fit")}
        while True:
            st = DagState(pz, best)
            ov = po.Overlap(st)
            regens += 1
            g0 = time.process_time()
            cuts = enumerate_cuts(st, ov, funnel, deadline=end)
            gen_cpu = time.process_time() - g0
            accepted = None
            for s, c in ordered_queue(cuts):
                if time.process_time() > end:
                    raise BudgetExceeded("cpu")
                ev = {"parent": parent_tag, "regen": regens, "cut": cut_id(c.N), "stratum": s,
                      "k": c.k, "n": len(c.N), "d": len(c.D)}
                nq[s] += 1
                prog = try_repair(st, c, pz, cache, end, ev, funnel)
                if events_out is not None:
                    events_out.append(ev)
                if cache.pressure():
                    ledger("cache_evict_pressure", parent=parent_tag, mem_available=mem_available())
                if prog is not None:
                    accepted = prog
                    acc.append({"cut": cut_id(c.N), "stratum": s, "k": c.k, "n": len(c.N),
                                "d": len(c.D), "before": len(best), "after": len(prog),
                                "virtual": ev.get("virtual"), "regen": regens,
                                "gen_cpu": round(gen_cpu, 3),
                                "cpu_at": round(time.process_time() - c0, 3)})
                    break
            if accepted is None:
                break
            funnel["accepted"] += 1
            funnel["saved"] += len(best) - len(accepted)
            best = accepted
    except BudgetExceeded:
        stop = "budget"
    check_program(pz, best)
    cpu, wall = time.process_time() - c0, time.monotonic() - w0
    f = {k: (dict(v) if isinstance(v, Counter) else v) for k, v in funnel.items()}
    return best, {"cpu": round(cpu, 3), "wall": round(wall, 3), "stop": stop, "regens": regens,
                  "accepted": acc, "funnel": f, "queries_by_stratum": dict(nq), "noop": noop,
                  "cache": {"entries": len(cache.d), "hits": cache.hits, "misses": cache.misses,
                            "stored": cache.stored, "evictions": cache.evictions}}


# --------------------------------------------------------------------------- LNS arm
def lns_arm(pz, start, budget=None, seed=LNS_SEED):
    """Continued value_lns.improve from the identical start; warm-up (JIT) and replay are charged
    to the arm, and the LNS time_limit is the remainder of the 300 CPU-s budget. value_lns uses
    wall time; process CPU is measured and a mismatch > 10% is flagged."""
    from santa import value_lns
    budget = ARM_CPU if budget is None else budget
    c0, w0 = time.process_time(), time.monotonic()
    best = [tuple(i) for i in start]
    check_program(pz, best)
    value_lns.warmup(pz, best)
    warm = time.process_time() - c0
    tl = max(0.0, budget - (time.process_time() - c0))
    stats: dict = {}
    l0c, l0w = time.process_time(), time.monotonic()
    out = value_lns.improve(pz, best, time_limit=tl, seed=seed, stats=stats)
    lcpu, lwall = time.process_time() - l0c, time.monotonic() - l0w
    check_program(pz, out)
    out = [tuple(i) for i in out]
    if len(out) > len(best):
        out = best
    cpu, wall = time.process_time() - c0, time.monotonic() - w0
    flags = []
    if tl > 0 and abs(lcpu - lwall) > 0.10 * lwall:
        flags.append("lns_cpu_wall_mismatch")
    if abs(cpu - budget) > 0.10 * budget:
        flags.append("arm_cpu_vs_budget_mismatch")
    return out, {"cpu": round(cpu, 3), "wall": round(wall, 3), "warmup_cpu": round(warm, 3),
                 "time_limit": round(tl, 3), "lns_cpu": round(lcpu, 3), "lns_wall": round(lwall, 3),
                 "flags": flags, "seed": seed,
                 "stats": {k: v for k, v in stats.items() if isinstance(v, (int, float, str))}}


# --------------------------------------------------------------------------- commands
def cmd_sources(args):
    P = load_practice(PARENTS)
    src = starting_programs(P)
    rows = {pid: meta for pid, (meta, _) in src.items()}
    total = sum(m["len"] for m in rows.values())
    out = {"parents": rows, "order": PARENTS, "total_len": total,
           "ten_percent_writes": total * 0.10, "j_programs_sha256": file_sha(J_PROGRAMS)}
    print(json.dumps(out, indent=1))
    if args.write:
        if SOURCES.exists():
            raise SystemExit("refusing to overwrite U4_sources.json")
        SOURCES.write_text(json.dumps(out, indent=1) + "\n")


def cmd_ceiling(args):
    """Step 1 on the nine (untimed generation on core 0, idle priority)."""
    if CEILING.exists():
        raise SystemExit("ceiling already computed; no reruns")
    P = load_practice(PARENTS)
    src = starting_programs(P)
    ledger("step1_start")
    c0 = time.process_time()
    per = {}
    for pid in PARENTS:
        meta, prog = src[pid]
        t = time.process_time()
        st = DagState(P[pid], prog)
        ov = po.Overlap(st)
        funnel = po.new_funnel()
        cuts = enumerate_cuts(st, ov, funnel)
        ceil = ceiling_of(st, cuts)
        per[pid] = {"start_len": meta["len"], "defs": len(st.defs), **ceil,
                    "generated": funnel["generated"], "distinct": funnel["distinct"],
                    "too_big": funnel["too_big"], "k_negative": funnel["k_negative"],
                    "k_excluded": funnel["k_excluded"], "invalid": funnel["invalid"],
                    "by_k": dict(funnel["by_k"]), "cpu": round(time.process_time() - t, 3)}
        print(pid, per[pid], flush=True)
    total = sum(v["start_len"] for v in per.values())
    comb = sum(v["all"] for v in per.values())
    comb34 = sum(v["k3_k4"] for v in per.values())
    out = {"parents": per, "start_total": total, "ceiling_all": comb, "ceiling_k3_k4": comb34,
           "ceiling_all_pct": round(100 * comb / total, 2),
           "ceiling_k3_k4_pct": round(100 * comb34 / total, 2),
           "gate": "continue" if comb >= 0.10 * total else "stop_fixed_family",
           "cpu": round(time.process_time() - c0, 3), "peak_rss": peak_rss(), "t": now_utc()}
    CEILING.write_text(json.dumps(out, indent=1) + "\n")
    ledger("step1_done", cpu=out["cpu"], ceiling_all=comb, ceiling_k3_k4=comb34, start_total=total,
           gate=out["gate"])
    print(json.dumps({k: v for k, v in out.items() if k != "parents"}))


def run_parent(pz, start, meta, idx, events_path, tag):
    """Both arms from the identical start; arm order alternates by frozen parent index."""
    order = ("repair", "lns") if idx % 2 == 0 else ("lns", "repair")
    res = {}
    for arm in order:
        ledger("arm_start", parent=pz.id, arm=arm, mem_available=mem_available())
        a0 = time.process_time()
        try:
            if arm == "repair":
                evs = []
                prog, st = repair_arm(pz, start, events_out=evs, parent_tag=pz.id)
                for e in evs:
                    append_jsonl(events_path, e)
            else:
                prog, st = lns_arm(pz, start)
            check_program(pz, prog)
            err = None
        except Exception as e:  # noqa: BLE001  failure keeps the starting program
            prog, st, err = [tuple(i) for i in start], {}, repr(e)
        cpu = time.process_time() - a0
        res[arm] = (prog, st, err, cpu)
        ledger("arm_done", parent=pz.id, arm=arm, cpu=round(cpu, 3), len=len(prog), error=err,
               peak_rss=peak_rss(), mem_available=mem_available())
    return order, res


def cmd_run(args):
    """Worker: take parents in frozen order by O_EXCL lock, run both arms, append rows/programs."""
    tag = args.tag
    ids = args.parents or PARENTS
    P = load_practice(ids)
    if args.debug:
        progs = debug_programs(P)
        src = {pid: ({"parent": pid, "len": len(p), "sha256": program_sha(p), "source": "debug"}, p)
               for pid, p in progs.items()}
    else:
        src = starting_programs(P)
    rows_path = Path(args.rows) if args.rows else ROWS
    progs_path = Path(args.programs) if args.programs else PROGRAMS
    events_path = Path(args.events) if args.events else EVENTS
    admit = datetime.fromisoformat(ADMIT_UTC).timestamp()
    global ARM_CPU
    if args.arm_seconds:
        ARM_CPU = args.arm_seconds
    for idx, pid in enumerate(PARENTS if not args.debug else ids):
        if pid not in ids:
            continue
        if time.time() + PARENT_PROJ_S > admit:
            ledger("not_admitted_deadline", parent=pid, core=args.core)
            continue
        while mem_available() < MEM_FLOOR:
            ledger("pause_memory", parent=pid, mem_available=mem_available())
            time.sleep(60)
        if not args.debug:
            lock = LOCKDIR / f"U4_{pid}.lock"
            try:
                fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, json.dumps({"lane": "U4", "pid": os.getpid(), "core": args.core,
                                         "t": now_utc()}).encode())
                os.close(fd)
            except FileExistsError:
                continue
        meta, start = src[pid]
        pz = P[pid]
        ledger("parent_start", parent=pid, core=args.core, start_len=len(start),
               start_sha256=program_sha(start), mem_available=mem_available())
        p0c, p0w = time.process_time(), time.monotonic()
        order, res = run_parent(pz, start, meta, idx, events_path, tag)
        row = {"parent": pid, "idx": idx, "core": args.core, "start_len": len(start),
               "start_sha256": program_sha(start), "order": order}
        for arm, (prog, st, err, cpu) in res.items():
            check_program(pz, prog)
            sha = program_sha(prog)
            row[arm] = {"len": len(prog), "sha256": sha, "saved": len(start) - len(prog),
                        "cpu": round(cpu, 3), "error": err, "stats": st}
            if len(prog) < len(start):
                append_jsonl(progs_path, {"parent": pid, "arm": arm, "len": len(prog),
                                          "sha256": sha, "start_sha256": program_sha(start),
                                          "start_len": len(start),
                                          "provenance": f"U4 {arm} arm from {meta.get('source')}"
                                                        f" line {meta.get('line')}",
                                          "replay": "check_program ok", "program": [list(i) for i in prog]})
        row["advantage"] = row["lns"]["len"] - row["repair"]["len"]
        row["parent_cpu"] = round(time.process_time() - p0c, 3)
        row["parent_wall"] = round(time.monotonic() - p0w, 3)
        row["peak_rss"] = peak_rss()
        row["t"] = now_utc()
        append_jsonl(rows_path, row)
        ledger("parent_done", parent=pid, core=args.core, cpu=row["parent_cpu"],
               repair_len=row["repair"]["len"], lns_len=row["lns"]["len"], peak_rss=row["peak_rss"])
        print(pid, len(start), row["repair"]["len"], row["lns"]["len"], row["parent_cpu"], flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["sources", "ceiling", "run"])
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--core", type=int, default=-1)
    ap.add_argument("--tag", default="U4")
    ap.add_argument("--parents", nargs="*")
    ap.add_argument("--debug", action="store_true", help="debug parents only (tests/fixtures)")
    ap.add_argument("--arm-seconds", type=float, default=0.0)
    ap.add_argument("--rows")
    ap.add_argument("--programs")
    ap.add_argument("--events")
    args = ap.parse_args(argv)
    if args.debug and (not args.parents or set(args.parents) - set(DEBUG_PARENTS)):
        raise SystemExit("--debug requires --parents from the debug set")
    if args.cmd == "run" and not args.debug and (args.arm_seconds or args.rows or args.programs):
        raise SystemExit("frozen run: no overrides")
    {"sources": cmd_sources, "ceiling": cmd_ceiling, "run": cmd_run}[args.cmd](args)


if __name__ == "__main__":
    main()
