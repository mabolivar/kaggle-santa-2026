"""C pilot: conditional pool-96 retry followed by identical value-set LNS, on two construction arms.

Opt-in research adapter; no core code changed. Stages are kept as separate records so the exact input and output of
each stage is preserved:  build128 -> (retry96 only if the 128 allocation was not an exact fit) -> select -> LNS.
Construction is deterministic, so it is run once per (puzzle, arm) and reused by both LNS seeds (CPU is charged to
each paired seed row).
"""
from __future__ import annotations

import time

from .io import Puzzle
from .rank_baseline import psha, replay_ok, run_control
from .value_lns import improve

LNS_SECS = 10.0
MATCH_CAP = 30.0       # predeclared: matched-CPU extra LNS time is capped at 30 s


def select(r128: dict, r96: dict | None) -> dict:
    """Pure selection rule on run_control rows.
    triggered = the 128 allocation was not an exact fit (exact_fit is not True) or the 128 run failed.
    Keep the shorter valid program; ties keep the 128 program (earlier build). Returns the stage decision."""
    triggered = (not r128.get("ok")) or (r128.get("exact_fit") is not True)
    cands = [("128", r128)]
    if triggered and r96 is not None:
        cands.append(("96", r96))
    valid = [(k, r) for k, r in cands if r.get("ok") and r.get("prog") is not None]
    if not valid:
        return dict(triggered=triggered, chosen=None, retry_outcome="no-valid-program", prog=None, sha=None)
    k, best = min(valid, key=lambda kr: (kr[1]["physical"], kr[0] != "128"))
    outcome = "not-triggered"
    if triggered:
        if r96 is None or not r96.get("ok"):
            outcome = "retry-failed" if r96 is not None else "retry-missing"
        elif not r128.get("ok"):
            outcome = "retry-rescued"
        elif r96["physical"] < r128["physical"]:
            outcome = "retry-better"
        elif r96["physical"] == r128["physical"]:
            outcome = "retry-tie"
        else:
            outcome = "retry-worse"
    return dict(triggered=triggered, chosen=k, retry_outcome=outcome, prog=best["prog"], sha=best["sha"],
                physical=best["physical"])


def build_arm(puzzle: Puzzle, arm: str, K1: int = 128, K2: int = 96) -> dict:
    """Stage record for one arm: before retry, retry, selected program (with hashes and CPU/wall per stage)."""
    w0 = time.time()
    r128 = run_control(puzzle, arm, K1)
    r128["wall"] = time.time() - w0
    r96 = None
    if (not r128.get("ok")) or r128.get("exact_fit") is not True:
        w1 = time.time()
        r96 = run_control(puzzle, arm, K2)
        r96["wall"] = time.time() - w1
    sel = select(r128, r96)
    return dict(arm=arm, r128=r128, r96=r96, sel=sel,
                cpu_construct=r128["cpu"] + (r96["cpu"] if r96 else 0.0),
                wall_construct=r128["wall"] + (r96["wall"] if r96 else 0.0))


def run_lns(puzzle: Puzzle, prog, expect_sha: str, secs: float, seed: int) -> dict:
    """LNS from exactly `prog`. Verifies the entering hash equals the selected program's hash."""
    prog = [tuple(i) for i in prog]
    entering = psha(prog)
    c0, w0 = time.process_time(), time.time()
    st: dict = {}
    res = improve(puzzle, [prog], time_limit=secs, seed=seed, stats=st)
    cpu, wall = time.process_time() - c0, time.time() - w0
    ok = replay_ok(puzzle, res)
    return dict(entering_sha=entering, hash_ok=entering == expect_sha, before=len(prog), after=len(res),
                verified=ok, cpu=cpu, wall=wall, final_sha=psha(res), lns_errors=st.get("errors", 0),
                prog=[list(i) for i in res])


def matched_secs(cpu_own: float, cpu_other: float, base: float = LNS_SECS, cap: float = MATCH_CAP) -> float:
    """Predeclared rule: the arm with the cheaper construction gets the cost difference added to its LNS time,
    capped; the costlier arm keeps `base`."""
    return base + min(max(cpu_other - cpu_own, 0.0), cap)
