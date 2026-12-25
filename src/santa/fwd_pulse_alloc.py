"""Forward Pulse, unit U5: allocation, replay and result record.

A relaxed program is a list of value-level writes ``(op, x, y, r)`` meaning ``r = x op y`` with unlimited
registers. ``allocate`` turns it into a 48-register physical program with the frozen allocator
``rank_schedule.schedule_squeeze`` (docs/plans/w4_manifest.json -> allocator) and replays it with
``verify.check_program``. ``run`` drives ``fwd_pulse.search`` under one CPU cap that includes allocation.
"""
from __future__ import annotations

import hashlib
import json
import time

from .rank_schedule import schedule_squeeze
from .verify import check_program

CHECKPOINTS = (1.0, 30.0, 300.0)
ALLOC_SHARE = 0.25          # allocate intermediate incumbents only while allocation CPU <= this share of elapsed
SEARCH_SHARE = 0.95         # share of the cap handed to the search; the rest is reserved for final allocation


def program_sha(program) -> str:
    return hashlib.sha256(json.dumps([list(i) for i in program]).encode()).hexdigest()


def defs_pos(puzzle, relaxed_program):
    """defs[v] = (op, x, y), pos[v] = index of v's first write (the inputs schedule_squeeze expects)."""
    starts = set(puzzle.starting_values)
    defs, pos = {}, {}
    for i, (op, x, y, r) in enumerate(relaxed_program):
        if r in starts or r in defs:
            continue
        defs[r] = (op, x, y)
        pos[r] = i
    return defs, pos


def allocate(puzzle, relaxed_program):
    """-> (physical program or None, info). The program is replayed; info['U'] is its length."""
    info: dict = {"relaxed_len": len(relaxed_program)}
    c0 = time.process_time()
    try:
        defs, pos = defs_pos(puzzle, relaxed_program)
        sinfo: dict = {}
        prog = schedule_squeeze(puzzle, defs, pos, sinfo)
        info["alloc"] = {k: sinfo.get(k) for k in ("used", "base_exact", "base_len", "new_exact", "new_len",
                                                   "peak_new", "failed") if k in sinfo}
        if prog is None:
            info.update(ok=False, error="no program")
            return None, info
        prog = [tuple(i) for i in prog]
        info["U"] = check_program(puzzle, prog)
        info["ok"] = True
        return prog, info
    except Exception as e:      # noqa: BLE001 - an allocation/replay failure is a recorded outcome
        info.update(ok=False, error=repr(e)[:200])
        return None, info
    finally:
        info["cpu_s"] = time.process_time() - c0


def _prunes(stats: dict) -> dict:
    out = {k: v for k, v in stats.items() if "prune" in k or k.startswith("cut") or k.startswith("dom")}
    return out


def run(puzzle, cap_s, *, checkpoints=CHECKPOINTS, search=None, **search_kwargs) -> dict:
    """Run the forward Pulse search on ``puzzle`` and return the result record (U5).

    CPU (``time.process_time``) of setup, search and allocation counts against ``cap_s``."""
    if search is None:
        from .fwd_pulse import search
    c0 = time.process_time()
    best = {"U": None, "prog": None}
    events: list[tuple[float, int]] = []        # (cpu_s at replay, best replayed U)
    alloc_cpu = [0.0]
    pending = [None]

    def alloc_now(rp):
        prog, info = allocate(puzzle, rp)
        alloc_cpu[0] += info["cpu_s"]
        if prog is not None and (best["U"] is None or info["U"] < best["U"]):
            best["U"], best["prog"] = info["U"], prog
            events.append((time.process_time() - c0, info["U"]))
        return prog

    def on_incumbent(program, U):
        el = time.process_time() - c0
        if alloc_cpu[0] <= ALLOC_SHARE * el or best["U"] is None:
            pending[0] = None
            alloc_now(list(program))
        else:
            pending[0] = list(program)

    res = search(frozenset(puzzle.starting_values), frozenset(puzzle.targets), puzzle.value_limit,
                 cap_s=cap_s * SEARCH_SHARE, on_incumbent=on_incumbent, **search_kwargs)
    for rp in (pending[0], res.program if res.program else None):
        if rp:
            alloc_now(list(rp))
    cpu = time.process_time() - c0
    L = res.L
    tag = "proved" if (best["U"] is not None and L is not None and best["U"] == L) else "best within T"
    stats = dict(res.stats or {})
    cps = {}
    for cp in checkpoints:
        us = [u for t, u in events if t <= cp]
        cps[str(cp)] = min(us) if us else None
    prog_json = [list(i) for i in best["prog"]] if best["prog"] else None
    return dict(
        id=puzzle.id, scope="suffix" if "@" in puzzle.id else "whole",
        U=best["U"], relaxed_U=res.U, L=L, tag=tag, program=prog_json,
        replay_sha256=program_sha(best["prog"]) if best["prog"] else None,
        cpu_s=round(cpu, 3), alloc_cpu_s=round(alloc_cpu[0], 3), cap_s=cap_s,
        expansions=stats.get("expansions", stats.get("expanded")),
        prunes=_prunes(stats), stats=stats,
        trace=[dict(cpu_s=round(t, 3), U=u) for t, u in events],
        search_trace=[list(x) for x in (res.trace or [])],
        checkpoints=cps,
    )
