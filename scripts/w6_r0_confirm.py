"""Wave 6 R0 confirmation: root lookahead (G3 R0) vs matched randomized builder restarts, both followed by
identical seeded value_lns.improve. Protocol: docs/plans/w6_r0_manifest.json (frozen before any outcome).

The R0 arm and the restart comparator are imported unchanged from scripts/w5_g3_root.py (`r0`, `restart`, `sha`).
Two wrappers are added around them, without editing them:
  * per-plan completion timestamps for R0, recorded by wrapping `w5_contract.finish` (one call per menu plan), so the
    120 CPU-s construction ceiling can be applied to R0 the same way as to the control;
  * the restart seed stream: j=0 is the deterministic construct (seed None), j>=1 uses construct(seed=1000*s+j)
    (s = pair seed; s=0 reproduces the G3 stream exactly).

Usage (frozen commands are in the manifest):
  taskset -c 2 python scripts/w6_r0_confirm.py --mode eval
  taskset -c 2 python scripts/w6_r0_confirm.py --mode test --parents practice_0038 --seeds 0 --ceiling 3 --lns 2 \
      --out docs/plans/w6_r0/test
  (test mode writes <out>/loaded_sources.json: sha256 of every repo source file loaded, used for the freeze)
"""
from __future__ import annotations

import argparse
import atexit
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

import w5_g3_root as G3  # noqa: E402  (main-guarded; importing runs nothing)
from santa import w5_contract as W  # noqa: E402
from santa import value_lns  # noqa: E402
from santa.io import load_puzzles  # noqa: E402
from santa.verify import check_program  # noqa: E402

EVAL_PARENTS = ["practice_0188", "practice_0155", "practice_0135", "practice_0023", "practice_0127"]
SEEDS = [0, 1, 2]
CEILING = 120.0          # CPU-s construction ceiling, both arms
LNS_S = 30.0             # value_lns.improve time_limit, both arms
CAP = 5400.0
LAUNCH_LIMIT = 4800.0    # CAP - 600 s validation/reporting reserve
MANIFEST = ROOT / "docs/plans/w6_r0_manifest.json"
W5_MANIFEST = ROOT / "docs/plans/w5_manifest.json"
EVAL_OUT = ROOT / "docs/plans/w6_r0"
LEDGER = EVAL_OUT / "ledger.jsonl"
SEED_STRIDE = 1000


# ------------------------------------------------------------------------------------------------ ledger
class Ledger:
    """Every process-CPU second of this process is charged: each entry charges the CPU since the previous one."""

    def __init__(self, path: Path, tag: str):
        self.path, self.tag = path, tag
        self.mark = 0.0          # process_time() counts from process start: interpreter start and imports are charged
        atexit.register(self.close)
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))

    def charge(self, label: str, **extra):
        now = time.process_time()
        rec = {"label": f"{self.tag}: {label}", "cpu_s": round(now - self.mark, 3), **extra}
        self.mark = now
        with open(self.path, "a") as f:
            f.write(json.dumps(rec) + "\n")
        return rec["cpu_s"]

    def close(self):
        if time.process_time() - self.mark > 0.0005:
            self.charge("process tail (residual CPU to exit)")
        self.mark = time.process_time()


def ledger_total(path: Path = LEDGER) -> float:
    if not path.exists():
        return 0.0
    return sum(json.loads(l)["cpu_s"] for l in path.read_text().splitlines() if l.strip())


# ------------------------------------------------------------------------------------------------ hashes
def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def loaded_sources() -> dict:
    """sha256 of every repo source file currently imported, plus this runner and the data file."""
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
    out["scripts/w6_r0_confirm.py"] = file_sha(Path(__file__).resolve())
    return dict(sorted(out.items()))


def verify_freeze():
    man = json.loads(MANIFEST.read_text())
    want = man["config_hashes"]
    have = loaded_sources()
    bad = {k: (want.get(k), v) for k, v in have.items() if want.get(k) != v}
    missing = [k for k in want if k not in have and not (ROOT / k).exists()]
    stale = {k: file_sha(ROOT / k) for k in want if k not in have and (ROOT / k).exists() and file_sha(ROOT / k) != want[k]}
    if bad or missing or stale:
        raise SystemExit(f"frozen hash mismatch; refusing to touch evaluation parents: {bad} {missing} {stale}")


