"""R8 rank_schedule: pressure-aware scheduling on a frozen arithmetic DAG (opt-in research adapter).

The DAG (recipes, dependencies, starts, outputs, overwrite semantics of ``path_relinking.emit``) is held fixed.
Only the topological *order* changes. ``virtual_registers.squeeze`` tries three orders (kahn / targets / sorted) with
exact last-use emission and otherwise falls back to Belady with rebuilds. ``schedule_squeeze`` adds pressure-aware
orders in front of that fallback and keeps the existing squeeze result as an upper bound, so it can never be longer
than ``squeeze``.

Pieces
------
* ``dag_hash``: sha256 of the sorted recipe table (value, op, a, b), starts and targets.
* ``recover_dag``: pre-allocation definitions from a *physical* program (``path_relinking.lift``). A rebuilt value
  has the same recipe as its first production, so the lifted table is the whole closure.
* ``pressure_orders``: deterministic min-delta list scheduling, a Sethi-Ullman-style depth-first order and a
  bounded number of seeded randomised restarts; every order is topological. Peaks are ``rank_physical.peak_live``.
* ``peak_lower_bound``: certificate for "no topological order fits without rebuilds" (a miss that is *proved*).
* ``schedule_squeeze``: the allocator under test; ``info`` carries peaks, fit order and the verdict.
"""
from __future__ import annotations

import hashlib
import json
import random
import time

from .io import Program, Puzzle
from .path_relinking import closure, emit, kahn_order, lift
from .rank_physical import peak_live, rebuilds, realise_orders
from .verify import check_program
from .virtual_registers import belady, squeeze

DEFAULT_RESTARTS = 40          # frozen: seeded randomised restarts per DAG
DEFAULT_SEED = 0


# ------------------------------------------------------------------------------------------------ graph
def dag_hash(puzzle: Puzzle, nd: dict) -> str:
    rec = {"starts": list(puzzle.starting_values), "targets": list(puzzle.targets), "regs": puzzle.registers,
           "defs": sorted([v, d[0], d[1], d[2]] for v, d in nd.items())}
    return hashlib.sha256(json.dumps(rec, separators=(",", ":")).encode()).hexdigest()[:16]


def program_hash(prog: Program) -> str:
    return hashlib.sha256(json.dumps([list(i) for i in prog], separators=(",", ":")).encode()).hexdigest()[:16]


def recover_dag(puzzle: Puzzle, prog: Program):
    """(nd, pos) = reachable definitions of a program, ordered as its first productions."""
    defs, pos = lift(puzzle, prog)
    starts = set(puzzle.starting_values)
    roots = [t for t in puzzle.targets if t not in starts]
    needed = closure(defs, roots, starts, pos)
    return {v: defs[v] for v in needed}, pos


def _users(nd, starts):
    users: dict[int, set] = {}
    for v, (_, a, b) in nd.items():
        users.setdefault(a, set()).add(v)
        users.setdefault(b, set()).add(v)
    return users


# ------------------------------------------------------------------------------------------------ schedulers
def list_schedule(puzzle: Puzzle, nd: dict, pos, rng: random.Random | None = None, noise: int = 0,
                  tie: str = "pos") -> list:
    """Greedy list scheduling. Among ready operations take the one with the lowest register demand at its
    own step (live - operands retired + 1), then the lowest net change in live values (retiring final uses
    first), then the tie rule. With ``rng``, candidates within ``noise`` of the best demand are drawn at random."""
    starts = set(puzzle.starting_values)
    users = _users(nd, starts)
    remaining = {x: len(u) for x, u in users.items()}
    live = len({v for v in starts if v in remaining})
    indeg = {}
    waiting: dict[int, list] = {}
    ready = []
    for v, (_, a, b) in nd.items():
        deps = {x for x in (a, b) if x not in starts}
        indeg[v] = len(deps)
        for x in deps:
            waiting.setdefault(x, []).append(v)
        if not deps:
            ready.append(v)
    p = dict(pos)
    out = []

    def freed(v):
        _, a, b = nd[v]
        return sum(1 for x in {a, b} if remaining.get(x, 0) == 1)

    while ready:
        scored = []
        for v in ready:
            f = freed(v)
            has_user = 1 if v in users else 0
            scored.append(((live - f + 1), has_user - f, -f, p.get(v, 1 << 30) if tie == "pos" else -p.get(v, 0), v))
        if rng is None:
            best = min(scored)
        else:
            m = min(s[0] for s in scored)
            near = [s for s in scored if s[0] <= m + noise]
            m2 = min(s[1] for s in near)
            near = [s for s in near if s[1] <= m2 + noise]
            best = rng.choice(near)
        v = best[-1]
        ready.remove(v)
        _, a, b = nd[v]
        for x in {a, b}:
            remaining[x] -= 1
            if remaining[x] == 0:
                live -= 1
        if v in users:
            live += 1
        out.append(v)
        for u in waiting.get(v, ()):
            indeg[u] -= 1
            if indeg[u] == 0:
                ready.append(u)
    return out


