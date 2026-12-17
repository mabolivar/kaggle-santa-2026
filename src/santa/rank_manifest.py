"""R0 shared contract for the pairwise-ranking / DAgger research wave (opt-in; no core code changed).

Everything every R-worker must agree on lives here, so that their records join:

* ``canonical`` / ``chash``: canonical JSON serialisation and sha256 hashes (first 16 hex chars).
* ``state_recipe`` / ``state_hash``: the semantic snapshot of a split_beam ``Pool`` immediately before a
  commitment (starts, limit, K, ordered definitions, positions, last-use stamps, remaining targets).
  Caches (``memo``, ``e1``, numpy arrays) are excluded.
* ``run_loop``: a mirror of ``pulse_sbalt.construct_alt`` (which itself mirrors ``split_beam.construct``) with a
  ``hook`` called at every *decision round* (rounds where the chosen target's price c > 1, i.e. the rounds U7
  counts as ``rounds_alt``).  The hook may observe, snapshot (deep-copy) or force the committed action.
  With no hook it reproduces ``construct_alt`` (and, for nalt=1, ``split_beam.construct``) definition for
  definition (tests/test_rank_manifest.py).
* ``pilot_state_indices``: the frozen rule for which four decision rounds per puzzle are sampled.
* ``Row`` helpers: ``make_row`` / ``validate_row`` for the shared JSONL schema (schema version 1).

Snapshots are taken on the **anchor trajectory** (K=128, nalt=1: split_beam's own plan every round).  An
executable recipe for a snapshot is ``{"puzzle", "trajectory": "anchor", "K": 128, "decision": d}``: replay
``run_loop`` to decision ``d`` (deterministic) and check ``state_hash``.
"""
from __future__ import annotations

import copy
import hashlib
import json
import time
from typing import Any, Callable

from .io import Puzzle
from .pulse_sbalt import CpuCap, alternatives, fixture_for, select_window
from .split_beam import Pool, materialise, plan_target

SCHEMA_VERSION = 1
QUANTILES = (1, 3, 5, 7)          # decision index = floor(q * D / 8) for q in QUANTILES (D = #decision rounds)