# ------------------------------------------------------------------------------------------------ arms
_FINISH_T: list = []
_orig_finish = W.finish


def _timed_finish(*a, **k):
    out = _orig_finish(*a, **k)
    _FINISH_T.append(time.process_time())
    return out


def r0_timed(p, ceiling: float):
    """Run the unchanged G3 `r0` once; return the best plan completed within `ceiling` CPU-s of its start."""
    _FINISH_T.clear()
    W.finish = _timed_finish
    t0 = time.process_time()
    try:
        (_b, rows, c_r0) = G3.r0(p)
    finally:
        W.finish = _orig_finish
    if len(_FINISH_T) != len(rows):
        raise RuntimeError(f"finish timestamps {len(_FINISH_T)} != menu rows {len(rows)}")
    done = [round(t - t0, 3) for t in _FINISH_T]
    elig = [(r, d) for r, d in zip(rows, done) if d <= ceiling]
    rec = {"r0_cpu_actual": round(c_r0, 3), "plan_done_cpu": done, "n_menu": len(rows), "n_eligible": len(elig),
           "menu_lens": [[r[0], r[1], r[2]] for r in rows]}
    if not elig:
        rec.update(valid=False, reason="no menu plan completed within the ceiling")
        return rec, None
    best = min((r for r, _ in elig), key=lambda x: (x[0], x[1] != "baseline"))   # same key as G3 r0
    n = check_program(p, best[3])
    rec.update(valid=True, best_len=n, best_kind=best[1], best_plan_id=best[2],
               charged=round(min(c_r0, ceiling), 3), sha=G3.sha(best[3]))
    if n != best[0]:
        rec.update(valid=False, reason=f"replay {n} != reported {best[0]}")
        return rec, None
    return rec, [list(i) for i in best[3]]


def control_log(p, seed: int, limit: float):
    """Timed restart sequence (G3 `restart`), stopped once cumulative CPU >= limit. Every run is kept in the log."""
    log, cum, j = [], 0.0, 0
    while cum < limit:
        rs = None if j == 0 else SEED_STRIDE * seed + j
        t0 = time.process_time()
        try:
            n, prog, c = G3.restart(p, rs)
            ok, err = True, None
        except Exception as e:  # invalid candidate: charged, never selectable
            n, prog, c, ok, err = None, None, time.process_time() - t0, False, repr(e)[:200]
        cum += c
        log.append({"j": j, "construct_seed": rs, "len": n, "cpu": round(c, 3), "cum": round(cum, 3), "ok": ok,
                    "err": err, "prog": prog})
        j += 1
    return log


def select_prefix(p, log, T: float):
    elig = [e for e in log if e["ok"] and e["cum"] <= T]
    if not elig:
        return None
    best = min(elig, key=lambda e: (e["len"], e["j"]))
    n = check_program(p, best["prog"])
    if n != best["len"]:
        return None
    return best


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


