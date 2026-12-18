#!/usr/bin/env python3
"""Forward Pulse gate harness (plan U7): runs one gate from the frozen manifest.

  --gate 1   exactness: 5,430 tiny synthetic cases (relaxed only, vs tests/pulse_reference.relaxed_writes)
             + the 66 E certificates (suffix states, hash-checked copy of lane E's E_certified.jsonl)
  --gate 2   anytime quality: 12 medium practice parents x arms P (fwd Pulse), B (beam), B+L (beam then LNS)
  --dry-run  1 s cap on the first 2 tiny IDs (gate 2: the same 2 tiny IDs as synthetic puzzles, all arms)
  --out DIR  results.jsonl, ledger.jsonl, summary.json   --workers N (default 1, one process per task)

Checked at start: manifest sha256 (constant below + sidecar), E_certified.jsonl sha256, practice CSV sha256.
Refuses any ID outside the manifest's allowed list and any sealed-split ID. Practice puzzles are read only from
data/practice_puzzles.csv; no other puzzle file is opened.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import resource
import sys
import time
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

FP = ROOT / "docs/plans/fwd_pulse"
MANIFEST = FP / "manifest.json"
MANIFEST_SIDECAR = FP / "manifest.sha256"
CERTS = FP / "E_certified.jsonl"
PRACTICE = ROOT / "data/practice_puzzles.csv"
MANIFEST_SHA256 = "9d91d30b519be5726af4d53137288dca31d7aa53dc3338071daf390d6f73bf7c"
E_CERTIFIED_SHA256 = "9274df170c7d65e99f49c832b23ca9472400ae7d5d4ce3ac9d06e58a34719762"
PRACTICE_SHA256 = "a87e4e0ad263f31af1a9e51459117212b03404339c5940be3aa6afd1596ff6d9"
CAP_S = 300.0
CHECKPOINTS = (1.0, 30.0, 300.0)
BEAM_S = 30.0
TINY_LIMIT = 10
PARENTS = ["practice_0006", "practice_0024", "practice_0114", "practice_0116", "practice_0118", "practice_0136",
           "practice_0146", "practice_0159", "practice_0166", "practice_0170", "practice_0186", "practice_0198"]
ARMS = ["P", "B", "B+L"]


class GateError(SystemExit):
    pass


def sha_file(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ------------------------------------------------------------------------------------------------ tiny cases
def tiny_cases():
    """Same enumeration as tests/test_target_pulse.py::test_all_modes_5430."""
    V = range(1, 11)
    for size in (1, 2):
        for s in combinations(V, size):
            for m in (1, 2, 3):
                for t in combinations([v for v in V if v not in s], m):
                    yield s, t


def tiny_id(s, t) -> str:
    return "tiny:S=" + ",".join(map(str, s)) + ";T=" + ",".join(map(str, t))


def parse_tiny(i: str):
    a, b = i[len("tiny:"):].split(";")
    return (tuple(int(x) for x in a[2:].split(",")), tuple(int(x) for x in b[2:].split(",")))


def tiny_puzzle(i: str):
    from santa.io import Puzzle
    s, t = parse_tiny(i)
    return Puzzle(id=i, starting_values=s, targets=t, value_limit=TINY_LIMIT)


# ------------------------------------------------------------------------------------------------ manifest
def sealed_ids() -> set:
    rk = json.load(open(ROOT / "docs/plans/rank_manifest.json"))["splits"]
    w4 = json.load(open(ROOT / "docs/plans/w4_manifest.json"))["splits"]
    return (set(rk["val_pool"]) | set(w4["practice_val_once"]) | set(w4["reserved_untouched"])
            | set(w4["c14_scored"]) | set(w4["exposed_no_use"]))


def build_manifest() -> dict:
    ids = [tiny_id(s, t) for s, t in tiny_cases()]
    certs = [json.loads(l)["id"] for l in open(CERTS)]
    return dict(
        version=1, plan="docs/plans/2026-12-18-1617-feat-forward-pulse-plan.md",
        e_certified=dict(file="docs/plans/fwd_pulse/E_certified.jsonl", sha256=E_CERTIFIED_SHA256, n=len(certs),
                         source="docs/plans/frontier/E_certified.jsonl at commit 333fa5a8 (frontier/e-pulse-tiers)"),
        practice_csv=dict(file="data/practice_puzzles.csv", sha256=PRACTICE_SHA256),
        allocator=dict(fn="santa.rank_schedule.schedule_squeeze", ref="docs/plans/w4_manifest.json -> allocator",
                       replay="santa.verify.check_program"),
        cap_cpu_s=CAP_S, checkpoints=list(CHECKPOINTS),
        gate1=dict(tiny=dict(rule="starts of size 1-2 from 1..10, 1-3 targets from the rest, limit 10",
                             count=len(ids), ids_sha256=hashlib.sha256("\n".join(ids).encode()).hexdigest(),
                             reference="tests/pulse_reference.py::relaxed_writes"),
                   certs=dict(ids=certs, search_puzzle="scripts/e_frontier.py::instance (residual_puzzle)"),
                   pass_rule=("tiny: engine L == U == relaxed_writes (both None if unreachable); certificate: "
                              "L <= certified <= replayed U and the program replays")),
        gate2=dict(parents=PARENTS, arms=ARMS, beam_s=BEAM_S,
                   arm_defs=dict(P="santa.fwd_pulse_alloc.run", B="santa.target_pulse.tf_construct(mode='beam')",
                                 **{"B+L": "tf_construct(mode='beam') 30 s then santa.value_lns.improve to the cap"}),
                   pass_rule="P total replayed writes <= B total at 30 s and at the cap, 0 invalid outputs"),
        sealed_sources=["docs/plans/rank_manifest.json splits.val_pool",
                        "docs/plans/w4_manifest.json splits.practice_val_once|reserved_untouched|c14_scored|"
                        "exposed_no_use", "any id starting with scored_"],
        allowed_ids=ids + certs + PARENTS,
    )


def manifest_bytes(man) -> bytes:
    return (json.dumps(man, indent=1, sort_keys=True) + "\n").encode()


def load_manifest(path=MANIFEST, expected=None, sidecar=MANIFEST_SIDECAR):
    expected = MANIFEST_SHA256 if expected is None else expected
    got = sha_file(path)
    if got != expected:
        raise GateError(f"manifest sha256 {got} != expected {expected}")
    if sidecar is not None and Path(sidecar).exists() and Path(sidecar).read_text().split()[0] != got:
        raise GateError("manifest sidecar hash mismatch")
    return json.loads(Path(path).read_text())


def check_inputs(man, gate, certs=CERTS, practice=PRACTICE):
    need_certs = gate == 1
    if need_certs:
        h = sha_file(certs)
        if h != E_CERTIFIED_SHA256 or h != man["e_certified"]["sha256"]:
            raise GateError(f"E_certified.jsonl sha256 {h} mismatch")
    return True


def check_id(i, man, allowed, sealed):
    base = i.split("@")[0]
    if base in sealed or base.startswith("scored_"):
        raise GateError(f"refused sealed id {i}")
    if i not in allowed:
        raise GateError(f"refused id {i}: not in manifest allowed list")


def load_practice(ids, practice=PRACTICE):
    from santa.io import load_puzzles
    if Path(practice).resolve().name != "practice_puzzles.csv":
        raise GateError("practice puzzles are loaded only from data/practice_puzzles.csv")
    if sha_file(practice) != PRACTICE_SHA256:
        raise GateError("practice_puzzles.csv sha256 mismatch")
    want = set(ids)
    P = {p.id: p for p in load_puzzles(practice) if p.id in want}
    if P.keys() != want:
        raise GateError(f"missing practice ids {sorted(want - P.keys())}")
    return P


# ------------------------------------------------------------------------------------------------ tasks (run in workers)
def _cpu() -> float:
    return time.process_time()


def task_tiny(i, cap, search=None):
    from santa import fwd_pulse_alloc as fa
    p = tiny_puzzle(i)
    c0 = _cpu()
    rec = fa.run(p, cap, search=search)
    rec.update(gate=1, kind="tiny", arm="P", ref=None, ok=None)
    if search is None or getattr(search, "__module__", "") == "santa.fwd_pulse":
        from pulse_reference import relaxed_writes
        ref = relaxed_writes(set(p.starting_values), set(p.targets), p.value_limit)
        rec["ref"] = ref
        rec["ok"] = (rec["L"] == ref and rec["relaxed_U"] == ref) if ref is not None else rec["relaxed_U"] is None
    rec["wall_cpu_s"] = round(_cpu() - c0, 3)
    return rec


def task_cert(cert, cap, search=None):
    import e_frontier as E
    from santa import fwd_pulse_alloc as fa
    from santa.verify import check_program
    i = cert["id"]
    p, q, _, _, s2a = E.instance(i)
    ok_hash = E.puzzle_hash(q) == cert["search_puzzle_hash"] and E.puzzle_hash(p) == cert["puzzle_hash"]
    full = [tuple(x) for x in cert["program"]]
    cert_replays = check_program(p, full) == len(full) and len(full) - cert["prefix_len"] == cert["U"]
    c0 = _cpu()
    rec = fa.run(q, cap, search=search)
    rec.update(gate=1, kind="cert", arm="P", certified=cert["U"], hash_ok=ok_hash, cert_replays=cert_replays)
    u, L = rec["U"], rec["L"]
    rec["ok"] = bool(ok_hash and cert_replays and u is not None and L is not None and L <= cert["U"] <= u)
    rec["wall_cpu_s"] = round(_cpu() - c0, 3)
    return rec


class _Trace:
    """Record (cpu, len) each time Constructor.best improves (beam arms checkpoints)."""

    def __enter__(self):
        from santa import target_pulse as tp
        self.tp, self.orig, self.events = tp, tp.Constructor, []
        events = self.events
        t0 = _cpu()

        class C(self.orig):
            @property
            def best(self):
                return self.__dict__.get("_best")

            @best.setter
            def best(self, v):
                self.__dict__["_best"] = v
                if v:
                    events.append((_cpu() - t0, len(v)))
        tp.Constructor = C
        return self

    def __exit__(self, *a):
        self.tp.Constructor = self.orig

    def at(self, cps):
        return {str(c): min([u for t, u in self.events if t <= c], default=None) for c in cps}


def task_arm(pid, arm, cap, puzzle, beam_s, search=None):
    from santa.target_pulse import tf_construct
    from santa.verify import check_program
    from santa import fwd_pulse_alloc as fa
    c0 = _cpu()
    base = dict(gate=2, id=pid, arm=arm, cap_s=cap)
    if arm == "P":
        rec = fa.run(puzzle, cap, search=search)
        rec.update(base)
    else:
        with _Trace() as tr:
            sec = cap if arm == "B" else beam_s
            prog = tf_construct(puzzle, mode="beam", seconds=sec)
        prog = [tuple(x) for x in prog] if prog else None
        if arm == "B+L" and prog:
            from santa.value_lns import improve
            left = cap - (_cpu() - c0)
            if left > 0.2:
                prog = improve(puzzle, [prog], time_limit=left)
        err = None
        try:
            U = check_program(puzzle, prog) if prog else None
        except Exception as e:      # noqa: BLE001
            U, err = None, repr(e)[:200]
        cps = tr.at(CHECKPOINTS if cap >= CHECKPOINTS[-1] else (cap * 0.0033, cap * 0.1, cap))
        cps[str(CHECKPOINTS[-1] if cap >= CHECKPOINTS[-1] else cap)] = U
        rec = dict(base, U=U, L=None, tag="best within T", scope="whole", relaxed_U=None, error=err,
                   program=[list(i) for i in prog] if prog else None,
                   replay_sha256=fa.program_sha(prog) if prog else None, checkpoints=cps, expansions=None, prunes={})
    rec["cpu_s"] = round(_cpu() - c0, 3)
    rec["cap_violation"] = rec["cpu_s"] > cap * 1.05 + 2.0
    return rec


def _dispatch(job):
    kind = job[0]
    if kind == "tiny":
        return task_tiny(*job[1:])
    if kind == "cert":
        return task_cert(*job[1:])
    return task_arm(*job[1:])


# ------------------------------------------------------------------------------------------------ main
def job_key(job):
    """(id, arm, kind) of a job tuple, for incomplete rows."""
    if job[0] == "tiny":
        return job[1], "P", "tiny"
    if job[0] == "cert":
        return job[1]["id"], "P", "cert"
    return job[1], job[2], "arm"


def incomplete_row(job, reason, cpu_s):
    """Row for a job whose worker died or ran out of memory (U8): no result, not a failure of
    the search's correctness, and reported separately in the summary."""
    i, arm, kind = job_key(job)
    cap = job[3] if kind == "arm" else job[2]
    return dict(id=i, arm=arm, kind=kind, ok=None, incomplete=reason, U=None, L=None,
                cpu_s=round(cpu_s, 3), cap_s=cap, cap_violation=cpu_s > cap * 1.05 + 2.0)


