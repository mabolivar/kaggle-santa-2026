"""pilot3 N (stem pilot3_retry): no-retry control. Three arms on the SAME anchor width-128 DAG.

  A  original squeeze, existing conditional K=96 retry (rank_pipeline.select)
  N  original squeeze, never retry
  R  R8 rank_schedule.schedule_squeeze, never retry

Opt-in research adapter; it only imports (rank_alloc2x2, rank_pipeline, rank_schedule). Pure helpers (job derivation,
cache keys, classification, paired statistics) are kept free of solver calls so they can be unit tested.
"""
from __future__ import annotations

import hashlib
import random
import subprocess
import time
from pathlib import Path

from .io import Puzzle
from .rank_alloc2x2 import alloc, lns_start_cost
from .rank_baseline import build_pool
from .rank_pipeline import LNS_SECS, select

ARMS = ("A", "N", "R")
CONTRASTS = (("R", "N"), ("N", "A"), ("R", "A"))       # first minus second; negative = first shorter
# modules whose source defines LNS behaviour (value_lns.improve and everything it imports, plus the run_lns wrapper)
LNS_MODULES = ("value_lns", "path_relinking", "verify", "io", "rank_pipeline", "rank_baseline")


# ------------------------------------------------------------------------------------------------ cache keys
def behavior_id(root: Path, rev: str | None = None) -> str:
    """Hash of the sources that define LNS behaviour, from the working tree (rev None) or a git revision."""
    h = hashlib.sha256()
    for m in LNS_MODULES:
        rel = f"src/santa/{m}.py"
        data = (root / rel).read_bytes() if rev is None else subprocess.check_output(["git", "-C", str(root), "show", f"{rev}:{rel}"])
        h.update(m.encode() + b"\0" + data)
    return h.hexdigest()[:16]


def cache_key(puzzle_id: str, sha: str, secs: float, seed: int, behavior: str, config: str = "improve(time_limit,seed)") -> tuple:
    """Everything the owner's reuse rule lists: solver behaviour, puzzle, program hash, LNS configuration, seed, seconds."""
    return (behavior, puzzle_id, sha, config, int(seed), float(secs))


def row_key(row: dict, behavior: str, config: str = "improve(time_limit,seed)") -> tuple:
    return cache_key(row["id"], row["sha"], row["secs"], row["seed"], behavior, config)


def reusable(row: dict) -> bool:
    """A stored row may serve as a measurement only if it is a clean, verified, hash-checked run."""
    return bool(row.get("verified")) and bool(row.get("hash_ok")) and not row.get("lns_errors") and "retained" in row


# --------------------------------------------------------------------------------------------------- arms
def build_arms(puzzle: Puzzle) -> dict:
    """Build the anchor 128 pool once; allocate with squeeze and R8; build the 96 pool only if squeeze is not an exact
    fit (the retry A may need). Logical pre-LNS CPU is charged as if each arm ran alone:
    A = b128 + squeeze + (b96 + squeeze96 if retry), N = b128 + squeeze, R = b128 + R8."""
    t = {}
    c0 = time.process_time()
    pool128 = build_pool(puzzle, "anchor", 128)
    t["b128"] = time.process_time() - c0
    sq = alloc(puzzle, pool128, "cur")
    r8 = alloc(puzzle, pool128, "r8")
    sq96, pool96 = None, None
    triggered = (not sq.get("ok")) or sq.get("exact_fit") is not True
    if triggered:
        c1 = time.process_time()
        pool96 = build_pool(puzzle, "anchor", 96)
        t["b96"] = time.process_time() - c1
        sq96 = alloc(puzzle, pool96, "cur")
    selA = select(sq, sq96)
    pre = arm_precpu(t, sq, r8, sq96)
    arms = {
        "A": dict(prog=selA["prog"], sha=selA["sha"], physical=selA.get("physical"), chosen=selA["chosen"], retry=selA["retry_outcome"],
                  triggered=selA["triggered"], pre=pre["A"]),
        "N": dict(prog=sq.get("prog"), sha=sq.get("sha"), physical=sq.get("physical"), chosen="128", retry="never", triggered=triggered, pre=pre["N"]),
        "R": dict(prog=r8.get("prog"), sha=r8.get("sha"), physical=r8.get("physical"), chosen="128", retry="never",
                  triggered=(not r8.get("ok")) or r8.get("exact_fit") is not True, pre=pre["R"]),
    }
    for a, row in (("A", None), ("N", sq), ("R", r8)):
        arms[a]["alloc_ok"] = (arms[a]["prog"] is not None) if row is None else bool(row.get("ok") and row.get("prog") is not None)
    arms["N"].update(exact=sq.get("exact_fit"), rebuilds=sq.get("rebuilds"), closure=sq.get("closure"), peak=sq.get("peak"), failed=not sq.get("ok"))
    arms["R"].update(exact=r8.get("exact_fit"), rebuilds=r8.get("rebuilds"), closure=r8.get("closure"), peak=r8.get("peak"),
                     failed=bool(r8.get("failed")) or not r8.get("ok"), r8_used=r8.get("r8_used"))
    chosen = sq96 if selA["chosen"] == "96" else sq
    arms["A"].update(exact=chosen.get("exact_fit") if chosen else None, rebuilds=chosen.get("rebuilds") if chosen else None,
                     closure=chosen.get("closure") if chosen else None, peak=chosen.get("peak") if chosen else None,
                     failed=not (sq.get("ok")) or (sq96 is not None and not sq96.get("ok")))
    for a, row in arms.items():
        row["start_cost"] = lns_start_cost(puzzle, row["prog"]) if row["prog"] else None
    return dict(build_cpu=t, arms=arms, virtual128=len(pool128.defs), len128_sq=sq.get("physical"), len96_sq=(sq96 or {}).get("physical"),
                sha128_sq=sq.get("sha"), sha128_r8=r8.get("sha"))