# ------------------------------------------------------------------------------------------------ main loop
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["eval", "test"], default="eval")
    ap.add_argument("--parents", nargs="*")
    ap.add_argument("--seeds", nargs="*", type=int)
    ap.add_argument("--ceiling", type=float, default=CEILING)
    ap.add_argument("--lns", type=float, default=LNS_S)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--fault", nargs="*", type=int, default=[],
                    help="test only: pair indices whose R0 outcome is forced invalid (exercises the fallback)")
    a = ap.parse_args()

    if a.mode == "eval":
        if a.parents or a.seeds or a.out or a.fault or a.ceiling != CEILING or a.lns != LNS_S:
            raise SystemExit("eval mode takes the frozen settings only")
        parents, seeds, out = EVAL_PARENTS, SEEDS, EVAL_OUT
    else:
        parents, seeds, out = a.parents, a.seeds, a.out
        if not parents or seeds is None or out is None or set(parents) & set(EVAL_PARENTS + ["practice_0143",
                                                                                            "practice_0180",
                                                                                            "practice_0091"]):
            raise SystemExit("test mode: fit/debug parents only, explicit --seeds and --out")
        if out.resolve() == EVAL_OUT.resolve():
            raise SystemExit("test output must not go to the evaluation directory")
        w5 = json.loads(W5_MANIFEST.read_text())
        if not set(parents) <= set(w5["parents"]["dev_split"]["fit"]):
            raise SystemExit("test mode: fit parents only")
    out.mkdir(parents=True, exist_ok=True)
    L = Ledger(LEDGER, f"{a.mode} pid{os.getpid()}")

    w5 = json.loads(W5_MANIFEST.read_text())
    inc = w5["parents"]["incumbent"]["per_parent"]
    want = set(parents) | {"practice_0038"}
    P = {x.id: x for x in load_puzzles(ROOT / "data/practice_puzzles.csv") if x.id in want}

    # warm-up on the debug parent 0038: imports, construct, allocator, check_program and the numba LNS kernels,
    # so no timed phase of either arm pays compilation/cache loading.
    p38 = P["practice_0038"]
    G3.r0(p38)
    G3.restart(p38, None)
    G3.restart(p38, 1)
    value_lns.improve(p38, [tuple(i) for i in G3.restart(p38, None)[1]], time_limit=2.0, seed=0)
    L.charge("setup: imports + warm-up on practice_0038 (r0, restarts, value_lns 2 s)")
    if a.mode == "eval":
        verify_freeze()
        L.charge("freeze hash verification")

    rows_f, prog_f, cache_f = out / "rows.jsonl", out / "programs.jsonl", out / "r0_cache.jsonl"
    done = set()
    if rows_f.exists():
        done = {(r["seed"], r["parent"]) for r in map(json.loads, rows_f.read_text().splitlines()) if r}
    cache = {}
    if cache_f.exists():
        for r in map(json.loads, cache_f.read_text().splitlines()):
            cache[r["parent"]] = r

    pairs = [(s, pid) for s in seeds for pid in parents]          # seeds outermost, parents in frozen order
    for idx, (s, pid) in enumerate(pairs):
        if (s, pid) in done:
            continue
        proj = a.ceiling + 2 * a.lns + 20.0 + (0.0 if pid in cache else 2 * a.ceiling)
        tot = ledger_total()
        if a.mode == "eval" and tot + proj > LAUNCH_LIMIT:
            L.charge(f"STOP before pair {idx} ({pid}, seed {s}): ledger {tot:.1f} + projected {proj:.1f} > "
                     f"{LAUNCH_LIMIT}")
            print(f"stop before pair {idx}", flush=True)
            break
        p = P[pid]
        first = "R0" if idx % 2 == 0 else "control"
        print(f"pair {idx} {pid} seed {s} first={first}", flush=True)

        def get_r0():
            if pid in cache:
                return cache[pid], False
            try:
                rec, prog = r0_timed(p, a.ceiling)
            except Exception as e:
                rec, prog = {"valid": False, "reason": repr(e)[:300], "r0_cpu_actual": None}, None
            rec = {"parent": pid, **rec, "program": prog}
            L.charge(f"pair {idx} {pid} s{s}: R0 construction (computed; cached for later seeds)",
                     r0_cpu_actual=rec.get("r0_cpu_actual"))
            with open(cache_f, "a") as f:
                f.write(json.dumps(rec) + "\n")
            cache[pid] = rec
            return rec, True

        if first == "R0":
            r0rec, computed = get_r0()
            T = r0rec["charged"] if r0rec.get("valid") else a.ceiling
            log = control_log(p, s, T)
            L.charge(f"pair {idx} {pid} s{s}: control restarts to matched T={T}")
        else:
            log = control_log(p, s, a.ceiling)
            L.charge(f"pair {idx} {pid} s{s}: control restarts to ceiling {a.ceiling} (timed log)")
            r0rec, computed = get_r0()
            T = r0rec["charged"] if r0rec.get("valid") else a.ceiling
        cbest = select_prefix(p, log, T)
        r0_valid = bool(r0rec.get("valid")) and idx not in a.fault
        arms = {"R0": (r0rec.get("program") if r0_valid else None),
                "control": (cbest["prog"] if cbest else None)}
        res = {}
        for arm in ([first, "control" if first == "R0" else "R0"]):
            prog = arms[arm]
            if prog is None:
                res[arm] = {"valid": False, "pre_len": inc[pid]["len"], "post_len": inc[pid]["len"],
                            "fallback": "frozen practice incumbent (w5_manifest)"}
                continue
            try:
                n_pre = check_program(p, prog)
                post, n_post, cpu, wall, flags, st = run_lns(p, prog, s, a.lns)
            except Exception as e:
                res[arm] = {"valid": False, "pre_len": inc[pid]["len"], "post_len": inc[pid]["len"],
                            "fallback": "frozen practice incumbent (w5_manifest)", "error": repr(e)[:300]}
                L.charge(f"pair {idx} {pid} s{s}: {arm} LNS (failed)")
                continue
            L.charge(f"pair {idx} {pid} s{s}: {arm} value_lns.improve {a.lns}s", lns_wall=wall)
            res[arm] = {"valid": True, "pre_len": n_pre, "post_len": n_post, "pre_sha": G3.sha(prog),
                        "post_sha": G3.sha(post), "lns_cpu": cpu, "lns_wall": wall, "lns_flags": flags,
                        "lns_stats": st}
            with open(prog_f, "a") as f:
                for stage, pr, n in (("pre", prog, n_pre), ("post", post, n_post)):
                    f.write(json.dumps({"pair": idx, "seed": s, "parent": pid, "arm": arm, "stage": stage,
                                        "len": n, "sha": G3.sha(pr), "program": pr}) + "\n")
        ctl_cpu = round(log[-1]["cum"], 3) if log else 0.0
        row = {"pair": idx, "seed": s, "parent": pid, "first": first, "incumbent": inc[pid]["len"],
               "matched_T": T, "ceiling": a.ceiling, "lns_s": a.lns,
               "R0": {**res["R0"], "plan_kind": r0rec.get("best_kind"), "plan_id": r0rec.get("best_plan_id"),
                      "r0_cpu_actual_measured": r0rec.get("r0_cpu_actual"), "charged": r0rec.get("charged"),
                      "computed_this_pair": computed, "n_menu": r0rec.get("n_menu"),
                      "n_eligible": r0rec.get("n_eligible"), "menu_lens": r0rec.get("menu_lens"),
                      "plan_done_cpu": r0rec.get("plan_done_cpu"), "reason": r0rec.get("reason"),
                      "fault_injected": idx in a.fault},
               "control": {**res["control"], "restarts_run": len(log), "cpu_actual": ctl_cpu,
                           "n_eligible": sum(1 for e in log if e["ok"] and e["cum"] <= T),
                           "best_j": cbest["j"] if cbest else None,
                           "best_construct_seed": cbest["construct_seed"] if cbest else None,
                           "log": [{k: v for k, v in e.items() if k != "prog"} for e in log],
                           "det_restart_is_incumbent": bool(log and log[0]["ok"] and log[0]["len"] == inc[pid]["len"]
                                                            and G3.sha(log[0]["prog"]) == inc[pid]["program_sha"])}}
        row["save_pre"] = row["control"]["pre_len"] - row["R0"]["pre_len"]
        row["save_post"] = row["control"]["post_len"] - row["R0"]["post_len"]
        row["valid"] = row["R0"]["valid"] and row["control"]["valid"]
        with open(rows_f, "a") as f:
            f.write(json.dumps(row) + "\n")
        L.charge(f"pair {idx} {pid} s{s}: bookkeeping", valid=row["valid"], save_post=row["save_post"])
        print(json.dumps({k: row[k] for k in ("pair", "seed", "parent", "first", "save_pre", "save_post", "valid")}),
              flush=True)
    if a.mode == "test":
        (out / "loaded_sources.json").write_text(json.dumps(loaded_sources(), indent=1) + "\n")


if __name__ == "__main__":
    main()