# --------------------------------------------------------------------------------------------- hashing
def _norm(o: Any) -> Any:
    if isinstance(o, dict):
        return {str(k): _norm(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_norm(x) for x in o]
    if isinstance(o, (set, frozenset)):
        return sorted(_norm(x) for x in o)
    if hasattr(o, "item"):            # numpy scalar
        return o.item()
    return o


def canonical(o: Any) -> str:
    return json.dumps(_norm(o), sort_keys=True, separators=(",", ":"))


def chash(o: Any) -> str:
    return hashlib.sha256(canonical(o).encode()).hexdigest()[:16]


def state_recipe(pool: Pool, rem) -> dict:
    """Semantic pool state before a commitment. Ordered defs carry the allocation history."""
    defs = [[v, d[0], d[1], d[2]] for v, d in sorted(pool.defs.items(), key=lambda kv: pool.pos[kv[0]])]
    return {"starts": sorted(pool.starts), "L": pool.L, "K": pool.K, "defs": defs,
            "V": sorted([v, s] for v, s in pool.V.items()), "stamp": pool.stamp, "rem": sorted(rem)}


def state_hash(pool: Pool, rem) -> str:
    return chash(state_recipe(pool, rem))


def candidates_hash(actions: list) -> str:
    """Hash of an ordered candidate set; each action is a canonical list of (value, op, a, b) definitions."""
    return chash([[list(x) for x in a] for a in actions])


def action_defs(pool: Pool, steps=None, defs=None) -> list:
    """Canonical new-definition list of an action, computed on a throw-away copy of the pool."""
    p = copy.deepcopy(pool)
    new: list = []
    if steps is not None:
        new = materialise(p, steps)
    else:
        for r, op, a, b in defs:
            p.add(r, (op, a, b), new)
    return [[v, *p.defs[v]] for v in new]


# --------------------------------------------------------------------------------------------- the loop
class Decision:
    """What the hook sees at a decision round (before any alternative generation)."""

    def __init__(self, index, pool, rem, t, steps, c, prices, puzzle, params):
        self.index, self.pool, self.rem, self.t, self.steps, self.c = index, pool, rem, t, steps, c
        self.prices, self.puzzle, self.params = prices, puzzle, params

    def snapshot(self) -> dict:
        return {"pool": copy.deepcopy(self.pool), "rem": set(self.rem), "index": self.index,
                "state": state_hash(self.pool, self.rem)}


def run_loop(puzzle: Puzzle, K: int = 128, nalt: int = 1, mode: str = "exact", window: int = 3,
             width: int = 8, pwidth: int = 2, depth: int = 10, beta: float = 7.0, awidth: int = 8,
             slack: int = 2, hook: Callable | None = None, pool: Pool | None = None, rem=None,
             start_index: int = 0, stats: dict | None = None, cpu_cap: float | None = None,
             stop_at: int | None = None):
    """Mirror of pulse_sbalt.construct_alt with a decision hook.

    hook(dec: Decision) -> None (proceed normally) or a forced action:
        {"steps": <plan_target steps>}  materialise exactly that plan, or
        {"defs": [(value, op, a, b), ...]}  add those definitions in order.
      Forced actions skip alternative selection for that round.
    pool/rem/start_index resume from a snapshot (deep-copy it first if it must be reused).
    stop_at: return (pool, rem, Decision) at the start of that decision index without committing.
    Returns (pool, rem, None) when finished.
    """
    t0 = time.process_time()
    params = dict(K=K, nalt=nalt, mode=mode, window=window, width=width, pwidth=pwidth, depth=depth,
                  beta=beta, awidth=awidth, slack=slack)
    if pool is None:
        pool = Pool(puzzle, K)
        rem = set(puzzle.targets) - pool.starts
    targets = frozenset(puzzle.targets)
    st = stats if stats is not None else {}
    for k in ("rounds", "rounds_alt", "rounds_dev", "forced"):
        st.setdefault(k, 0)
    di = start_index
    while rem:
        if cpu_cap is not None and time.process_time() - t0 > cpu_cap:
            raise CpuCap(puzzle.id)
        if pool.dirty:
            pool.build()
        prices = []
        for t in sorted(rem):
            c, steps = plan_target(pool, t, width=pwidth, depth=depth, beta=beta, nprod=3)
            prices.append((c, t, steps))
        c, t, steps = min(prices, key=lambda x: (x[0], x[1]))
        if c > 1 and width > pwidth:
            c2, s2 = plan_target(pool, t, width=width, depth=depth, beta=beta)
            if s2 is not None and c2 < c:
                c, steps = c2, s2
        if steps is None:
            s0 = min(pool.starts)
            new: list = []
            for v, d in ((1, ("/", s0, s0)), (2, ("+", 1, 1)), (4, ("+", 2, 2))):
                if v not in pool.V:
                    pool.add(v, d, new)
                    new.append(v)
                    break
            if new:
                pool.touch(new)
                continue
            depth *= 2
            if depth > 80:
                raise RuntimeError(f"{puzzle.id}: no plan for {t}")
            pool.memo = {}
            continue
        st["rounds"] += 1
        chosen_new = None
        forced = None
        if c > 1:
            st["rounds_alt"] += 1
            dec = Decision(di, pool, rem, t, steps, c, prices, puzzle, params)
            if stop_at is not None and di == stop_at:
                return pool, rem, dec
            if hook is not None:
                forced = hook(dec)
            di += 1
            if forced is None and nalt > 1:
                order = [t]
                lists = {t: alternatives(pool, t, steps, nalt, targets, awidth, depth, beta, slack)}
                if window > 1:
                    for cu, u, su in sorted(prices, key=lambda x: (x[0], x[1])):
                        if len(order) >= window:
                            break
                        if u == t or su is None:
                            continue
                        if cu > 1 and width > pwidth:
                            c2, s2 = plan_target(pool, u, width=width, depth=depth, beta=beta)
                            if s2 is not None and c2 < cu:
                                su = s2
                        lu = alternatives(pool, u, su, nalt, targets, awidth, depth, beta, slack)
                        if lu[0][1] and lu[0][1][-1][0] == u:
                            order.append(u)
                            lists[u] = lu
                if len(lists[t]) > 1:
                    opt, info = select_window(fixture_for(pool, puzzle, lists), order, mode)
                    anchor_src = sum(len(lists[g]) for g in sorted(lists) if g < t)
                    if opt.src != anchor_src:
                        chosen_new = opt.steps
                        st["rounds_dev"] += 1
        if forced is not None:
            st["forced"] += 1
            new = []
            if "steps" in forced:
                new = materialise(pool, forced["steps"])
            else:
                for r, op, a, b in forced["defs"]:
                    pool.add(r, (op, a, b), new)
        elif chosen_new is None:
            new = materialise(pool, steps)
        else:
            new = []
            for r, op, a, b in chosen_new:
                pool.add(r, (op, a, b), new)
        used = set(new) | {t}
        for v in list(new):
            d = pool.defs[v]
            used.update(x for x in (d[1], d[2]) if x in pool.V)
        pool.touch(used)
        rem -= set(new)
        rem.discard(t)
    return pool, rem, None


def pilot_state_indices(D: int) -> list[int]:
    """Frozen sampling rule: four decision rounds spread over construction (distinct, sorted)."""
    if D <= 0:
        return []
    return sorted({min(D - 1, (q * D) // 8) for q in QUANTILES})


def snapshot_at(puzzle: Puzzle, decision: int, K: int = 128) -> dict:
    """Executable recipe -> snapshot on the anchor trajectory (K, nalt=1)."""
    pool, rem, dec = run_loop(puzzle, K=K, nalt=1, stop_at=decision)
    if dec is None:
        raise ValueError(f"{puzzle.id}: decision {decision} not reached")
    return {"pool": pool, "rem": rem, "dec": dec, "index": decision, "state": state_hash(pool, rem)}


def continue_from(puzzle: Puzzle, snap: dict, forced: dict | None = None, **kw):
    """Fork: deep-copy a snapshot, force (or not) its first commitment, finish with run_loop(**kw).
    Default continuation is the anchor (nalt=1); pass nalt=8 etc. for a U7-exact continuation."""
    pool = copy.deepcopy(snap["pool"])
    rem = set(snap["rem"])
    first = {"done": False}

    def h(dec):
        if not first["done"]:
            first["done"] = True
            return forced
        return None

    pool, rem, _ = run_loop(puzzle, pool=pool, rem=rem, start_index=snap["index"], hook=h, **kw)
    return pool


# --------------------------------------------------------------------------------------------- rows
REQUIRED = ("v", "manifest", "puzzle", "split", "policy", "iteration", "state", "task", "action", "candidates",
            "witness", "features", "teacher", "scope", "units", "lb", "ub", "status", "continuation", "cpu_s",
            "seed", "verified")
STATUSES = ("optimal", "bounded", "observed", "unknown", "infeasible", "invalid", "tie")
TASKS = ("plan", "group", "physical", "proof")


def make_row(**kw) -> dict:
    row = {"v": SCHEMA_VERSION}
    row.update(kw)
    validate_row(row)
    return row


def validate_row(row: dict) -> None:
    missing = [k for k in REQUIRED if k not in row]
    if missing:
        raise ValueError(f"row missing {missing}")
    if row["v"] != SCHEMA_VERSION:
        raise ValueError("schema version")
    if row["status"] not in STATUSES:
        raise ValueError(f"status {row['status']!r} not in {STATUSES}")
    if row["task"] not in TASKS:
        raise ValueError(f"task {row['task']!r} not in {TASKS}")
    lb, ub = row["lb"], row["ub"]
    if lb is not None and ub is not None and lb > ub:
        raise ValueError("lb > ub")
    if row["status"] == "optimal" and (lb is None or ub is None or lb != ub):
        raise ValueError("optimal needs lb == ub")
    if row["status"] == "observed" and row["lb"] is not None:
        raise ValueError("observed (empirical rollout) rows carry ub only; lb must be null")
    if row["status"] == "unknown" and row["lb"] is not None and row.get("lb_source") is None:
        raise ValueError("unknown (interrupted) rows may carry lb only with an independent lb_source")


def strict_preference(a: dict, b: dict) -> int | None:
    """Certified comparison of two rows of the same state/task/candidates/teacher/scope/units/continuation.
    Returns -1 if a strictly better (UB(a) < LB(b)), +1 if b strictly better, 0 for a certified tie, None if
    unresolved. Observed rows never yield certified preferences (use empirical datasets for those)."""
    keys = ("state", "task", "candidates", "teacher", "scope", "units", "continuation", "puzzle", "policy")
    if any(a[k] != b[k] for k in keys):
        raise ValueError("rows not comparable")
    if a["status"] == "observed" or b["status"] == "observed":
        return None
    if a["ub"] is not None and b["lb"] is not None and a["ub"] < b["lb"]:
        return -1
    if b["ub"] is not None and a["lb"] is not None and b["ub"] < a["lb"]:
        return 1
    if a["status"] == b["status"] == "optimal" and a["ub"] == b["ub"]:
        return 0
    return None


def read_rows(path) -> list[dict]:
    rows = []
    with open(path) as fh:
        for line in fh:
            if line.strip():
                r = json.loads(line)
                validate_row(r)
                rows.append(r)
    return rows
