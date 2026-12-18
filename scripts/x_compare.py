"""Lane X (santa-pr1-frontier-dagger-v1): small exact comparison of proof search methods.

Owner comment 7841334013 (context 7841256666). Three arms on the SAME ordered cases, one arm per core:

  arm1  target-first exact search: target_pulse.exact_search(order=True, join=4, bound=True), memo of clean
        failures (default), certified join misses only (the pulse_slack `join4_bound` control, unchanged)
  arm2  exact bidirectional bridge: bidir_pulse.bidir_exact(arm="bridge", bridge=2): complete layered frontiers,
        a single forward prefix per meet (unchanged M11 engine)
  arm3  forward U2 (helper_pulse._Search, the E baseline loop of pulse_scale.search) with the existing admissible
        U7 pair-subset bound pulse_bounds.make_bound("subsets") (cached, helper budget <= 2)

Inputs per case are E's own: e_frontier.instance(id) -> original puzzle, residual search puzzle (live starts,
outstanding goals, limit), incumbent suffix (U), immutable prefix. Objective: writes of the searched part.
Proof: no program of <= U-1 writes (complete exclusion) and the incumbent replays on the original puzzle
(L = U); or a shorter relaxed optimum w whose physical schedule replays with length w on the original puzzle.
Interrupted / incomplete enumeration never proves anything. Reverse generators (target_pulse.all_recipes) are
O(limit) per value: before any enumeration the count is estimated and, above RECIPE_CAP, the case is skipped for
that arm as "unsupported (feasibility barrier)"; a runtime guard raises before any large allocation.

Subcommands: freeze | parity | one | run | report
Only data/practice_puzzles.csv is read.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import random
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

FR = ROOT / "docs/plans/frontier"
EFR = Path("/home/user/wt3/fE/docs/plans/frontier")       # lane E records (read-only)
MANIFEST = FR / "X_manifest.json"
LEDGER = FR / "X_ledger.jsonl"
RESULTS = FR / "X_results.jsonl"
RUNS = FR / "X_runs"
SEED = 20261218
E_TOTAL = 47520.0
CAP = 300.0
CHECKPOINTS = (3.0, 30.0, 120.0, 300.0)
SEARCH_CAP = 295.0            # in-process search cap; setup + replay fit inside the 300 CPU-s per case
JOIN = 4
BRIDGE = 2
RECIPE_CAP = 2_000_000        # reverse recipes per enumeration step above which the generator is unsupported
ADMIT_UNTIL = dt.datetime(2026, 12, 18, 15, 40, tzinfo=dt.timezone.utc)
HARD_STOP = dt.datetime(2026, 12, 18, 16, 0, tzinfo=dt.timezone.utc)
ARMS = ("arm1", "arm2", "arm3")
CODE = ["scripts/x_compare.py", "scripts/e_frontier.py", "scripts/pulse_scale.py", "src/santa/target_pulse.py",
        "src/santa/bidir_pulse.py", "src/santa/helper_pulse.py", "src/santa/pulse_bounds.py",
        "src/santa/arithmetic.py", "src/santa/pulse_types.py", "src/santa/verify.py", "src/santa/rank_schedule.py",
        "src/santa/virtual_registers.py", "tests/pulse_reference.py"]
ARM_CODE = {"arm1": ["src/santa/target_pulse.py", "src/santa/helper_pulse.py"],
            "arm2": ["src/santa/bidir_pulse.py", "src/santa/target_pulse.py", "src/santa/helper_pulse.py"],
            "arm3": ["src/santa/helper_pulse.py", "src/santa/pulse_bounds.py", "scripts/pulse_scale.py"]}


def sha_file(p) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def now():
    return dt.datetime.now(dt.timezone.utc)


def append(path, obj):
    with open(path, "a") as f:
        f.write(json.dumps(obj) + "\n")
        f.flush()
        os.fsync(f.fileno())


# ------------------------------------------------------------------------------------------- feasibility
def recipe_count(v: int, limit: int) -> int:
    """Exact length of target_pulse.all_recipes(v, limit) up to the divisor term (bounded by 2*sqrt(v))."""
    return v // 2 + max(0, limit - v) + limit // v + 2 * math.isqrt(v)


def reverse_estimate(need, limit):
    per = {str(v): recipe_count(v, limit) for v in sorted(need)}
    return dict(first_layer_recipes=sum(per.values()), max_per_value=max(per.values()) if per else 0)


def needs_reverse(arm, cap_writes):
    """Does the arm's exact generator enumerate reverse recipes at this cap (cap = U-1 writes)?
    arm1: the root join (<= JOIN writes, certified misses cut) decides every budget <= JOIN without expansion.
    arm2: horizon starts at 0+0+BRIDGE; the first layer is forward (|flayer| = 1 <= |rlayer| = 1), giving
          horizon 1+BRIDGE; anything beyond needs a reverse layer."""
    if arm == "arm1":
        return cap_writes > JOIN
    if arm == "arm2":
        return cap_writes > 1 + BRIDGE
    return False


def support(arm, need, limit, cap_writes):
    est = reverse_estimate(need, limit)
    if needs_reverse(arm, cap_writes) and est["first_layer_recipes"] > RECIPE_CAP:
        return False, est
    return True, est


class FeasibilityBarrier(Exception):
    pass


# ------------------------------------------------------------------------------------------- freeze
def band_ok(b):
    return b in ("1-2", "3-4", "5-6")


def cmd_freeze(a):
    split = json.load(open(EFR / "E_split.json"))
    man = json.load(open(EFR / "E_manifest.json"))
    first = [json.loads(l) for l in open(EFR / "E_results.jsonl")]
    retry = [json.loads(l) for l in open(EFR / "E_retry_results.jsonl")]
    train = set(split["train"])
    meta = man["instances"]
    drain = json.load(open(EFR / "E_drain_snapshot.json"))
    live = {x["id"] for x in drain["live"]}
    attempts = {}
    for r in first:
        attempts.setdefault(r["id"], []).append(dict(r, attempt=r.get("attempt") or 1, src="E_results.jsonl"))
    for r in retry:
        attempts.setdefault(r["id"], []).append(dict(r, attempt=r.get("attempt") or 2, src="E_retry_results.jsonl"))

    def qualifying(rows):
        for r in sorted(rows, key=lambda r: r["attempt"]):
            if r.get("rc") not in (0, None):
                continue
            if r["proved"] or (r["stop"] == "cpu_timeout" and r["cpu_s"] >= 300.0):
                return r
        return None

    elig_W, elig_R, excl = [], [], Counter()
    for iid, rows in sorted(attempts.items()):
        m = meta[iid]
        if m["split"] != "train" or m["parent"] not in train:
            excl["not_train"] += 1
            continue
        if iid in live:
            excl["in_flight_at_freeze"] += 1
            continue
        r0 = rows[0]
        if r0["U"] == r0["n"] or r0["U_in"] == r0["n"]:
            excl["trivial_U_eq_n"] += 1
            continue
        q = qualifying(rows)
        if q is None:
            excl["no_qualifying_attempt"] += 1
            continue
        c = dict(id=iid, parent=m["parent"], cohort=m["cohort"], tier=m["tier"], band=m["band"], n=q["n"],
                 U=q["U_in"], gap=q["U_in"] - q["n"], baseline=dict(
                     attempt=q["attempt"], retry_selected=q["attempt"] > 1, src=q["src"], proved=q["proved"],
                     stop=q["stop"], L=q["L"], U=q["U"], cpu_s=q["cpu_s"], cap=q["cap"], exhausted=q["exhausted"],
                     checkpoints=q.get("checkpoints"), kind=q.get("kind")))
        if m["cohort"] == "W":
            if m["tier"] == "tiny":
                elig_W.append(c)
            else:
                excl["W_nontiny"] += 1
        else:
            if band_ok(m["band"]) and q["n"] <= 8 and q["U_in"] - q["n"] <= 6:
                elig_R.append(c)
            else:
                excl["R_outside_bands_or_n"] += 1
    rng = random.Random(SEED)
    used = set()
    W = sorted(elig_W, key=lambda c: c["id"])
    rng.shuffle(W)
    picks_W = []
    for c in W:
        if len(picks_W) < 6 and c["parent"] not in used:
            picks_W.append(c)
            used.add(c["parent"])
    bands = ["1-2", "3-4", "5-6"]
    pools = {b: sorted([c for c in elig_R if c["band"] == b], key=lambda c: c["id"]) for b in bands}
    for b in bands:
        rng.shuffle(pools[b])
    picks_R = {b: [] for b in bands}
    want_status = [True, False, True, False]          # alternate solved / unresolved where available
    spill = []
    for rnd in range(4):
        for b in bands:                                # bands interleaved
            pool = pools[b]
            if not pool:
                continue
            ws = want_status[rnd]

            def pick(pred):
                for c in pool:
                    if pred(c):
                        pool.remove(c)
                        return c
                return None
            c = (pick(lambda c: c["baseline"]["proved"] == ws and c["parent"] not in used)
                 or pick(lambda c: c["parent"] not in used)
                 or pick(lambda c: c["baseline"]["proved"] == ws)
                 or pick(lambda c: True))
            if c is None:
                continue
            if c["parent"] in used:
                spill.append(c["id"])
            used.add(c["parent"])
            picks_R[b].append(c)
    order = [c for c in picks_W]
    for i in range(4):
        for b in bands:
            if i < len(picks_R[b]):
                order.append(picks_R[b][i])
    # inputs + feasibility, recomputed from E's own instance builder
    import e_frontier as ef
    from santa.verify import check_program
    cases = []
    for pos, c in enumerate(order):
        p, q, prog, prefix, s2a = ef.instance(c["id"])
        U = check_program(q, prog)
        full = prefix + (ef.to_actual(prog, s2a) if s2a else prog)
        assert check_program(p, full) == len(prefix) + U == len(prefix) + c["U"], c["id"]
        need = frozenset(q.targets) - frozenset(q.starting_values)
        assert len(need) == c["n"], c["id"]
        sup = {}
        for arm in ARMS:
            ok, est = support(arm, need, q.value_limit, U - 1)
            sup[arm] = dict(supported=ok, needs_reverse=needs_reverse(arm, U - 1),
                            reason=None if ok else "unsupported (feasibility barrier)", estimate=est)
        cases.append(dict(c, order=pos, value_limit=q.value_limit, live_starts=len(q.starting_values),
                          prefix_len=len(prefix), search_puzzle_hash=ef.puzzle_hash(q), puzzle_hash=ef.puzzle_hash(p),
                          incumbent_replay_sha=ef.replay_sha(full), cap_writes=U - 1,
                          arm3_bound_active=c["n"] >= 2, support=sup))
    eledger = sum(float(json.loads(l).get("cpu_s") or 0) for l in open(EFR / "E_ledger.jsonl"))
    out = dict(
        lane="X", dispatch_key="santa-pr1-frontier-dagger-v1", directive="owner comment 7841334013 (context 7841256666)",
        branch="frontier/x-exact-compare", base="frontier/e-pulse-tiers @ 717f3e2", frozen_utc=now().isoformat(timespec="seconds"),
        frozen_before_outcomes=True,
        e_sources={f: sha_file(EFR / f) for f in ("E_results.jsonl", "E_retry_results.jsonl", "E_manifest.json",
                                                  "E_split.json", "E_drain_snapshot.json", "E_ledger.jsonl")},
        e_ledger_cpu_s_at_freeze=round(eledger, 1),
        rules=dict(
            eligible="E train-split instances (parent in E_split train); U > n; earliest attempt that is a proof or "
                     ">= 300 CPU-s cpu_timeout; attempt > 1 flagged retry_selected; ids live in the E drain snapshot "
                     "excluded; residuals: band 1-2/3-4/5-6 (U-n <= 6), n <= 8; wholes: tiny tier",
            selection=f"seed {SEED}; wholes: seeded shuffle, first 6 with distinct parents; residuals: per band seeded "
                      "shuffle, 4 rounds over bands 1-2,3-4,5-6 (interleaved), each pick prefers the round's status "
                      "(solved, unresolved, solved, unresolved) with an unused parent (one per parent across the whole "
                      "sample first), then any unused parent, then a reused parent (spill, disclosed)",
            order="tiny wholes first (selection order), then residuals interleaved by band",
            arms=dict(arm1="target_pulse.exact_search(S, goals, limit, cap=U-1, order=True, join=4, bound=True) "
                           "[memo=True default; = pulse_slack join4_bound control]",
                      arm2="bidir_pulse.bidir_exact(S, goals, limit, cap=U-1, arm='bridge', bridge=2)",
                      arm3="helper_pulse._Search(Query(S,T,T,limit), bound=pulse_bounds.make_bound('subsets')) "
                           "iterative budgets 0..U-n-1 (pulse_scale.search loop + bound)"),
            proof="L = U: complete exclusion of <= U-1 writes + incumbent replay (check_program) on the original "
                  "puzzle; or relaxed optimum w < U with physical schedule of length w replayed on the original puzzle",
            feasibility=f"arm needs reverse enumeration (arm1: U-1 > join {JOIN}; arm2: U-1 > 1 + bridge {BRIDGE}) and "
                        f"estimated first-layer reverse recipes sum_v(v//2 + (limit-v) + limit//v + 2 sqrt v) > "
                        f"{RECIPE_CAP} -> unsupported (feasibility barrier), skipped, never a miss; runtime guard on "
                        "target_pulse.all_recipes raises before allocation",
            budget=f"{CAP} CPU-s per (arm, case) incl. setup/verification (process rusage); search cap {SEARCH_CAP}; "
                   f"checkpoints {list(CHECKPOINTS)}; stop early on proof; counted against {E_TOTAL} minus E ledger",
            cores="arm1 core 1, arm2 core 2, arm3 core 3; taskset, 1 thread, PYTHONHASHSEED=0, prlimit --as 2.5 GiB",
            deadlines="no admission after 15:40 UTC; hard stop 16:00 UTC"),
        eligible_counts=dict(W=len(elig_W), R={b: len([c for c in elig_R if c["band"] == b]) for b in bands},
                             R_solved={b: len([c for c in elig_R if c["band"] == b and c["baseline"]["proved"]]) for b in bands},
                             excluded=dict(excl)),
        parent_spill=spill,
        code_sha256={f: sha_file(ROOT / f) for f in CODE},
        arm_code_sha256={arm: {f: sha_file(ROOT / f) for f in fs} for arm, fs in ARM_CODE.items()},
        cases=cases,
        ids=[c["id"] for c in cases])
    par = FR / "X_parity.json"
    if par.exists():
        out["parity"] = json.load(open(par))
    with open(MANIFEST, "w") as f:
        json.dump(out, f, indent=1)
        f.write("\n")
    for c in cases:
        print(c["order"], c["id"], c["band"], "n", c["n"], "U", c["U"], "solved", c["baseline"]["proved"],
              "retry" if c["baseline"]["retry_selected"] else "", {k: v["supported"] for k, v in c["support"].items()})


# ------------------------------------------------------------------------------------------- arms
def guard_recipes(lim):
    """Patch target_pulse.all_recipes with an estimate-first guard (complete when it returns)."""
    import santa.target_pulse as tp
    orig = tp.__dict__.get("_x_orig_all_recipes") or tp.all_recipes
    tp._x_orig_all_recipes = orig

    def guarded(v, limit):
        if lim is not None:
            lim.check()
        n = recipe_count(v, limit)
        if n > RECIPE_CAP:
            raise FeasibilityBarrier(f"all_recipes({v}, {limit}) ~ {n} recipes > {RECIPE_CAP}")
        return orig(v, limit)
    tp.all_recipes = guarded


def run_arm(arm, starts, goals, limit, cap_writes, lim, state):
    """Returns dict(status found|infeasible|interrupted|unsupported, writes, recipes, stats)."""
    from santa.pulse_types import BudgetExceeded, Query
    S = frozenset(starts)
    need = frozenset(goals) - S
    n = len(need)
    state["L"] = n          # trivial certified bound in writes
    guard_recipes(lim)
    try:
        if arm == "arm1":
            import santa.target_pulse as tp
            from santa.helper_pulse import decide as _decide
            from santa.pulse_types import INFEASIBLE

            def decide_obs(q, k, limits=None, **kw):
                d = _decide(q, k, limits, **kw)
                if q.goals == need and d.status == INFEASIBLE:   # root join: budgets <= n+k excluded
                    state["L"] = max(state["L"], n + k + 1)
                    state["L_cpu"] = lim.cpu() if hasattr(lim, "cpu") else None
                return d
            tp.decide = decide_obs
            w, recs, st = tp.exact_search(S, need, limit, cap_writes, order=True, join=JOIN, bound=True,
                                          limits=lim)
        elif arm == "arm2":
            from santa.bidir_pulse import bidir_exact
            w, recs, st = bidir_exact(S, need, limit, cap_writes, arm="bridge", bridge=BRIDGE, limits=lim)
        else:
            from santa.arithmetic import close
            from santa.helper_pulse import _Found, _Search
            from santa.pulse_bounds import make_bound
            q = Query(S, frozenset(goals), frozenset(goals), limit)
            s = _Search(q, lim, make_bound("subsets"), {}, True)
            k = cap_writes - q.n_writes
            try:
                A, pre = close(q.starts, q.free, q.limit)
                for b in range(0, k + 1):
                    s.visit(A, b)
                    state["L"] = q.n_writes + b + 1
                    state["L_cpu"] = lim.cpu() if hasattr(lim, "cpu") else None
                    state.setdefault("depths", []).append(dict(budget=b, cpu_s=round(lim.cpu(), 3) if hasattr(lim, "cpu") else None,
                                                               nodes=s.stats["nodes"]))
                w, recs = None, ()
            except _Found as f:
                recs = tuple(pre) + tuple(f.recipes)
                w = q.n_writes + sum(1 for r in recs if r.result not in q.free)
            st = dict(s.stats)
        if w is None:
            state["L"] = cap_writes + 1
            return dict(status="infeasible", writes=None, recipes=(), stats=dict(st))
        state["L"] = w            # every arm returns the minimum (iterative budgets / horizon certificate)
        return dict(status="found", writes=w, recipes=tuple(recs), stats=dict(st))
    except BudgetExceeded as e:
        return dict(status="interrupted", stop=str(e), writes=None, recipes=(), stats={})
    except FeasibilityBarrier as e:
        return dict(status="unsupported", stop="feasibility_barrier: " + str(e), writes=None, recipes=(), stats={})
    except RuntimeError as e:
        if "undecided" in str(e):            # bidir U2 interrupted inside the exact engine: never a miss
            return dict(status="interrupted", stop="cpu_timeout (U2 undecided)", writes=None, recipes=(), stats={})
        raise
    except MemoryError:
        return dict(status="interrupted", stop="memory", writes=None, recipes=(), stats={})


# ------------------------------------------------------------------------------------------- one
def cmd_one(a):
    import pulse_scale as ps
    import e_frontier as ef
    from santa.verify import check_program
    man = json.load(open(MANIFEST)) if a.case is None else None
    case = next(c for c in man["cases"] if c["id"] == a.id) if man else json.loads(a.case)
    if man is None:
        from santa.io import Puzzle
        p = q = Puzzle(id=case["id"], starting_values=tuple(case["starts"]), targets=tuple(case["targets"]),
                       value_limit=case["limit"], registers=case.get("registers", 8))
        prog, prefix, s2a = [tuple(i) for i in case["incumbent"]], [], None
    else:
        p, q, prog, prefix, s2a = ef.instance(a.id)
    cps = []

    class Lim(ps.CpuLimits):
        pass
    state = {}

    def snap(cp, c):
        cps.append(dict(checkpoint_s=cp, cpu_s=round(c, 3), L=state.get("L"), L_cpu_s=state.get("L_cpu")))
    lim = Lim(SEARCH_CAP, CHECKPOINTS, rss_cap=int(2.3 * (1 << 30)), on_checkpoint=snap)
    lim.cpu0 = 0.0             # process CPU from process start: setup counts
    U = check_program(q, prog)
    full_inc = prefix + (ef.to_actual(prog, s2a) if s2a else prog)
    tot_inc = check_program(p, full_inc)
    assert tot_inc == len(prefix) + U
    if man:
        assert ef.puzzle_hash(q) == case["search_puzzle_hash"] and U == case["U"]
    need = frozenset(q.targets) - frozenset(q.starting_values)
    ok, est = support(a.arm, need, q.value_limit, U - 1)
    t_search = lim.cpu()
    if not ok:
        res = dict(status="unsupported", stop="feasibility_barrier (static estimate)", writes=None, recipes=(), stats={})
    else:
        res = run_arm(a.arm, q.starting_values, q.targets, q.value_limit, U - 1, lim, state)
    cpu_search = lim.cpu()
    out = dict(id=case["id"], arm=a.arm, n=len(need), U_in=U, cap_writes=U - 1, status=res["status"],
               stop=res.get("stop"), setup_cpu_s=round(t_search, 3), estimate=est)
    L, Uv, proved, kind, new_full = state.get("L", len(need)), U, False, None, None
    if res["status"] == "infeasible":
        L = U
        proved = True                           # incumbent replayed above on the original puzzle
        kind = "certified_existing_incumbent"
    elif res["status"] == "found":
        w = res["writes"]
        L = w
        sched = ps.schedule_witness(q, res["recipes"])
        lens = {k: v["len"] for k, v in sched.items() if v["ok"]}
        out["witness"] = dict(relaxed_writes=w, recipes=len(res["recipes"]),
                              sched={k: {kk: vv for kk, vv in v.items() if kk != "program"} for k, v in sched.items()})
        if lens:
            best = min(lens, key=lambda x: (lens[x], x))
            suf = [tuple(i) for i in sched[best]["program"]]
            full = prefix + (ef.to_actual(suf, s2a) if s2a else suf)
            tot = check_program(p, full)          # independent replay on the original puzzle
            phys = tot - len(prefix)
            out["witness"]["physical"] = phys
            if phys < U:
                Uv = phys
                new_full = [list(i) for i in full]
            if phys == w:
                proved, kind = True, "newly_shorter_proven"
        if w > U:
            out["discrepancy"] = f"arm returned w={w} > cap {U - 1}"
    elif res["status"] in ("interrupted", "unsupported"):
        L = state.get("L", len(need)) if res["status"] == "interrupted" else None
    if L is not None and L > Uv:
        out["discrepancy"] = f"L={L} > U={Uv}"
    out.update(L=L, U=Uv, proved=proved, kind=kind, cpu_search_s=round(cpu_search - t_search, 3),
               cpu_to_L_s=state.get("L_cpu"), checkpoints=cps, depths=state.get("depths"),
               stats={k: v for k, v in res.get("stats", {}).items() if isinstance(v, (int, float, str))},
               peak_rss_mb=round(max(lim.peak_rss, ps.rss_bytes()) / 2**20, 1), new_program_full=new_full,
               process_cpu_s=round(time.process_time(), 3))
    if a.out:
        with open(a.out, "x") as f:
            f.write(json.dumps(out) + "\n")
    else:
        print(json.dumps(out))


# ------------------------------------------------------------------------------------------- run (per core)
def ledger_total():
    e = sum(float(json.loads(l).get("cpu_s") or 0) for l in open(EFR / "E_ledger.jsonl"))
    x = sum(float(json.loads(l).get("cpu_s") or 0) for l in open(LEDGER)) if LEDGER.exists() else 0.0
    return e, x


def mem_available():
    for line in open("/proc/meminfo"):
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) * 1024
    return 0


def cmd_run(a):
    man = json.load(open(MANIFEST))
    RUNS.mkdir(exist_ok=True)
    stop_reason = None
    for c in man["cases"]:
        iid = c["id"]
        out = RUNS / f"{iid}.{a.arm}.json"
        if out.exists():
            continue
        t = now()
        if t > ADMIT_UNTIL:
            stop_reason = "admission cutoff 15:40"
            break
        if t + dt.timedelta(seconds=CAP + 30) > HARD_STOP:
            stop_reason = "cannot fit before hard stop"
            break
        e, x = ledger_total()
        if E_TOTAL - e - x < 3 * CAP:
            stop_reason = f"budget: remaining {E_TOTAL - e - x:.0f}"
            break
        while mem_available() < (4 << 30):
            time.sleep(5)
        if not c["support"][a.arm]["supported"]:
            # static feasibility barrier: no search process; recorded, never a miss
            rec = dict(id=iid, arm=a.arm, status="unsupported", stop="unsupported (feasibility barrier)",
                       estimate=c["support"][a.arm]["estimate"], L=None, U=c["U"], proved=False, cpu_s=0.0,
                       utc=t.isoformat(timespec="seconds"))
            out.write_text(json.dumps(rec) + "\n")
            append(RESULTS, rec)
            append(LEDGER, dict(label=f"skip:{a.arm}:{iid}", cpu_s=0.0, utc=rec["utc"], note="feasibility barrier"))
            continue
        env = dict(os.environ, PYTHONHASHSEED="0", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
                   MKL_NUM_THREADS="1", NUMEXPR_NUM_THREADS="1", PYTHONPATH=str(ROOT / "src"))
        cmd = ["taskset", "-c", str(a.core), "prlimit", "--as=2684354560", "--cpu=330", sys.executable,
               str(Path(__file__)), "one", "--arm", a.arm, "--id", iid, "--out", str(out)]
        t0 = time.monotonic()
        proc = subprocess.Popen(cmd, cwd=ROOT, env=env)
        _, status, ru = os.wait4(proc.pid, 0)
        cpu = ru.ru_utime + ru.ru_stime
        rc = os.waitstatus_to_exitcode(status)
        wall = time.monotonic() - t0
        append(LEDGER, dict(label=f"search:{a.arm}:{iid}", cpu_s=round(cpu, 3), utc=now().isoformat(timespec="seconds"),
                            rc=rc, wall_s=round(wall, 1), maxrss_mb=round(ru.ru_maxrss / 1024, 1), core=a.core,
                            cpu_source="wait4 rusage (taskset+prlimit+python)"))
        if out.exists():
            rec = json.loads(out.read_text())
        else:
            rec = dict(id=iid, arm=a.arm, status="failed", stop=f"process rc={rc}", L=None, U=c["U"], proved=False)
        rec.update(cpu_s=round(cpu, 3), wall_s=round(wall, 1), rc=rc, utc=now().isoformat(timespec="seconds"))
        # correctness checks against E's certified results and the tiny-whole optima
        bl = c["baseline"]
        if rec.get("status") == "found" and bl["proved"] and rec.get("L") is not None and rec["L"] < bl["L"]:
            rec["discrepancy"] = f"relaxed w={rec['L']} below E certified L={bl['L']}"
        if rec.get("proved") and bl["proved"] and rec.get("L") != bl["L"]:
            rec["discrepancy"] = f"proved L={rec['L']} != E certified L={bl['L']}"
        if rec.get("L") is not None and bl["proved"] and rec["L"] > bl["L"]:
            rec["discrepancy"] = f"L={rec['L']} above E certified optimum {bl['L']}"
        append(RESULTS, rec)
        print(iid, a.arm, rec.get("status"), "L", rec.get("L"), "U", rec.get("U"), "proved", rec.get("proved"),
              "cpu", round(cpu, 1), flush=True)
        if rec.get("discrepancy") or rc not in (0,):
            stop_reason = f"correctness/run stop on {iid}: {rec.get('discrepancy') or rec.get('stop')}"
            break
    append(LEDGER, dict(label=f"orchestrator:{a.arm}", cpu_s=round(time.process_time(), 3),
                        utc=now().isoformat(timespec="seconds"), stop=stop_reason))
    print("done", a.arm, stop_reason, flush=True)


# ------------------------------------------------------------------------------------------- parity
def cmd_parity(a):
    """Tiny reference parity (independent BFS, tests/pulse_reference.relaxed_helpers) for each arm adapter,
    on the 5,430-case Appendix-A family (limit 10), plus end-to-end `one` runs on synthetic tiny puzzles."""
    from itertools import combinations
    from pulse_reference import relaxed_helpers
    from santa.pulse_types import Limits, replay_recipes
    LIMIT = 10
    V = range(1, LIMIT + 1)
    cases = [(frozenset(s), frozenset(t)) for size in (1, 2) for s in combinations(V, size) for m in (1, 2, 3)
             for t in combinations([v for v in V if v not in s], m)]
    if a.every > 1:
        cases = cases[::a.every]
    want = {}
    for S, T in cases:
        h = relaxed_helpers(S, T, LIMIT, contract=True)
        want[S, T] = None if h is None else len(T) + h
    rep = {}
    for arm in ARMS:
        bad, t0, agg = [], time.process_time(), Counter()
        for S, T in cases:
            cap = LIMIT - len(S)
            st = {}
            r = run_arm(arm, S, T, LIMIT, cap, Limits(), st)
            w = r["writes"] if r["status"] == "found" else None
            agg.update({k: v for k, v in r.get("stats", {}).items() if isinstance(v, int)})
            if r["status"] not in ("found", "infeasible"):
                bad.append((sorted(S), sorted(T), r["status"]))
                continue
            exp = want[S, T] if (want[S, T] is not None and want[S, T] <= cap) else None
            if w != exp:
                bad.append((sorted(S), sorted(T), w, exp))
            elif w is not None and (not T <= replay_recipes(S, r["recipes"], LIMIT)):
                bad.append((sorted(S), sorted(T), "witness"))
        rep[arm] = dict(cases=len(cases), mismatches=len(bad), first=bad[:5], cpu_s=round(time.process_time() - t0, 2),
                         stats={k: agg[k] for k in ("bound_cuts", "prefix_cuts", "joins", "memo_hits", "bridge_meets",
                                                    "u2_certified_misses", "nodes", "expanded") if k in agg})
        print(arm, rep[arm], flush=True)
    out = dict(reference="tests/pulse_reference.relaxed_helpers (independent BFS, contract=True); limit 10; "
                         "starts 1-2 of 1..10, 1-3 targets; cap = 10 - |S| writes; witnesses replayed",
               every=a.every, utc=now().isoformat(timespec="seconds"), arms=rep,
               code_sha256={f: sha_file(ROOT / f) for f in CODE})
    (FR / "X_parity.json").write_text(json.dumps(out, indent=1) + "\n")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("freeze")
    s = sub.add_parser("parity")
    s.add_argument("--every", type=int, default=1)
    s = sub.add_parser("one")
    s.add_argument("--arm", required=True, choices=ARMS)
    s.add_argument("--id")
    s.add_argument("--case", default=None, help="synthetic tiny case JSON (parity/end-to-end tests only)")
    s.add_argument("--out", default=None)
    s = sub.add_parser("run")
    s.add_argument("--arm", required=True, choices=ARMS)
    s.add_argument("--core", type=int, required=True, choices=(1, 2, 3))
    a = ap.parse_args()
    {"freeze": cmd_freeze, "parity": cmd_parity, "one": cmd_one, "run": cmd_run}[a.cmd](a)


if __name__ == "__main__":
    main()