def arm_precpu(t: dict, sq: dict, r8: dict, sq96: dict | None) -> dict:
    """Logical pre-LNS CPU per arm, charged as if the arm had run alone."""
    base = t["b128"]
    a = base + sq["cpu_alloc"] + (t.get("b96", 0.0) + sq96["cpu_alloc"] if sq96 is not None else 0.0)
    return {"A": a, "N": base + sq["cpu_alloc"], "R": base + r8["cpu_alloc"]}


# ---------------------------------------------------------------------------------------------- LNS budgets
def equal_secs(pre: dict, base: float = LNS_SECS) -> dict:
    """Matched total CPU: budget = max pre-LNS CPU over arms + base; arm LNS = budget - own pre; quantised to 0.5 s
    (so timer noise cannot split identical jobs). No cap (manifest rule)."""
    arms = {a: p for a, p in pre.items() if p is not None}
    mx = max(arms.values())
    return {a: base + round((mx - p) * 2) / 2 for a, p in arms.items()}


def derive_jobs(arms: dict, seeds=(0, 1), base: float = LNS_SECS) -> dict:
    """key (sha, secs, seed) -> dict(prog, users). Arms without a legal program are skipped (reported as failures)."""
    live = {a: r for a, r in arms.items() if r.get("prog") is not None and r.get("alloc_ok", True)}
    eq = equal_secs({a: r["pre"] for a, r in live.items()}, base)
    jobs: dict = {}
    for a, r in live.items():
        for seed in seeds:
            for kind, secs in (("ident", base), ("equal", eq[a])):
                j = jobs.setdefault((r["sha"], float(secs), seed), dict(sha=r["sha"], secs=float(secs), seed=seed, prog=r["prog"], users=[]))
                j["users"].append((a, kind))
    return dict(jobs=jobs, equal_secs=eq)


def split_jobs(pid: str, jobs: dict, cache: dict, behavior: str) -> tuple[list, list]:
    """Partition jobs into (cached, to-measure) using the full cache key (never sha alone)."""
    cached, todo = [], []
    for key, j in jobs.items():
        hit = cache.get(cache_key(pid, j["sha"], j["secs"], j["seed"], behavior))
        (cached if hit is not None else todo).append((key, j, hit))
    return cached, todo


# ------------------------------------------------------------------------------------------ classification
def dag_hash(puzzle: Puzzle, prog) -> str:
    from .rank_schedule import recover_dag
    nd, _ = recover_dag(puzzle, [tuple(i) for i in prog])
    return hashlib.sha256(repr(sorted((v, d) for v, d in nd.items())).encode()).hexdigest()[:12]


def input_class(sha_x: str, sha_y: str, dag_x: str, dag_y: str) -> str:
    if sha_x == sha_y:
        return "unchanged"
    return "reordering" if dag_x == dag_y else "replacement"


# --------------------------------------------------------------------------------------------- statistics
def boot(d, n=2000, seed=0):
    rng = random.Random(seed)
    sums = sorted(sum(rng.choice(d) for _ in d) for _ in range(n))
    return sums[int(0.025 * n)], sums[int(0.975 * n)]


def summarize(d: list, ids: list) -> dict:
    """Paired per-puzzle deltas (first minus second)."""
    if not d:
        return dict(n=0)
    bw = min(range(len(d)), key=lambda i: d[i])
    bl = max(range(len(d)), key=lambda i: d[i])
    lo, hi = boot(d)
    return dict(n=len(d), sum=sum(d), W=sum(x < 0 for x in d), T=sum(x == 0 for x in d), L=sum(x > 0 for x in d), lo=lo, hi=hi,
                drop_largest_win=sum(d) - d[bw] if d[bw] < 0 else sum(d), best=(ids[bw], d[bw]), worst=(ids[bl], d[bl]))


def advance(eq_RN: dict, new_invalid_R: int) -> dict:
    """Frozen literal reading of the plan's advance rule. 'R beats N at matched total CPU' = sum(R-N) < 0 and wins > losses;
    'favourable after removing the largest win' = remaining sum < 0; 'no new invalid rows' = zero invalid/unverified/failed R rows."""
    c1 = eq_RN.get("n", 0) > 0 and eq_RN["sum"] < 0 and eq_RN["W"] > eq_RN["L"]
    c2 = eq_RN.get("n", 0) > 0 and eq_RN["drop_largest_win"] < 0
    c3 = new_invalid_R == 0
    return dict(beats=c1, after_drop=c2, no_invalid=c3, advance=bool(c1 and c2 and c3))
