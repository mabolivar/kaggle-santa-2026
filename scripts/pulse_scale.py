"""Night lane P: whole-puzzle exact Pulse scaling (owner comments 7827850170 and 7828480577).

One continuous iterative-deepening search per puzzle with the unchanged exact relaxed helper oracle
(santa.helper_pulse._Search, the same loop as helper_pulse.decide without the restricted branch), helper
ceiling k = U - n - 1, process-CPU checkpoints 5/30/120/600 s, RSS guard 5 GiB, no node limit.

Subcommands
  incumbents  rebuild the verified builder incumbents (split_beam.construct K=128 -> rank_schedule.schedule_squeeze
              -> verify.check_program) and match the frozen w5 program_sha; writes a new file (mode "x").
  one         one puzzle, one process: re-verify the incumbent sha, search, replay any witness, write rows.
  run         sequential orchestrator: gates (ledger budget, MemAvailable, wall deadline, started marker),
              launches `one` as a child pinned by the caller's taskset, appends the ledger line.

Never opens data/puzzles.csv or any submission file; only data/practice_puzzles.csv.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import resource
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa.arithmetic import close  # noqa: E402
from santa.helper_pulse import _Found, _Search  # noqa: E402
from santa.io import Puzzle, load_puzzles  # noqa: E402
from santa.pulse_types import BudgetExceeded, Limits, Query  # noqa: E402
from santa.verify import check_program  # noqa: E402

PRACTICE = ROOT / "data/practice_puzzles.csv"
NIGHT = ROOT / "docs/plans/night"
CHECKPOINTS = (5.0, 30.0, 120.0, 600.0)
CPU_CAP = 600.0
RSS_CAP = 5 << 30           # 5 GiB RSS guard (polled)
AS_CAP = 7 << 30            # address-space backstop (MemoryError -> memory stop)
PAGE = os.sysconf("SC_PAGE_SIZE")


def program_sha(prog) -> str:
    from santa.w5_contract import program_sha as _ps
    return _ps(prog)


def rss_bytes() -> int:
    with open("/proc/self/statm") as f:
        return int(f.read().split()[1]) * PAGE


def mem_available() -> int:
    for line in open("/proc/meminfo"):
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) * 1024
    return 0


def load_practice(ids):
    want = set(ids)
    P = {p.id: p for p in load_puzzles(PRACTICE) if p.id in want}
    missing = want - P.keys()
    if missing:
        raise SystemExit(f"missing practice ids {sorted(missing)}")
    return P


# ----------------------------------------------------------------------------------------------- CPU limits
class CpuLimits(Limits):
    """Limits with a process-CPU cap, checkpoint snapshots and an RSS guard, polled from tick()."""

    def __init__(self, cpu_cap=CPU_CAP, checkpoints=CHECKPOINTS, rss_cap=RSS_CAP, on_checkpoint=None,
                 poll_every=64):
        super().__init__()
        self.cpu0 = time.process_time()
        self.wall0 = time.monotonic()
        self.cpu_cap = cpu_cap
        self.cps = list(checkpoints)
        self.next_cp = 0
        self.rss_cap = rss_cap
        self.on_checkpoint = on_checkpoint
        self.poll_every = poll_every
        self.polls = 0
        self.peak_rss = 0

    def cpu(self):
        return time.process_time() - self.cpu0

    def wall(self):
        return time.monotonic() - self.wall0

    def tick(self, n: int = 1) -> None:
        before = self.nodes
        self.nodes += n
        if self.nodes > self.max_nodes:
            raise BudgetExceeded("nodes")
        if before // self.poll_every != self.nodes // self.poll_every:
            self.poll()

    def check(self) -> None:
        self.poll()

    def poll(self) -> None:
        self.polls += 1
        c = self.cpu()
        while self.next_cp < len(self.cps) and c >= self.cps[self.next_cp]:
            cp = self.cps[self.next_cp]
            self.next_cp += 1
            if self.on_checkpoint:
                self.on_checkpoint(cp, c)
        if c >= self.cpu_cap:
            raise BudgetExceeded("cpu_timeout")
        if self.polls % 8 == 0:
            r = rss_bytes()
            self.peak_rss = max(self.peak_rss, r)
            if r > self.rss_cap:
                raise BudgetExceeded("memory")


# ----------------------------------------------------------------------------------------------- search
def search(q: Query, k: int, lim: CpuLimits, depth_cb=None, on_search=None):
    """helper_pulse.decide's unrestricted loop with per-budget hooks. Returns dict(status, exhausted,
    recipes, helpers, stop, stats). status: found | infeasible | interrupted."""
    s = _Search(q, lim, None, {}, True)
    if on_search:
        on_search(s)
    exhausted = -1
    out = dict(stats=s.stats, search=s)
    try:
        A, pre = close(q.starts, q.free, q.limit)
        for b in range(0, k + 1):
            s.visit(A, b)
            exhausted = b
            if depth_cb:
                depth_cb(b)
        out.update(status="infeasible", exhausted=exhausted, recipes=(), helpers=None, stop="exhausted")
    except _Found as f:
        recs = tuple(pre) + tuple(f.recipes)
        h = sum(1 for r in recs if r.result not in q.free)
        out.update(status="found", exhausted=exhausted, recipes=recs, helpers=h, stop="relaxed_optimum")
    except BudgetExceeded as e:
        out.update(status="interrupted", exhausted=exhausted, recipes=(), helpers=None, stop=str(e))
    except MemoryError:
        s.cache.clear()
        out.update(status="interrupted", exhausted=exhausted, recipes=(), helpers=None, stop="memory")
    return out


def schedule_witness(p: Puzzle, recipes):
    """Both allocators on the relaxed witness; every result replayed with check_program."""
    from santa.rank_schedule import schedule_squeeze
    from santa.virtual_registers import squeeze
    defs = {r.result: (r.op, r.left, r.right) for r in recipes}
    pos = {r.result: i for i, r in enumerate(recipes)}
    res = {}
    for name, fn in (("virtual_registers.squeeze", lambda: squeeze(p, defs, pos)),
                     ("rank_schedule.schedule_squeeze", lambda: schedule_squeeze(p, defs, pos, {}))):
        try:
            prog = fn()
        except Exception as e:  # noqa: BLE001 - recorded as a schedule failure
            res[name] = dict(ok=False, error=repr(e)[:200])
            continue
        if prog is None:
            res[name] = dict(ok=False, error="no program")
            continue
        prog = [tuple(i) for i in prog]
        try:
            n = check_program(p, prog)
        except Exception as e:  # noqa: BLE001
            res[name] = dict(ok=False, error="replay: " + repr(e)[:200])
            continue
        res[name] = dict(ok=True, len=n, sha=program_sha(prog), program=[list(i) for i in prog])
    return res


def run_one(p: Puzzle, inc_prog, inc_sha, cpu_cap=CPU_CAP, checkpoints=CHECKPOINTS, rss_cap=RSS_CAP,
            kmax=None):
    """Returns (rows, final, witnesses). rows: one per checkpoint; final: summary."""
    U = check_program(p, inc_prog)
    sha = program_sha(inc_prog)
    if inc_sha is not None and sha != inc_sha:
        raise RuntimeError(f"{p.id}: incumbent sha {sha} != frozen {inc_sha}")
    starts = frozenset(p.starting_values)
    T = frozenset(p.targets)
    q = Query(starts, T, T, p.value_limit)
    n = q.n_writes
    k = U - n - 1 if kmax is None else kmax
    base = dict(id=p.id, n=n, U_in=U, gap_in=U - n, kmax=k,
                ceiling12=(n + 13) if U - n > 13 else None)
    rows, depths = [], []
    state = dict(exhausted=-1)

    def L_now():
        return n + state["exhausted"] + 1

    def snap(cp, c):
        s = state.get("search")
        rows.append(dict(base, kind="checkpoint", checkpoint_s=cp, cpu_s=round(c, 3),
                         wall_s=round(lim.wall(), 3), ticks=lim.nodes,
                         nodes=s.stats["nodes"] if s else None,
                         closures=s.stats["closures"] if s else None,
                         exhausted=state["exhausted"], L=L_now(), U=U, gap=U - L_now(),
                         rss_mb=round(rss_bytes() / 2**20, 1), status="running"))

    if k < 0:
        final = dict(base, kind="final", status="incumbent_at_mandatory", stop="trivial", exhausted=-1, L=n,
                     U=U, gap=U - n, proved=(U == n), cpu_s=0.0, depths=[], witness=None)
        return rows, final, {}

    lim = CpuLimits(cpu_cap, checkpoints, rss_cap, on_checkpoint=snap)

    def on_depth(b):
        state["exhausted"] = b
        s = state["search"]
        depths.append(dict(budget=b, cpu_s=round(lim.cpu(), 3), wall_s=round(lim.wall(), 3),
                           ticks=lim.nodes, nodes=s.stats["nodes"], rss_mb=round(rss_bytes() / 2**20, 1)))

    res = search(q, k, lim, on_depth, on_search=lambda s_: state.__setitem__("search", s_))
    cpu_search = lim.cpu()
    wall_search = lim.wall()
    state.pop("search", None)
    res.pop("search", None)
    ex = res["exhausted"]
    L = n + ex + 1
    witness, wits = None, {}
    bestU = U
    stop = res["stop"]
    if res["status"] == "found":
        h = res["helpers"]
        if ex == h - 1:
            L = n + h                # relaxed optimum: budgets < h all excluded
        sched = schedule_witness(p, res["recipes"])
        lens = {k2: v["len"] for k2, v in sched.items() if v["ok"]}
        witness = dict(helpers=h, relaxed_len=n + h, recipes=len(res["recipes"]),
                       sched={k2: {kk: vv for kk, vv in v.items() if kk != "program"} for k2, v in sched.items()})
        if lens:
            best_name = min(lens, key=lambda x: (lens[x], x))
            if lens[best_name] < U:
                bestU = lens[best_name]
                wits[best_name] = sched[best_name]
            witness["best_physical"] = lens[best_name]
            witness["best_alloc"] = best_name
        if bestU == L:
            stop = "relaxed_optimum_physical_match"
        else:
            stop = "relaxed_optimum_no_matching_physical"
    elif res["status"] == "infeasible":
        stop = "exhausted_search"
        L = n + k + 1                # == U: incumbent proved optimal in the relaxation
    if L > bestU:
        raise RuntimeError(f"{p.id}: certified L={L} exceeds verified U={bestU}")
    # checkpoints the search did not reach: carry the final state forward, flagged
    for cp in checkpoints:
        if not any(r["checkpoint_s"] == cp for r in rows):
            rows.append(dict(base, kind="checkpoint", checkpoint_s=cp, cpu_s=round(cpu_search, 3),
                             wall_s=round(wall_search, 3), ticks=lim.nodes, nodes=res["stats"]["nodes"],
                             closures=res["stats"]["closures"], exhausted=ex, L=L, U=bestU, gap=bestU - L,
                             rss_mb=round(rss_bytes() / 2**20, 1), status="stopped_before:" + stop))
    final = dict(base, kind="final", status=res["status"], stop=stop, exhausted=ex, L=L, U=bestU,
                 gap=bestU - L, proved=(L == bestU), score_gain=U - bestU, proof_gain_vs_n=L - n,
                 cpu_s=round(cpu_search, 3), wall_s=round(wall_search, 3), ticks=lim.nodes,
                 stats=res["stats"], peak_rss_mb=round(max(lim.peak_rss, rss_bytes()) / 2**20, 1),
                 depths=depths, witness=witness)
    return rows, final, wits


# ----------------------------------------------------------------------------------------------- incumbents
def build_incumbent(p: Puzzle):
    from santa.rank_schedule import schedule_squeeze
    from santa.split_beam import construct
    pool = construct(p, 128)
    prog = schedule_squeeze(p, pool.defs, pool.pos, {})
    prog = [tuple(i) for i in prog]
    return prog, check_program(p, prog)


def cmd_incumbents(a):
    man = json.load(open(ROOT / "docs/plans/w5_manifest.json"))["parents"]["incumbent"]["per_parent"]
    ids = a.ids.split(",")
    P = load_practice(ids)
    out = {}
    for pid in ids:
        c0 = time.process_time()
        prog, n = build_incumbent(P[pid])
        sha = program_sha(prog)
        ok = sha == man[pid]["program_sha"] and n == man[pid]["len"]
        out[pid] = dict(len=n, program_sha=sha, frozen_sha=man[pid]["program_sha"], match=ok,
                        cpu_s=round(time.process_time() - c0, 3), program=[list(i) for i in prog])
        print(pid, n, ok, out[pid]["cpu_s"], flush=True)
    with open(a.out, "x") as f:
        json.dump(out, f, separators=(",", ":"))
        f.write("\n")


def cmd_one(a):
    resource.setrlimit(resource.RLIMIT_AS, (AS_CAP, AS_CAP))
    inc = json.load(open(a.incumbents))[a.id]
    P = load_practice([a.id])
    rows, final, wits = run_one(P[a.id], [tuple(i) for i in inc["program"]], inc["frozen_sha"],
                                cpu_cap=a.cpu_cap)
    for name, w in wits.items():
        wp = NIGHT / "P_witnesses" / f"{a.id}__{name}.json"
        wp.parent.mkdir(exist_ok=True)
        with open(wp, "x") as f:
            json.dump(dict(id=a.id, alloc=name, len=w["len"], sha=w["sha"], program=w["program"]), f)
        final.setdefault("witness_paths", []).append(str(wp.relative_to(ROOT)))
    final["process_cpu_s"] = round(time.process_time(), 3)
    with open(a.out, "x") as f:
        for r in sorted(rows, key=lambda r: r["checkpoint_s"]) + [final]:
            f.write(json.dumps(r) + "\n")
        f.flush()
        os.fsync(f.fileno())


def ledger_total(path):
    tot = 0.0
    for line in open(path):
        r = json.loads(line)
        tot += float(r.get("cpu_s") or 0)
    return tot


def ledger_append(path, label, cpu_s, **kw):
    with open(path, "a") as f:
        f.write(json.dumps(dict(label=label, cpu_s=round(cpu_s, 3), **kw)) + "\n")
        f.flush()
        os.fsync(f.fileno())


def cmd_run(a):
    man = json.load(open(a.manifest))
    ids = man["ids"]
    deadline = dt.datetime.fromisoformat(man["deadline_utc"])
    launch_ceiling = man["budget"]["launch_ceiling_cpu_s"]
    per_job = man["budget"]["per_job_reserve_cpu_s"]
    ledger = ROOT / man["ledger"]
    rows_out = ROOT / man["rows"]
    runs = NIGHT / "P_runs"
    runs.mkdir(exist_ok=True)
    for pid in ids:
        marker = runs / f"{pid}.started"
        if marker.exists():
            print(pid, "already started; never relaunched", flush=True)
            continue
        tot = ledger_total(ledger)
        now = dt.datetime.now(dt.timezone.utc)
        ma = mem_available()
        if tot + per_job > launch_ceiling:
            print(f"STOP budget: ledger {tot:.1f} + {per_job} > {launch_ceiling}", flush=True)
            break
        if now + dt.timedelta(seconds=man["budget"]["per_job_wall_reserve_s"]) > deadline:
            print(f"STOP deadline: {now.isoformat()}", flush=True)
            break
        if ma < (4 << 30):
            print(f"PAUSE memory: MemAvailable {ma >> 20} MiB < 4096", flush=True)
            break
        marker.write_text(json.dumps(dict(start_utc=now.isoformat(), mem_available_mb=ma >> 20)) + "\n")
        out = runs / f"{pid}.jsonl"
        cmd = [sys.executable, str(Path(__file__)), "one", "--id", pid, "--incumbents", man["incumbents"]["path"],
               "--out", str(out)]
        t0 = time.monotonic()
        proc = subprocess.Popen(cmd, cwd=ROOT)
        _, status, ru = os.wait4(proc.pid, 0)
        cpu = ru.ru_utime + ru.ru_stime
        rc = os.waitstatus_to_exitcode(status)
        ledger_append(ledger, f"search:{pid}", cpu, rc=rc, wall_s=round(time.monotonic() - t0, 1),
                      maxrss_mb=round(ru.ru_maxrss / 1024, 1))
        if out.exists():
            with open(rows_out, "a") as f:
                f.write(out.read_text())
        else:
            with open(rows_out, "a") as f:
                f.write(json.dumps(dict(id=pid, kind="final", status="failed", stop=f"process rc={rc}")) + "\n")
        print(pid, "rc", rc, "cpu", round(cpu, 1), flush=True)
    ledger_append(ledger, "orchestrator", time.process_time())


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("incumbents")
    s.add_argument("--ids", required=True)
    s.add_argument("--out", required=True)
    s = sub.add_parser("one")
    s.add_argument("--id", required=True)
    s.add_argument("--incumbents", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--cpu-cap", type=float, default=CPU_CAP)
    s = sub.add_parser("run")
    s.add_argument("--manifest", default=str(NIGHT / "P_manifest.json"))
    a = ap.parse_args()
    {"incumbents": cmd_incumbents, "one": cmd_one, "run": cmd_run}[a.cmd](a)


if __name__ == "__main__":
    main()
