"""Night lane J: (A) original R0 + matched randomized restarts vs (B) two-stage lookahead on the identical G menu.
Protocol: docs/plans/night/J_manifest.json (frozen before any outcome on the nine development parents).

Arm B (anytime, CPU timestamps at every completion, construction ceiling CEILING CPU-s from the root pass start):
  stage 1  = the R0 root pass: every plan of GroupGenerator().propose(root, menu_max 8) is completed with the
             unchanged builder rollout (w5_contract.Completion semantics), finished with schedule_squeeze and
             replayed with check_program. Computed once per parent; it is both A's root pass and B's stage 1.
  keep     = the baseline plan and the best distinct nonbaseline plan (min replayed length, then menu index,
             among nonbaseline plans whose successor (state_key, covers) differs from the baseline successor).
  stage 2  = menus regenerated at both actual successors; their plans are evaluated by verified whole-program
             completions, interleaved (alt successor plan i, then baseline successor plan i, i = 0, 1, ...).
  choose   = min replayed length over all eligible verified programs (stage 1 = fallback, stage 2); ties prefer
             stage 1, then menu order. No new completion starts after CEILING; one finishing after it is logged,
             charged and ineligible. B's construction cost T = min(actual, CEILING).
Reuse: completions are cached by state_key with the successor's covers recorded; a cached branch is reused only
when prefix/commits (state_key), covers, action (the plan writes) and continuation (the builder path) match; a
covers mismatch is flagged as a validity issue and recomputed without caches.
Arm A: the same root pass (plain R0, reported separately) plus restarts j = 1, 2, ... (split_beam.construct
seed=j, G3.restart) run until c_R0 + cum >= T; eligible = c_R0 + cum_j <= T (matched prefix).
LNS: value_lns.improve 30 s, seeds 0 and 1, on each arm's chosen program; identical chosen programs share one
LNS run per seed (scored as a tie, charged to both arms).

Usage:
  OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMBA_NUM_THREADS=1 \
    taskset -c 3 python scripts/night_j_two_stage.py --mode eval
  ... --mode test --parents practice_0038 --ceiling 20 --lns 2 --out docs/plans/night/J_test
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

import w5_g3_root as G3  # noqa: E402  (main-guarded)
from santa import w5_contract as W  # noqa: E402
from santa import value_lns  # noqa: E402
from santa.io import load_puzzles  # noqa: E402
from santa.verify import check_program  # noqa: E402
from santa.w5_generate import GroupGenerator  # noqa: E402

EVAL_PARENTS = ["practice_0075", "practice_0158", "practice_0111", "practice_0094", "practice_0046",
                "practice_0059", "practice_0007", "practice_0060", "practice_0012"]
DEBUG_PARENT = "practice_0038"
SEEDS = [0, 1]
CEILING = 360.0
LNS_S = 30.0
MENU_MAX = 8
CAP = 12600.0
RESERVE = 1260.0
LAUNCH_LIMIT = CAP - RESERVE            # 11,340
PARENT_PROJ_MIN = 924.0                 # 840 x 1.1
DEADLINE = dt.datetime(2026, 12, 18, 7, 0, tzinfo=dt.timezone.utc)
REPORT_WALL = 20 * 60                   # wall reserved before the deadline for reporting
MEM_MIN_KB = 4 * 1024 * 1024
NIGHT = ROOT / "docs/plans/night"
MANIFEST = NIGHT / "J_manifest.json"
LEDGER = NIGHT / "J_ledger.jsonl"
EVAL_OUT = NIGHT / "J_eval"
RECORDS = NIGHT / "J_records"
W5_MANIFEST = ROOT / "docs/plans/w5_manifest.json"


# ------------------------------------------------------------------------------------------------ ledger
class Ledger:
    """Every process-CPU second of this process is charged: each entry charges the CPU since the previous one."""

    def __init__(self, path: Path, tag: str):
        self.path, self.tag = path, tag
        self.mark = 0.0
        if not path.exists():
            with open(path, "a") as f:
                f.write(json.dumps({"label": "J budget", "cpu_s": 0.0, "cap_cpu_s": CAP, "reserve_cpu_s": RESERVE,
                                    "launch_limit_cpu_s": LAUNCH_LIMIT, "deadline_utc": DEADLINE.isoformat(),
                                    "opened_utc": now_utc().isoformat(), "basis": "process CPU"}) + "\n")
        atexit.register(self.close)
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))

    def charge(self, label: str, **extra):
        now = time.process_time()
        rec = {"label": f"{self.tag}: {label}", "cpu_s": round(now - self.mark, 3), "utc": now_utc().isoformat(),
               **extra}
        self.mark = now
        with open(self.path, "a") as f:
            f.write(json.dumps(rec) + "\n")
        return rec["cpu_s"]

    def close(self):
        if time.process_time() - self.mark > 0.0005:
            self.charge("process tail (residual CPU to exit)")
        self.mark = time.process_time()


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def ledger_total(path: Path = LEDGER) -> float:
    if not path.exists():
        return 0.0
    return sum(json.loads(l)["cpu_s"] for l in path.read_text().splitlines() if l.strip())


def mem_available_kb() -> int:
    for l in open("/proc/meminfo"):
        if l.startswith("MemAvailable:"):
            return int(l.split()[1])
    return 0


# ------------------------------------------------------------------------------------------------ hashes
def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def loaded_sources() -> dict:
    out = {}
    for m in list(sys.modules.values()):
        f = getattr(m, "__file__", None)
        if not f:
            continue
        p = Path(f).resolve()
        try:
            rel = p.relative_to(ROOT.resolve())
        except ValueError:
            continue
        if p.suffix == ".py":
            out[str(rel)] = file_sha(p)
    out["scripts/night_j_two_stage.py"] = file_sha(Path(__file__).resolve())
    return dict(sorted(out.items()))


def verify_freeze():
    man = json.loads(MANIFEST.read_text())
    want = man["source_hashes"]
    have = loaded_sources()
    bad = {k: (want.get(k), v) for k, v in have.items() if want.get(k) != v}
    stale = {k: "missing or changed" for k in want if k not in have and
             (not (ROOT / k).exists() or file_sha(ROOT / k) != want[k])}
    if bad or stale:
        raise SystemExit(f"frozen hash mismatch; refusing to touch evaluation parents: {bad} {stale}")


# ------------------------------------------------------------------------------------------------ completion
class CovCompletion:
    """w5_contract.Completion with the same rollout (W.builder_step until done, path caching by state_key), plus
    covers recorded for every cached state. A lookup whose covers differ is flagged and recomputed cache-free
    with the unmemoised builder step."""

    def __init__(self):
        self.cache: dict[str, W.State] = {}
        self.covers: dict[str, tuple] = {}
        self.flags: list = []

    def complete(self, state: W.State):
        """Returns (end_state, new_states_rolled_out or None if recomputed cache-free)."""
        path, s = [], state
        while not s.done:
            k = s.state_key
            if k in self.cache:
                if self.covers[k] != s.covers:
                    self.flags.append({"state_key": k, "issue": "covers mismatch on cached state; recomputed"})
                    return self._fresh(state), None
                break
            path.append(s)
            s = W.apply(s, W.builder_step(s))
        end = self.cache.get(s.state_key, s)
        for q in path:
            self.cache[q.state_key] = end
            self.covers[q.state_key] = q.covers
        return end, len(path)

    @staticmethod
    def _fresh(state):
        s = state
        while not s.done:
            s = W.apply(s, W._builder_step(s, W.BUILDER_K, 8, 2, 10, 7.0))
        return s


def succ_key(s: W.State) -> str:
    return W.sha({"state_key": s.state_key, "covers": [list(c) for c in s.covers]})[:24]


# ------------------------------------------------------------------------------------------------ arms
class Search:
    """Root pass (R0) and stage 2 of B, sharing one completion cache, one generator and one finish cache."""

    def __init__(self, p, ceiling: float):
        W._BSTEP.clear()                       # no builder-step memo carried across parents
        self.p, self.ceiling = p, ceiling
        self.gen = GroupGenerator()
        self.comp = CovCompletion()
        self.fin: dict = {}                    # end state_key -> (prog, rec)
        self.t0 = time.process_time()
        self.records: list = []
        self.stopped = None

    def el(self):
        return time.process_time() - self.t0

    def evaluate(self, stage, state, plan, idx, branch):
        """Complete apply(state, plan) and verify; return a record (eligible iff finished within the ceiling)."""
        if self.el() >= self.ceiling:
            rec = {"stage": stage, "branch": branch, "menu_index": idx, "plan": plan.record(),
                   "status": "not_started_ceiling", "eligible": False}
            self.records.append(rec)
            return rec
        c0 = time.process_time()
        rec = {"stage": stage, "branch": branch, "menu_index": idx, "state": state.record(), "plan": plan.record()}
        try:
            W.check_plan(state, plan)
            s1 = W.apply(state, plan)
            rec["successor_key"] = succ_key(s1)
            rec["successor_state_key"] = s1.state_key
            nflags = len(self.comp.flags)
            hit = s1.state_key in self.comp.cache
            end, plen = self.comp.complete(s1)
            rec["covers_flag"] = len(self.comp.flags) > nflags
            rec["rollout_new_states"] = plen
            rec["reused_cached_continuation"] = bool(hit and plen == 0)
            if end.state_key in self.fin and not rec["covers_flag"]:
                prog, frec = self.fin[end.state_key]
                rec["reused_finish"] = True
            else:
                prog, frec = W.finish(self.p, end)
                self.fin[end.state_key] = (prog, frec)
                rec["reused_finish"] = False
            n = check_program(self.p, prog)
            if n != frec["replayed_len"]:
                raise W.ContractError(f"replay {n} != finish {frec['replayed_len']}")
            done = self.el()
            rec.update(status="ok", len=n, committed_writes=frec["committed_writes"],
                       program_sha=W.program_sha(prog), end_state_key=end.state_key,
                       cpu=round(time.process_time() - c0, 4), done_cpu=round(done, 3),
                       eligible=done <= self.ceiling, program=[list(i) for i in prog])
            if not rec["eligible"]:
                rec["status"] = "finished_after_ceiling"
        except Exception as e:  # invalid / incomplete branch: charged, logged, never selectable
            rec.update(status="invalid", error=repr(e)[:300], cpu=round(time.process_time() - c0, 4),
                       done_cpu=round(self.el(), 3), eligible=False)
        self.records.append(rec)
        return rec

    def root_pass(self):
        s0 = W.root_state(self.p)
        self.s0 = s0
        c0 = time.process_time()
        menu = self.gen.propose(s0, {"menu_max": MENU_MAX})
        self.records.append({"stage": 1, "event": "menu", "state": s0.record(), "menu": [m.record() for m in menu],
                             "cpu": round(time.process_time() - c0, 4)})
        self.menu0 = menu
        self.st1 = [self.evaluate(1, s0, pl, i, "root") for i, pl in enumerate(menu)]
        self.c_r0 = self.el()
        elig = [r for r in self.st1 if r["eligible"]]
        # same choice key as G3.r0: (len, not baseline); stable in menu order
        self.r0_best = min(elig, key=lambda r: (r["len"], r["plan"]["kind"] != "baseline")) if elig else None
        return self.r0_best

    def stage2(self):
        base_i = [i for i, pl in enumerate(self.menu0) if pl.kind == "baseline"]
        out = {"baseline_index": base_i[0] if base_i else None, "alt_index": None, "discarded": [],
               "successor_keys": {}}
        if not base_i:
            out["note"] = "no baseline plan in root menu"
            return out
        b = base_i[0]
        bkey = self.st1[b].get("successor_key") if self.st1[b]["status"] == "ok" else None
        cands = [r for i, r in enumerate(self.st1) if i != b and r["eligible"] and r.get("successor_key") != bkey]
        alt = min(cands, key=lambda r: (r["len"], r["menu_index"])) if cands else None
        out["alt_index"] = alt["menu_index"] if alt else None
        out["discarded"] = [{"menu_index": r["menu_index"], "plan_id": r["plan"]["plan_id"], "kind": r["plan"]["kind"],
                             "len": r.get("len"), "status": r["status"], "successor_key": r.get("successor_key")}
                            for i, r in enumerate(self.st1) if i != b and (alt is None or i != alt["menu_index"])]
        branches = [("alt", alt["menu_index"])] if alt else []
        branches.append(("base", b))
        menus = {}
        for name, i in branches:
            if self.el() >= self.ceiling:
                self.records.append({"stage": 2, "event": "menu_not_generated_ceiling", "branch": name})
                continue
            s1 = W.apply(self.s0, self.menu0[i])
            c0 = time.process_time()
            try:
                m1 = self.gen.propose(s1, {"menu_max": MENU_MAX}) if not s1.done else []
                err = None
            except Exception as e:
                m1, err = [], repr(e)[:300]
            self.records.append({"stage": 2, "event": "menu", "branch": name, "first_menu_index": i,
                                 "state": s1.record(), "successor_key": succ_key(s1),
                                 "menu": [m.record() for m in m1], "error": err,
                                 "cpu": round(time.process_time() - c0, 4)})
            out["successor_keys"][name] = succ_key(s1)
            menus[name] = (s1, m1, i)
        L = max((len(m[1]) for m in menus.values()), default=0)
        self.st2 = []
        for j in range(L):
            for name in ("alt", "base"):
                if name in menus and j < len(menus[name][1]):
                    s1, m1, i = menus[name]
                    r = self.evaluate(2, s1, m1[j], j, name)
                    r["first_menu_index"] = i
                    self.st2.append(r)
        return out


def restarts(p, budget: float):
    """Timed restart log (G3.restart, construct seed j = 1, 2, ...) until cumulative CPU >= budget."""
    log, cum, j = [], 0.0, 1
    while cum < budget:
        t0 = time.process_time()
        try:
            n, prog, c = G3.restart(p, j)
            ok, err = True, None
        except Exception as e:
            n, prog, c, ok, err = None, None, time.process_time() - t0, False, repr(e)[:200]
        cum += c
        log.append({"j": j, "construct_seed": j, "len": n, "cpu": round(c, 3), "cum": round(cum, 3), "ok": ok,
                    "err": err, "prog": [list(i) for i in prog] if prog else None})
        j += 1
    return log


def run_lns(p, prog, seed: int, lns_s: float):
    st: dict = {}
    w0, c0 = time.time(), time.process_time()
    out = value_lns.improve(p, [tuple(i) for i in prog], time_limit=lns_s, seed=seed, stats=st)
    cpu, wall = time.process_time() - c0, time.time() - w0
    n = check_program(p, out)
    flags = []
    if abs(cpu - lns_s) > 0.1 * lns_s:
        flags.append(f"cpu {cpu:.2f} vs limit {lns_s}")
    if wall > 0 and abs(cpu - wall) > 0.1 * wall:
        flags.append(f"cpu {cpu:.2f} vs wall {wall:.2f}")
    stats = {k: v for k, v in st.items() if isinstance(v, (int, float, str))}
    return [list(i) for i in out], n, round(cpu, 3), round(wall, 3), flags, stats


def append_new(path: Path, recs):
    with open(path, "a") as f:
        for r in recs:
            f.write(json.dumps(r) + "\n")


# ------------------------------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["eval", "test"], default="eval")
    ap.add_argument("--parents", nargs="*")
    ap.add_argument("--ceiling", type=float, default=CEILING)
    ap.add_argument("--lns", type=float, default=LNS_S)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()

    if a.mode == "eval":
        if a.parents or a.out or a.ceiling != CEILING or a.lns != LNS_S:
            raise SystemExit("eval mode takes the frozen settings only")
        parents, out, rec_dir = EVAL_PARENTS, EVAL_OUT, RECORDS
    else:
        parents, out = a.parents, a.out
        if parents != [DEBUG_PARENT] or out is None:
            raise SystemExit("test mode: debug parent practice_0038 only, explicit --out")
        if out.resolve() in (EVAL_OUT.resolve(), RECORDS.resolve()):
            raise SystemExit("test output must not go to the evaluation directories")
        rec_dir = out / "records"
    out.mkdir(parents=True, exist_ok=True)
    rec_dir.mkdir(parents=True, exist_ok=True)
    L = Ledger(LEDGER, f"{a.mode} pid{os.getpid()}")

    w5 = json.loads(W5_MANIFEST.read_text())
    inc = w5["parents"]["incumbent"]["per_parent"]
    want = set(parents) | {DEBUG_PARENT}
    P = {x.id: x for x in load_puzzles(ROOT / "data/practice_puzzles.csv") if x.id in want}

    # warm-up on the debug parent (imports, generator, builder, allocator, check_program, numba LNS kernels)
    p38 = P[DEBUG_PARENT]
    G3.r0(p38)
    G3.restart(p38, 1)
    value_lns.improve(p38, [tuple(i) for i in G3.restart(p38, None)[1]], time_limit=2.0, seed=0)
    L.charge("setup: imports + warm-up on practice_0038 (G3.r0, restart, value_lns 2 s)")
    if a.mode == "eval":
        verify_freeze()
        L.charge("freeze hash verification")
    else:
        # identity check: the mirrored root pass reproduces G3.r0 exactly on the debug parent
        (best, rows, _c) = G3.r0(p38)
        S = Search(p38, 1e9)
        S.root_pass()
        mine = [(r["len"], r["plan"]["kind"], r["plan"]["plan_id"], r["program_sha"]) for r in S.st1]
        ref = [(r[0], r[1], r[2], G3.sha(r[3])) for r in rows]
        ok = mine == ref and S.r0_best["program_sha"] == G3.sha(best[3])
        (out / "identity_check.json").write_text(json.dumps({"ok": ok, "mine": mine, "g3": ref}, indent=1) + "\n")
        L.charge("test: root-pass identity check vs G3.r0 on practice_0038", identical=ok)
        if not ok:
            raise SystemExit("root pass does not reproduce G3.r0")

    rows_f, prog_f = out / "rows.jsonl", out / "programs.jsonl"
    done = set()
    if rows_f.exists():
        done = {json.loads(l)["parent"] for l in rows_f.read_text().splitlines() if l.strip()}
    started = set()
    stops_f = out / "events.jsonl"
    if stops_f.exists():
        started = {json.loads(l).get("parent") for l in stops_f.read_text().splitlines()
                   if l.strip() and json.loads(l).get("event") == "parent_start"}
    parent_cpu: list = []
    for k, pid in enumerate(parents):
        if pid in done:
            continue
        if pid in started:
            missing = [x for x in parents[k:] if x not in done]
            append_new(stops_f, [{"event": "stop", "reason": f"{pid} started earlier without a row (no reruns)",
                                  "missing": missing, "utc": now_utc().isoformat()}])
            L.charge(f"STOP: {pid} was started earlier but has no row; no reruns")
            break
        proj = max(PARENT_PROJ_MIN, 1.15 * max(parent_cpu, default=0.0))
        tot = ledger_total()
        rem_wall = (DEADLINE - now_utc()).total_seconds() - REPORT_WALL
        mem = mem_available_kb()
        reason = None
        if a.mode == "eval" and tot + proj > LAUNCH_LIMIT:
            reason = f"ledger {tot:.1f} + projected {proj:.1f} > {LAUNCH_LIMIT}"
        elif a.mode == "eval" and proj * 1.05 > rem_wall:
            reason = f"projected wall {proj * 1.05:.0f}s > remaining {rem_wall:.0f}s before deadline - report reserve"
        elif mem < MEM_MIN_KB:
            reason = f"MemAvailable {mem} kB < 4 GiB (pause; coordinator notified)"
        if reason:
            missing = [x for x in parents[k:] if x not in done]
            append_new(stops_f, [{"event": "stop", "before": pid, "reason": reason, "missing": missing,
                                  "utc": now_utc().isoformat()}])
            L.charge(f"STOP before {pid}: {reason}")
            print(f"STOP before {pid}: {reason}; missing {missing}", flush=True)
            break
        append_new(stops_f, [{"event": "parent_start", "parent": pid, "ledger": round(tot, 1), "proj": proj,
                              "mem_kb": mem, "utc": now_utc().isoformat()}])
        p = P[pid]
        c_par = time.process_time()
        print(f"parent {k} {pid} start {now_utc().isoformat()}", flush=True)

        # ---- construction: root pass (R0 = B stage 1), B stage 2
        S = Search(p, a.ceiling)
        r0b = S.root_pass()
        s2info = S.stage2() if S.el() < a.ceiling else {"note": "root pass reached the ceiling; no stage 2"}
        if not hasattr(S, "st2"):
            S.st2 = []
        b_actual = S.el()
        T = min(b_actual, a.ceiling)
        c_r0 = min(S.c_r0, a.ceiling)
        L.charge(f"{pid}: B construction (root pass = R0, then stage 2)", b_actual=round(b_actual, 3),
                 r0_cpu=round(S.c_r0, 3))
        elig_b = [r for r in S.st1 + S.st2 if r["eligible"]]
        b_best = min(elig_b, key=lambda r: (r["len"], r["stage"], S.records.index(r))) if elig_b else None
        best1 = min((r for r in S.st1 if r["eligible"]), key=lambda r: (r["len"], r["menu_index"]), default=None)

        # ---- arm A: R0 + restarts with c_R0 + cum <= T
        log = restarts(p, max(0.0, T - c_r0))
        L.charge(f"{pid}: A restarts to matched T={T:.2f} (after R0 {c_r0:.2f})", n_restarts=len(log))
        elig_a = [e for e in log if e["ok"] and c_r0 + e["cum"] <= T]
        a_cands = ([("R0", r0b["len"], 0, r0b["program"])] if r0b else []) + \
                  [("restart", e["len"], e["j"], e["prog"]) for e in elig_a]
        a_best = min(a_cands, key=lambda x: (x[1], x[0] != "R0", x[2])) if a_cands else None

        # ---- replay chosen programs
        issues = list(S.comp.flags)
        arms = {}
        for arm, prog, n in (("A", a_best[3] if a_best else None, a_best[1] if a_best else None),
                             ("B", b_best["program"] if b_best else None, b_best["len"] if b_best else None)):
            if prog is None:
                arms[arm] = None
                issues.append({"arm": arm, "issue": "no eligible program; frozen incumbent fallback"})
                continue
            n2 = check_program(p, prog)
            if n2 != n:
                issues.append({"arm": arm, "issue": f"replay {n2} != {n}"})
            arms[arm] = prog
        L.charge(f"{pid}: replay chosen programs")

        # ---- LNS: both arms, seeds 0 and 1; arm order alternates by parent index
        order = ["A", "B"] if k % 2 == 0 else ["B", "A"]
        same = arms.get("A") is not None and arms.get("A") == arms.get("B")
        lns = {}
        for s in SEEDS:
            for arm in order:
                prog = arms.get(arm)
                if prog is None:
                    lns[(arm, s)] = {"valid": False, "post_len": inc[pid]["len"], "fallback": "frozen incumbent"}
                    continue
                if same and arm == order[1]:
                    lns[(arm, s)] = {**lns[(order[0], s)], "shared_with": order[0]}
                    continue
                try:
                    post, n_post, cpu, wall, flags, st = run_lns(p, prog, s, a.lns)
                    lns[(arm, s)] = {"valid": True, "post_len": n_post, "post_sha": W.program_sha(post),
                                     "lns_cpu": cpu, "lns_wall": wall, "lns_flags": flags, "lns_stats": st}
                    append_new(prog_f, [{"parent": pid, "arm": arm, "seed": s, "stage": "post_lns", "len": n_post,
                                         "sha256": W.program_sha(post), "program": post}])
                except Exception as e:
                    lns[(arm, s)] = {"valid": False, "post_len": inc[pid]["len"], "error": repr(e)[:300]}
                    issues.append({"arm": arm, "seed": s, "issue": f"LNS failed: {e!r}"[:300]})
                L.charge(f"{pid}: {arm} value_lns.improve {a.lns}s seed {s}")

        for arm in ("A", "B"):
            if arms.get(arm) is not None:
                append_new(prog_f, [{"parent": pid, "arm": arm, "stage": "pre_lns", "len": check_program(p, arms[arm]),
                                     "sha256": W.program_sha(arms[arm]), "program": arms[arm]}])
        if r0b:
            append_new(prog_f, [{"parent": pid, "arm": "plain_R0", "stage": "pre_lns", "len": r0b["len"],
                                 "sha256": r0b["program_sha"], "program": r0b["program"]}])

        # ---- records for future teacher training (never fed to any lane)
        append_new(rec_dir / f"{pid}.jsonl", [{"parent": pid, **r} for r in S.records])

        mean = lambda arm: sum(lns[(arm, s)]["post_len"] for s in SEEDS) / len(SEEDS)  # noqa: E731
        genuine = bool(b_best and b_best["stage"] == 2 and b_best["plan"]["kind"] != "baseline")
        row = {"parent": pid, "index": k, "incumbent": inc[pid]["len"], "ceiling": a.ceiling, "lns_s": a.lns,
               "plain_R0": {"len": r0b["len"] if r0b else None, "kind": r0b["plan"]["kind"] if r0b else None,
                            "plan_id": r0b["plan"]["plan_id"] if r0b else None,
                            "sha256": r0b["program_sha"] if r0b else None, "cpu": round(S.c_r0, 3),
                            "menu": [(r["menu_index"], r["plan"]["kind"], r.get("len"), r["status"]) for r in S.st1]},
               "B": {"construction_cpu_actual": round(b_actual, 3), "T": round(T, 3),
                     "pre_len": b_best["len"] if b_best else None,
                     "chosen_stage": b_best["stage"] if b_best else None,
                     "chosen_branch": b_best["branch"] if b_best else None,
                     "chosen_kind": b_best["plan"]["kind"] if b_best else None,
                     "chosen_sha256": b_best["program_sha"] if b_best else None,
                     "genuine_second_choice": genuine,
                     "best_stage1_len": best1["len"] if best1 else None,
                     "stage2_eval": len(S.st2),
                     "stage2_status": {st: sum(1 for r in S.st2 if r["status"] == st) for st in
                                       {r["status"] for r in S.st2}},
                     "stage2_reused_continuations": sum(1 for r in S.st2 if r.get("reused_cached_continuation")),
                     "stage2_lens": [(r["branch"], r["menu_index"], r["plan"]["kind"], r.get("len"), r["status"])
                                     for r in S.st2],
                     "distinct_successor_keys": sorted({r["successor_key"] for r in S.st1 + S.st2
                                                        if r.get("successor_key")}),
                     "stage2_info": s2info},
               "A": {"construction_cpu": round(c_r0 + (log[-1]["cum"] if log else 0.0), 3),
                     "r0_cpu": round(c_r0, 3), "pre_len": a_best[1] if a_best else None,
                     "chosen": (a_best[0], a_best[2]) if a_best else None,
                     "chosen_sha256": W.program_sha(a_best[3]) if a_best else None,
                     "restarts_run": len(log), "restarts_eligible": len(elig_a),
                     "log": [{kk: v for kk, v in e.items() if kk != "prog"} for e in log]},
               "same_chosen_program": same,
               "lns": {f"{arm}_s{s}": v for (arm, s), v in lns.items()},
               "A_post_mean": mean("A"), "B_post_mean": mean("B"),
               "save_pre": (a_best[1] - b_best["len"]) if (a_best and b_best) else None,
               "save_post_mean": mean("A") - mean("B"),
               "issues": issues, "valid": not issues,
               "parent_cpu": round(time.process_time() - c_par, 3), "end_utc": now_utc().isoformat()}
        append_new(rows_f, [row])
        L.charge(f"{pid}: bookkeeping", save_post_mean=row["save_post_mean"], valid=row["valid"])
        parent_cpu.append(time.process_time() - c_par)
        print(json.dumps({x: row[x] for x in ("parent", "save_pre", "save_post_mean", "valid", "parent_cpu")}),
              flush=True)
    else:
        append_new(stops_f, [{"event": "complete", "utc": now_utc().isoformat()}])
    if a.mode == "test":
        (out / "loaded_sources.json").write_text(json.dumps(loaded_sources(), indent=1) + "\n")


if __name__ == "__main__":
    main()
