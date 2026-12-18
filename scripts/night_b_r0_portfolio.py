"""Night lane B: incremental value of R0 against the actual portfolio (v19b) on the 14 exposed c14 IDs.

Protocol: docs/plans/night/B_manifest.json (frozen before any c14 pair outcome). Directive: owner comment 7828480577
section B, read with the R0 decision 7828392744.

The comparison logic is imported UNCHANGED from scripts/w6_r0_confirm.py (`r0_timed`, `control_log`, `select_prefix`,
`run_lns`, `Ledger`, `ledger_total`), which in turn imports scripts/w5_g3_root.py `r0`/`restart` unchanged. Only these
practice-specific parts are generalised here:
  * puzzle source: a filtered reader over data/puzzles.csv (sha-checked, builds Puzzle objects only for allowlisted IDs);
  * fallback: a failed or invalid arm retains the frozen v19b row length (not the practice incumbent);
  * outputs, ledger, budget limits and guards (memory, wall-clock deadline, first-pair harness pause).

Modes:
  baseline  validate v19b sha, replay the 14 v19b rows and the 6 banked rows with check_program (baseline data only)
  test      smoke test on practice debug parent 0038 only (never a c14 ID)
  eval      the frozen c14 run (seed 0 across all 14 IDs, then seed 1 while the guards allow)
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import w6_r0_confirm as C  # noqa: E402  (main-guarded; importing runs nothing)
import w5_g3_root as G3  # noqa: E402
from santa import value_lns  # noqa: E402
from santa import w4_contract as W4  # noqa: E402
from santa.io import Puzzle  # noqa: E402
from santa.verify import check_program  # noqa: E402

C14 = ["scored_0357", "scored_0494", "scored_0751", "scored_0968", "scored_0447", "scored_0759", "scored_0938",
       "scored_0021", "scored_0864", "scored_0996", "scored_0275", "scored_0492", "scored_0516", "scored_0947"]
SEEDS = [0, 1]
DEBUG_ID = "practice_0038"
CEILING = C.CEILING      # 120.0, unchanged
LNS_S = C.LNS_S          # 30.0, unchanged
CAP = 9000.0
LAUNCH_LIMIT = 8100.0    # CAP - 900 s (10%) reporting reserve
DEADLINE = dt.datetime(2026, 12, 18, 7, 0, tzinfo=dt.timezone.utc)
WALL_MARGIN_S = 900.0    # a pair must be projected to finish >= 15 min before the deadline (reporting time)
MIN_MEM_KB = 4 * 1024 * 1024
V19B_PATH = Path("/home/user/wt3/frozen/v19b.csv")
PUZZLES_CSV = ROOT / "data/puzzles.csv"
PUZZLES_SHA = "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428"   # pilot_manifest / rank_manifest
PRACTICE_CSV = ROOT / "data/practice_puzzles.csv"
PRACTICE_SHA = "a87e4e0ad263f31af1a9e51459117212b03404339c5940be3aa6afd1596ff6d9"   # w6_r0_manifest
BANKED = ROOT / "artifacts/w4_banked/c14_strict_wins_v1.jsonl"
NIGHT = ROOT / "docs/plans/night"
MANIFEST = NIGHT / "B_manifest.json"
LEDGER = NIGHT / "B_ledger.jsonl"
BASELINE = NIGHT / "B_baseline.json"
EVAL_OUT = NIGHT / "B_eval"
W5_MANIFEST = ROOT / "docs/plans/w5_manifest.json"


def file_sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_puzzles_filtered(path: Path, allow_ids, expected_sha: str) -> dict:
    """Hash the file bytes first, then build Puzzle objects ONLY for allowlisted rows (pattern of
    w4_contract.read_v19b_rows). Raises on a sha mismatch or a missing allowlisted ID."""
    data = Path(path).read_bytes()
    got = hashlib.sha256(data).hexdigest()
    if got != expected_sha:
        raise SystemExit(f"{path} sha mismatch {got[:16]} != {expected_sha[:16]}")
    allow = set(allow_ids)
    out = {}
    for row in csv.DictReader(io.StringIO(data.decode())):
        if row["id"] not in allow:
            continue
        out[row["id"]] = Puzzle(
            id=row["id"],
            starting_values=tuple(json.loads(row["starting_values"])),
            targets=tuple(json.loads(row["targets"])),
            value_limit=int(row["value_limit"]),
            registers=int(row.get("registers") or 48),
            family=row.get("family"),
            design_tier=row.get("design_tier"),
            lower_bound=int(row["lower_bound"]) if row.get("lower_bound") else None,
        )
    missing = allow - out.keys()
    if missing:
        raise SystemExit(f"allowlisted IDs missing from {path.name}: {sorted(missing)}")
    return out


def mem_available_kb() -> int:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1])
    return 0


def loaded_sources() -> dict:
    out = C.loaded_sources()          # every imported repo .py (+ w6_r0_confirm.py)
    out["scripts/night_b_r0_portfolio.py"] = file_sha(Path(__file__).resolve())
    return dict(sorted(out.items()))


def verify_freeze():
    man = json.loads(MANIFEST.read_text())
    want = man["config_hashes"]
    have = loaded_sources()
    bad = {k: (want.get(k), v) for k, v in have.items() if want.get(k) != v}
    stale = {k: file_sha(ROOT / k) for k in want if k not in have and (ROOT / k).exists()
             and file_sha(ROOT / k) != want[k]}
    missing = [k for k in want if k not in have and not (ROOT / k).exists()]
    v19 = file_sha(V19B_PATH)
    if v19 != W4.V19B_SHA256 or man["v19b"]["sha256"] != v19:
        bad["v19b"] = v19
    if bad or stale or missing:
        raise SystemExit(f"frozen hash mismatch; refusing to touch c14 IDs: {bad} {stale} {missing}")


def load_baseline() -> dict:
    b = json.loads(BASELINE.read_text())
    return {r["id"]: r for r in b["rows"]}


# ------------------------------------------------------------------------------------------------ baseline mode
def run_baseline(L):
    v19 = W4.read_v19b_rows(V19B_PATH, C14)                     # sha checked before parsing; allowlisted rows only
    P = read_puzzles_filtered(PUZZLES_CSV, C14, PUZZLES_SHA)
    banked = {}
    for line in BANKED.read_text().splitlines():
        r = json.loads(line)
        if r["id"] not in C14:
            raise SystemExit(f"banked row outside c14: {r['id']}")
        banked[r["id"]] = r
    rows = []
    for pid in C14:
        p = P[pid]
        n = check_program(p, v19[pid])
        rec = {"id": pid, "v19b_len": n, "v19b_sha": G3.sha(v19[pid]), "n_targets": len(p.targets),
               "n_starts": len(p.starting_values), "value_limit": p.value_limit, "registers": p.registers}
        if pid in banked:
            b = banked[pid]
            nb = check_program(p, [tuple(i) for i in b["program"]])
            sb = G3.sha(b["program"])
            rec["banked"] = {"len": nb, "sha": sb, "stored_len": b["len"], "stored_sha": b["program_sha256"],
                             "stored_v19b_len": b["v19b_len"], "source": b["source"],
                             "source_row": b["source_row"], "artifact": str(BANKED.relative_to(ROOT)),
                             "replay_ok": nb == b["len"] and sb == b["program_sha256"] and b["v19b_len"] == n}
        rec["best_preexisting_len"] = min(n, rec.get("banked", {}).get("len", n))
        rows.append(rec)
    out = {"v19b": {"path": str(V19B_PATH), "sha256": file_sha(V19B_PATH)},
           "puzzles_csv_sha256": PUZZLES_SHA, "banked_artifact_sha256": file_sha(BANKED),
           "rows": rows, "v19b_sum_14": sum(r["v19b_len"] for r in rows),
           "best_preexisting_sum_14": sum(r["best_preexisting_len"] for r in rows),
           "banked_ids": [r["id"] for r in rows if "banked" in r],
           "all_banked_replay_ok": all(r["banked"]["replay_ok"] for r in rows if "banked" in r)}
    BASELINE.write_text(json.dumps(out, indent=1) + "\n")
    L.charge("baseline: v19b sha + filtered read + 14 v19b replays + 6 banked replays")
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}, indent=1))
    for r in rows:
        print(r["id"], r["v19b_len"], r.get("banked", {}).get("len"), r["n_targets"], r["value_limit"], r["registers"])


# ------------------------------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["baseline", "test", "eval"], required=True)
    ap.add_argument("--seeds", nargs="*", type=int)
    ap.add_argument("--ceiling", type=float, default=CEILING)
    ap.add_argument("--lns", type=float, default=LNS_S)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--fault", nargs="*", type=int, default=[],
                    help="test only: pair indices whose R0 outcome is forced invalid (exercises the fallback)")
    a = ap.parse_args()
    NIGHT.mkdir(parents=True, exist_ok=True)
    L = C.Ledger(LEDGER, f"{a.mode} pid{os.getpid()}")

    if a.mode == "baseline":
        run_baseline(L)
        return

    if a.mode == "eval":
        if a.seeds or a.out or a.fault or a.ceiling != CEILING or a.lns != LNS_S:
            raise SystemExit("eval mode takes the frozen settings only")
        ids, seeds, out = C14, SEEDS, EVAL_OUT
    else:
        ids, seeds, out = [DEBUG_ID], a.seeds, a.out
        if seeds is None or out is None:
            raise SystemExit("test mode: explicit --seeds and --out")
        if out.resolve() == EVAL_OUT.resolve():
            raise SystemExit("test output must not go to the evaluation directory")
    out.mkdir(parents=True, exist_ok=True)

    # puzzles: debug parent always (warm-up); c14 only in eval mode
    P = read_puzzles_filtered(PRACTICE_CSV, [DEBUG_ID], PRACTICE_SHA)
    if a.mode == "eval":
        base = load_baseline()
        fb = {pid: base[pid]["v19b_len"] for pid in C14}
        fb_label = "v19b row retained (B_baseline.json)"
    else:
        w5 = json.loads(W5_MANIFEST.read_text())
        fb = {DEBUG_ID: w5["parents"]["incumbent"]["per_parent"][DEBUG_ID]["len"]}
        fb_label = "test: practice incumbent (w5_manifest) standing in for v19b"

    # warm-up on the debug parent 0038, identical to w6_r0_confirm
    p38 = P[DEBUG_ID]
    G3.r0(p38)
    G3.restart(p38, None)
    G3.restart(p38, 1)
    value_lns.improve(p38, [tuple(i) for i in G3.restart(p38, None)[1]], time_limit=2.0, seed=0)
    L.charge("setup: imports + warm-up on practice_0038 (r0, restarts, value_lns 2 s)")
    if a.mode == "eval":
        verify_freeze()
        P.update(read_puzzles_filtered(PUZZLES_CSV, C14, PUZZLES_SHA))
        L.charge("freeze hash verification + filtered c14 read")

    rows_f, prog_f, cache_f = out / "rows.jsonl", out / "programs.jsonl", out / "r0_cache.jsonl"
    done = set()
    if rows_f.exists():
        done = {(r["seed"], r["parent"]) for r in map(json.loads, rows_f.read_text().splitlines()) if r}
    cache = {}
    if cache_f.exists():
        for r in map(json.loads, cache_f.read_text().splitlines()):
            cache[r["parent"]] = r

    pairs = [(s, pid) for s in seeds for pid in ids]              # seeds outermost, IDs in frozen c14 order
    n_run_this_process = 0
    for idx, (s, pid) in enumerate(pairs):
        if (s, pid) in done:
            continue
        proj = a.ceiling + 2 * a.lns + 20.0 + (0.0 if pid in cache else 2 * a.ceiling)
        tot = C.ledger_total(LEDGER)
        if a.mode == "eval" and tot + proj > LAUNCH_LIMIT:
            L.charge(f"STOP before pair {idx} ({pid}, seed {s}): ledger {tot:.1f} + projected {proj:.1f} > "
                     f"{LAUNCH_LIMIT}")
            print(f"stop (budget) before pair {idx}", flush=True)
            break
        now = dt.datetime.now(dt.timezone.utc)
        if a.mode == "eval" and now + dt.timedelta(seconds=1.15 * proj + WALL_MARGIN_S) > DEADLINE:
            L.charge(f"STOP before pair {idx} ({pid}, seed {s}): {now.isoformat()} + 1.15*{proj:.0f} s + "
                     f"{WALL_MARGIN_S:.0f} s margin passes the deadline {DEADLINE.isoformat()}")
            print(f"stop (deadline) before pair {idx}", flush=True)
            break
        mem = mem_available_kb()
        if mem < MIN_MEM_KB:
            L.charge(f"PAUSE before pair {idx} ({pid}, seed {s}): MemAvailable {mem} kB < 4 GiB")
            print(f"pause (memory {mem} kB) before pair {idx}", flush=True)
            break
        p = P[pid]
        first = "R0" if idx % 2 == 0 else "control"                # unchanged pair-index parity rule
        print(f"pair {idx} {pid} seed {s} first={first} mem_kb={mem} ledger={tot:.1f}", flush=True)

        def get_r0():
            if pid in cache:
                return cache[pid], False
            try:
                rec, prog = C.r0_timed(p, a.ceiling)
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
            log = C.control_log(p, s, T)
            L.charge(f"pair {idx} {pid} s{s}: control restarts to matched T={T}")
        else:
            log = C.control_log(p, s, a.ceiling)
            L.charge(f"pair {idx} {pid} s{s}: control restarts to ceiling {a.ceiling} (timed log)")
            r0rec, computed = get_r0()
            T = r0rec["charged"] if r0rec.get("valid") else a.ceiling
        cbest = C.select_prefix(p, log, T)
        r0_valid = bool(r0rec.get("valid")) and idx not in a.fault
        arms = {"R0": (r0rec.get("program") if r0_valid else None),
                "control": (cbest["prog"] if cbest else None)}
        res = {}
        for arm in ([first, "control" if first == "R0" else "R0"]):
            prog = arms[arm]
            if prog is None:
                res[arm] = {"valid": False, "pre_len": fb[pid], "post_len": fb[pid], "fallback": fb_label}
                continue
            try:
                n_pre = check_program(p, prog)
                post, n_post, cpu, wall, flags, st = C.run_lns(p, prog, s, a.lns)
            except Exception as e:
                res[arm] = {"valid": False, "pre_len": fb[pid], "post_len": fb[pid], "fallback": fb_label,
                            "error": repr(e)[:300]}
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
        row = {"pair": idx, "seed": s, "parent": pid, "first": first, "baseline_len": fb[pid],
               "baseline_kind": fb_label, "matched_T": T, "ceiling": a.ceiling, "lns_s": a.lns,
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
                           "log": [{k: v for k, v in e.items() if k != "prog"} for e in log]}}
        row["save_pre"] = row["control"]["pre_len"] - row["R0"]["pre_len"]
        row["save_post"] = row["control"]["post_len"] - row["R0"]["post_len"]
        row["valid"] = row["R0"]["valid"] and row["control"]["valid"]
        with open(rows_f, "a") as f:
            f.write(json.dumps(row) + "\n")
        L.charge(f"pair {idx} {pid} s{s}: bookkeeping", valid=row["valid"], save_post=row["save_post"])
        print(json.dumps({k: row[k] for k in ("pair", "seed", "parent", "first", "save_pre", "save_post", "valid")}
                         | {"R0_post": row["R0"]["post_len"], "ctl_post": row["control"]["post_len"],
                            "base": fb[pid]}), flush=True)
        n_run_this_process += 1
        # harness pause rule: an arm that failed by exception on the first pair run stops the process
        if a.mode == "eval" and idx == 0 and any("error" in row[arm] or (arm == "R0" and row["R0"].get("reason")
                                                 and "Error" in str(row["R0"].get("reason")))
                                                 for arm in ("R0", "control")):
            L.charge("PAUSE after pair 0: arm failed by exception (possible harness bug); coordinator notified")
            print("pause (first-pair exception)", flush=True)
            break
    if a.mode == "test":
        (out / "loaded_sources.json").write_text(json.dumps(loaded_sources(), indent=1) + "\n")


if __name__ == "__main__":
    main()