def _child(job, wfd, mem_bytes):
    """Worker body after fork: run one job under an address-space limit, write JSON, exit."""
    code = 0
    try:
        try:
            if mem_bytes:
                hard = resource.getrlimit(resource.RLIMIT_AS)[1]
                if hard != resource.RLIM_INFINITY:
                    mem_bytes = min(mem_bytes, hard)      # never above an outer ulimit
                resource.setrlimit(resource.RLIMIT_AS, (mem_bytes, hard))
            rec = _dispatch(job)
        except MemoryError:
            rec = None
            data = json.dumps({"__incomplete__": "memory"}).encode()
        except Exception as e:      # noqa: BLE001
            rec = None
            data = json.dumps({"__incomplete__": "error " + repr(e)[:200]}).encode()
        else:
            data = json.dumps(rec).encode()
        with os.fdopen(wfd, "wb") as f:
            f.write(data)
    except BaseException:           # noqa: BLE001  any other death becomes an incomplete row
        code = 3
    finally:
        os._exit(code)


def run_jobs(jobs, workers, mem_bytes=None):
    """Run each job in its own forked process (at most `workers` at once) under an
    address-space limit. A worker that dies, is killed or runs out of memory yields an
    incomplete row and the remaining jobs still run (U8). Rows come in completion order."""
    import selectors
    pending = list(jobs)
    pending.reverse()
    sel = selectors.DefaultSelector()
    running = {}                    # read fd -> [pid, job, chunks]

    def start(job):
        rfd, wfd = os.pipe()
        sys.stdout.flush()
        sys.stderr.flush()
        pid = os.fork()
        if pid == 0:
            os.close(rfd)
            sel.close()
            for fd in running:
                os.close(fd)
            _child(job, wfd, mem_bytes)
        os.close(wfd)
        running[rfd] = [pid, job, []]
        sel.register(rfd, selectors.EVENT_READ)

    while pending or running:
        while pending and len(running) < max(1, workers):
            start(pending.pop())
        for key, _ in sel.select():
            fd = key.fd
            chunk = os.read(fd, 1 << 16)
            if chunk:
                running[fd][2].append(chunk)
                continue
            sel.unregister(fd)
            os.close(fd)
            pid, job, chunks = running.pop(fd)
            _, status, ru = os.wait4(pid, 0)
            cpu = ru.ru_utime + ru.ru_stime
            rec = None
            if os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0 and chunks:
                try:
                    rec = json.loads(b"".join(chunks))
                except ValueError:
                    rec = None
            if rec is None:
                reason = (f"killed by signal {os.WTERMSIG(status)}" if os.WIFSIGNALED(status)
                          else f"worker exit {os.WEXITSTATUS(status)}")
                rec = incomplete_row(job, reason, cpu)
            elif "__incomplete__" in rec:
                rec = incomplete_row(job, rec["__incomplete__"], cpu)
            yield rec
    sel.close()


