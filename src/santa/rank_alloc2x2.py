"""S pilot2 (stem rank_alloc2x2): the 2x2 allocation comparison {anchor, U7 exact} x {squeeze, R8 schedule_squeeze}.

Opt-in research adapter; no core solver file is changed. C's `rank_pipeline` helpers (selection rule, LNS wrapper)
are reused by import. The width-128 pool of a constructor is built once and BOTH allocation policies are applied
to that identical pool; the width-96 pool (retry) is built once per constructor and only if some policy needs it.
"""
from __future__ import annotations

import time

from .io import Puzzle
from .path_relinking import closure
from .rank_baseline import build_pool, psha
from .rank_physical import rebuilds
from .rank_pipeline import MATCH_CAP, LNS_SECS, select
from .rank_schedule import schedule_squeeze
from .verify import check_program
from .virtual_registers import squeeze

ARMS = {"anchor": "anchor", "exact": "exact"}
POLICIES = ("cur", "r8")
CELLS = {"A": ("anchor", "cur"), "B": ("anchor", "r8"), "C": ("exact", "cur"), "D": ("exact", "r8")}


def occupancy_peak(puzzle: Puzzle, prog) -> int:
    """Max registers occupied at the moment a destination is taken (live values after this step's last reads, plus
    the destination). Mirrors ``rank_physical.peak_live`` on emitted programs, but also defined for rebuild programs."""
    regs = [None] * puzzle.registers           # register -> version id
    vals = {}                                  # version -> value
    last = {}                                  # version -> last read step
    birth = {}
    ver = 0
    for k, v in enumerate(puzzle.starting_values):
        regs[k] = ver
        vals[ver] = v
        birth[ver] = -1
        ver += 1
    seq = []
    for i, (op, a, b, d) in enumerate(prog):
        ra, rb = regs[a], regs[b]
        last[ra] = i
        last[rb] = i
        x, y = vals[ra], vals[rb]
        vals[ver] = {"+": x + y, "-": x - y, "*": x * y, "/": x // y}[op]
        regs[d] = ver
        birth[ver] = i
        seq.append(ver)
        ver += 1
    end = len(prog)
    tset = set(puzzle.targets)
    for r in regs:
        if r is not None and vals[r] in tset:      # target values stay live to the end
            last[r] = end
    peak = 0
    for i in range(len(prog)):
        live = sum(1 for x, l in last.items() if birth[x] < i < l)
        peak = max(peak, live + 1)
    return peak


def alloc(puzzle: Puzzle, pool, policy: str) -> dict:
    """Allocate a built pool under one policy. Returns a run_control-shaped row (ok, exact_fit, physical, prog, sha, cpu)
    plus R8 failure flags. Never raises."""
    c0 = time.process_time()
    info: dict = {}
    try:
        if policy == "cur":
            prog = squeeze(puzzle, pool.defs, pool.pos, info)
            exact = info.get("exact_fit")
            failed = False
            failure = None
        elif policy == "r8":
            prog = schedule_squeeze(puzzle, pool.defs, pool.pos, info)
            exact = info.get("new_exact")
            failed = bool(info.get("failed"))
            failure = info.get("failure")
        else:
            raise ValueError(policy)
        if prog is not None:
            check_program(puzzle, prog)
    except Exception as e:  # noqa: BLE001
        return dict(ok=False, err=repr(e)[:200], cpu_alloc=time.process_time() - c0, policy=policy)
    r = dict(ok=prog is not None, policy=policy, virtual=len(pool.defs), exact_fit=exact, cpu_alloc=time.process_time() - c0,
             failed=failed, failure=failure, closure=info.get("values") if policy == "cur" else info.get("closure"))
    if prog is not None:
        r.update(physical=len(prog), prog=[list(i) for i in prog], sha=psha(prog), rebuilds=rebuilds(puzzle, prog),
                 peak=occupancy_peak(puzzle, prog))
        if policy == "r8":
            r.update(r8_used=info.get("used"), r8_peak_new=info.get("peak_new"), r8_order=info.get("order_name"))
    else:
        r["err"] = "allocation failed"
    return r


def build_constructor(puzzle: Puzzle, arm: str) -> dict:
    """128 pool once, both policies on it; the 96 pool once if any policy's 128 result is not an exact fit.
    Returns {pool_cpu: {128, 96}, alloc: {(K, policy): row}, sel: {policy: select-row}, cpu_pre: {policy: ...}}."""
    out: dict = {"arm": arm, "build_cpu": {}, "rows": {}, "sel": {}, "cpu_pre": {}}
    c0 = time.process_time()
    pool128 = build_pool(puzzle, arm, 128)
    out["build_cpu"]["128"] = time.process_time() - c0
    out["virtual128"] = len(pool128.defs)
    rows128 = {pol: alloc(puzzle, pool128, pol) for pol in POLICIES}
    need96 = any((not r.get("ok")) or r.get("exact_fit") is not True for r in rows128.values())
    rows96: dict = {}
    if need96:
        c1 = time.process_time()
        pool96 = build_pool(puzzle, arm, 96)
        out["build_cpu"]["96"] = time.process_time() - c1
        for pol in POLICIES:
            r128 = rows128[pol]
            if (not r128.get("ok")) or r128.get("exact_fit") is not True:
                rows96[pol] = alloc(puzzle, pool96, pol)
    for pol in POLICIES:
        r128, r96 = rows128[pol], rows96.get(pol)
        s = select(r128, r96)
        out["rows"][pol] = {"128": r128, "96": r96}
        out["sel"][pol] = s
        pre = out["build_cpu"]["128"] + r128["cpu_alloc"]
        if r96 is not None:
            pre += out["build_cpu"]["96"] + r96["cpu_alloc"]
        out["cpu_pre"][pol] = pre
    return out


def lns_secs(own_pre: float, max_pre: float, base: float = LNS_SECS, cap: float = MATCH_CAP) -> float:
    """Equal end-to-end CPU: total = max_pre + base; this cell's LNS = total - own_pre, capped at base + cap; quantised to 0.5 s."""
    extra = min(max(max_pre - own_pre, 0.0), cap)
    return base + round(extra * 2) / 2         # quantised to 0.5 s so timer noise cannot split identical jobs


def lns_start_cost(puzzle: Puzzle, prog) -> int:
    """The cost value value_lns.improve starts from: the number of reachable definitions of the program (rebuild
    writes collapse to one definition), computed independently of LNS internals."""
    from .rank_schedule import recover_dag
    nd, _ = recover_dag(puzzle, [tuple(i) for i in prog])
    return len(nd)