def dfs_schedule(puzzle: Puzzle, nd: dict, pos, target_key: str = "pos") -> list:
    """Sethi-Ullman-style depth-first order: targets in the given order, children heavier-first.

    The need number ignores sharing (tree estimate): need(v) = max(need(first), need(second) + 1)."""
    starts = set(puzzle.starting_values)
    roots = [t for t in puzzle.targets if t not in starts]
    need: dict[int, int] = {}
    order_nd = closure(nd, roots, starts)
    for v in order_nd:
        _, a, b = nd[v]
        na = 0 if a in starts else need[a]
        nb = 0 if b in starts else need[b]
        if a == b:
            need[v] = max(na, 1)
        else:
            need[v] = max(na, nb) if na != nb else na + 1
            need[v] = max(need[v], 1)
    if target_key == "pos":
        ts = sorted(roots, key=lambda t: (pos.get(t, 1 << 30), t))
    elif target_key == "need":
        ts = sorted(roots, key=lambda t: (need[t], pos.get(t, 1 << 30), t))
    else:
        ts = sorted(roots, key=lambda t: (-need[t], pos.get(t, 1 << 30), t))
    done = set()
    out = []
    for r in ts:
        if r in done:
            continue
        stack = [(r, 0)]
        while stack:
            v, ph = stack.pop()
            if ph == 1:
                done.add(v)
                out.append(v)
                continue
            if v in done:
                continue
            stack.append((v, 1))
            _, a, b = nd[v]
            kids = [x for x in {a, b} if x not in starts and x not in done]
            kids.sort(key=lambda x: (-need[x], pos.get(x, 1 << 30), x))   # heavier first -> pushed last
            for x in reversed(kids):
                stack.append((x, 0))
    return out


def pressure_orders(puzzle: Puzzle, nd: dict, pos, restarts: int = DEFAULT_RESTARTS, seed: int = DEFAULT_SEED,
                    stop_peak: int | None = None):
    """[(name, order, peak)] best first. Stops early once an order has peak <= stop_peak (if given).
    Incomplete orders are dropped; the list is empty when no complete order exists (including an empty DAG
    whose generators produce nothing usable)."""
    cands = []

    def best_peak():
        return min((c[0] for c in cands), default=None)

    def hit():
        bp = best_peak()
        return stop_peak is not None and bp is not None and bp <= stop_peak

    def add(name, o):
        # incomplete orders (not covering every definition) are discarded, never scored
        if o is not None and len(o) == len(nd) and set(o) == set(nd):
            cands.append((peak_live(puzzle, nd, o), name, o))

    for tie in ("pos", "late"):
        add(f"list-{tie}", list_schedule(puzzle, nd, pos, tie=tie))
        if hit():
            return _fmt(cands)
    for tk in ("pos", "need", "heavy"):
        add(f"dfs-{tk}", dfs_schedule(puzzle, nd, pos, tk))
        if hit():
            return _fmt(cands)
    rng = random.Random(seed)
    for k in range(restarts):
        add(f"rand{k}", list_schedule(puzzle, nd, pos, rng=rng, noise=1 + (k % 2)))
        if hit():
            break
    return _fmt(cands)


def _fmt(cands):
    cands.sort(key=lambda c: (c[0], c[1]))
    return [(n, o, p) for p, n, o in cands]