def default_mem_bytes(workers):
    """Address-space limit per worker: 80% of physical memory shared by the workers."""
    try:
        total = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (ValueError, OSError):
        return None
    return int(total * 0.8 / max(1, workers))


def main(argv=None, manifest_path=MANIFEST):
    ap = argparse.ArgumentParser()
    ap.add_argument("--gate", type=int, choices=(1, 2))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--mem-gb", type=float, help="address-space limit per worker (default: 80%% of RAM / workers)")
    ap.add_argument("--ids", help="comma-separated subset of manifest IDs (each is checked against the manifest)")
    ap.add_argument("--build-manifest", action="store_true")
    a = ap.parse_args(argv)
    if a.build_manifest:
        b = manifest_bytes(build_manifest())
        MANIFEST.write_bytes(b)
        h = hashlib.sha256(b).hexdigest()
        MANIFEST_SIDECAR.write_text(h + "  manifest.json\n")
        print(h)
        return 0
    if not a.gate or not a.out:
        ap.error("--gate and --out are required")
    man = load_manifest(manifest_path)
    check_inputs(man, a.gate)
    allowed, sealed = set(man["allowed_ids"]), sealed_ids()
    cap = 1.0 if a.dry_run else float(man["cap_cpu_s"])
    beam_s = cap * BEAM_S / CAP_S if a.dry_run else float(man["gate2"]["beam_s"])
    tiny_all = [i for i in man["allowed_ids"] if i.startswith("tiny:")]
    jobs = []
    if a.dry_run:
        ids = a.ids.split(",") if a.ids else tiny_all[:2]
    elif a.ids:
        ids = a.ids.split(",")
    elif a.gate == 1:
        ids = tiny_all + man["gate1"]["certs"]["ids"]
    else:
        ids = man["gate2"]["parents"]
    for i in ids:
        check_id(i, man, allowed, sealed)
    certs = {}
    if a.gate == 1:
        certs = {c["id"]: c for c in map(json.loads, open(CERTS))}
        for i in ids:
            jobs.append(("cert", certs[i], cap) if i in certs else ("tiny", i, cap))
        if any(i not in certs and not i.startswith("tiny:") for i in ids):
            raise GateError("gate 1 takes tiny and certificate ids only")
    else:
        real = [i for i in ids if not i.startswith("tiny:")]
        P = load_practice(real) if real else {}
        for i in ids:
            pz = tiny_puzzle(i) if i.startswith("tiny:") else P[i]
            for arm in man["gate2"]["arms"]:
                jobs.append(("arm", i, arm, cap, pz, beam_s))
    a.out.mkdir(parents=True, exist_ok=True)
    n = bad = incomplete = 0
    total_cpu = 0.0
    mem = int(a.mem_gb * 2**30) if a.mem_gb else default_mem_bytes(a.workers)
    with open(a.out / "results.jsonl", "w") as fr, open(a.out / "ledger.jsonl", "w") as fl:
        for rec in run_jobs(jobs, a.workers, mem):
            fr.write(json.dumps(rec) + "\n")
            fl.write(json.dumps(dict(id=rec["id"], arm=rec.get("arm"), gate=a.gate, cpu_s=rec["cpu_s"], cap_s=cap,
                                     cap_violation=bool(rec.get("cap_violation")))) + "\n")
            fr.flush()
            fl.flush()
            n += 1
            total_cpu += rec["cpu_s"]
            if rec.get("incomplete"):
                incomplete += 1
            elif rec.get("ok") is False or rec.get("cap_violation"):
                bad += 1
    summary = dict(gate=a.gate, dry_run=a.dry_run, n=n, failures=bad, incomplete=incomplete,
                   mem_limit_bytes=mem, total_cpu_s=round(total_cpu, 3), cap_s=cap,
                   manifest_sha256=sha_file(manifest_path), e_certified_sha256=sha_file(CERTS))
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary))
    return 0 if bad == 0 and incomplete == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