# ------------------------------------------------------------------------------------------------ certificate
def peak_lower_bound(puzzle: Puzzle, nd: dict) -> int:
    """A valid lower bound on ``peak_live`` over *all* topological orders (hence on the registers an
    emission without rebuilds needs). At the moment v executes, every value that already exists and has a
    consumer among v's strict descendants is live (descendants are necessarily later); these are the ancestors
    of v with such a consumer, plus the used starting values. v itself needs a destination."""
    starts = set(puzzle.starting_values)
    order = closure(nd, [t for t in puzzle.targets if t not in starts], starts)
    idx = {v: i for i, v in enumerate(order)}
    n = len(order)
    users: dict[int, list] = {}
    for v in order:
        _, a, b = nd[v]
        users.setdefault(a, []).append(v)
        users.setdefault(b, []).append(v)
    anc = [0] * n          # bitset of strict non-start ancestors
    for v in order:
        _, a, b = nd[v]
        m = 0
        for x in {a, b}:
            if x not in starts:
                m |= anc[idx[x]] | (1 << idx[x])
        anc[idx[v]] = m
    desc = [0] * n
    for v in reversed(order):
        m = 0
        for u in users.get(v, ()):
            m |= desc[idx[u]] | (1 << idx[u])
        desc[idx[v]] = m
    ustarts = {s for s in starts if s in users}
    best = 1
    for v in order:
        i = idx[v]
        d = desc[i]
        a = anc[i]
        cnt = 1
        for u in order:
            j = idx[u]
            if (a >> j) & 1 and any((d >> idx[w]) & 1 for w in users.get(u, ())):
                cnt += 1
        for s in ustarts:
            if any((d >> idx[w]) & 1 for w in users[s]):
                cnt += 1
        best = max(best, cnt)
    return best


# ------------------------------------------------------------------------------------------------ allocator
def schedule_squeeze(puzzle: Puzzle, defs, pos, info: dict | None = None, restarts: int = DEFAULT_RESTARTS,
                     seed: int = DEFAULT_SEED, do_lb: bool = False) -> Program | None:
    """``virtual_registers.squeeze`` plus pressure-aware orders. Zero intervention: if the three existing
    orders fit, the result *is* ``squeeze``'s program. Otherwise a fitting pressure order gives an exact program
    (no rebuilds); if none fits the shorter of the existing fallback and a Belady run on the best pressure order
    is returned. Never longer than ``squeeze``."""
    info = info if info is not None else {}
    t0 = time.process_time()
    base_info: dict = {}
    base = squeeze(puzzle, defs, pos, base_info)
    info["base_exact"] = bool(base_info.get("exact_fit"))
    info["base_len"] = None if base is None else len(base)
    info["closure"] = base_info.get("values")
    if base is None or info["base_exact"]:
        info.update(new_exact=info["base_exact"], new_len=info["base_len"], used="squeeze", peak_new=None,
                    sched_cpu=time.process_time() - t0)
        return base
    starts = set(puzzle.starting_values)
    roots = [t for t in puzzle.targets if t not in starts]
    try:
        return _schedule_new(puzzle, defs, pos, info, restarts, seed, do_lb, base, starts, roots, t0)
    except Exception as e:      # noqa: BLE001  never raise: keep the verified squeeze baseline, flag it
        info.update(failed=True, failure=repr(e)[:200], new_exact=info["base_exact"], new_len=info["base_len"],
                    used="squeeze-after-failure", sched_cpu=time.process_time() - t0)
        return base


def _schedule_new(puzzle, defs, pos, info, restarts, seed, do_lb, base, starts, roots, t0):
    info["failed"] = False
    needed = closure(defs, roots, starts, pos)
    nd = {v: defs[v] for v in needed}
    info["peaks_existing"] = {n: peak_live(puzzle, nd, o) for n, o in realise_orders(puzzle, nd, pos)}
    cands = pressure_orders(puzzle, nd, pos, restarts, seed, stop_peak=puzzle.registers)
    if not cands:
        info.update(failed=True, failure="no complete pressure order", new_exact=False, new_len=info["base_len"],
                    used="squeeze-after-failure", sched_cpu=time.process_time() - t0)
        return base
    info["peak_new"] = cands[0][2]
    info["order_name"] = cands[0][0]
    info["n_orders"] = len(cands)
    if cands[0][2] <= puzzle.registers:
        prog = emit(puzzle, nd, cands[0][1])
        if prog is None:
            raise RuntimeError("emit returned None for an order whose peak fits")
        check_program(puzzle, prog)        # replay failure raises -> caught by the caller, baseline kept
        info.update(new_exact=True, new_len=len(prog), used="pressure-exact")
        best = prog
    else:
        best, used = base, "squeeze-fallback"
        for name, o, pk in cands[:3]:
            p = belady(puzzle, nd, o)
            if p is None:
                continue
            try:
                check_program(puzzle, p)
            except Exception:       # noqa: BLE001
                continue
            if len(p) < len(best):
                best, used = p, f"belady({name})"
        info.update(new_exact=False, new_len=len(best), used=used)
    if do_lb:
        info["peak_lb"] = peak_lower_bound(puzzle, nd)
    info["rebuilds_new"] = rebuilds(puzzle, best)
    info["sched_cpu"] = time.process_time() - t0
    return best
