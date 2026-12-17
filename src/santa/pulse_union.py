"""U2: minimum union selection over fixture-v1 plan families.

Given goals D and, per goal, a list of self-contained alternative plans (fixture v1), choose one
plan per goal minimising the number of DISTINCT results written across the union.

  load_fixture(obj)        -> Fixture   validate + replay every plan (raises FixtureError)
  build_options(fx)        -> Options   per-goal options incl. incidental prefix plans, deduped
  exact_select(opts, ...)  -> Selection branch-and-bound over the supplied options only
  greedy_select(opts, ..)  -> Selection fixed-order greedy; greedy_restarts(...) budgeted orders
  union_witness(fx, sel)   -> list      combined witness [result, op, l, r], replayed
  cartesian_reference(fx)  -> int|None  independent brute force over the raw input plans

Scope: the exact selector certifies only the optimum of the SUPPLIED list (restricted). It says
nothing about the unrestricted problem. Everything is pure Python, deterministic and opt-in.
"""
from __future__ import annotations

import itertools
import random
import time
from dataclasses import dataclass, field
from typing import Optional

from .pulse_types import BudgetExceeded, Limits, Recipe, replay_recipes

OPTIMUM, FEASIBLE, INFEASIBLE_RESTRICTED, UNKNOWN = (
    "exhaustive_restricted_optimum", "feasible", "infeasible_restricted", "unknown")

_KEYS = {"version", "id", "limit", "S", "D", "T", "plans"}


class FixtureError(ValueError):
    pass


def _isint(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _sorted_unique(name, a):
    if not isinstance(a, list) or not all(_isint(x) for x in a):
        raise FixtureError(f"{name}: not a list of ints")
    if a != sorted(set(a)):
        raise FixtureError(f"{name}: not sorted unique")


def _apply(op, x, y):
    if op == "+":
        return x + y
    if op == "-":
        return x - y
    if op == "*":
        return x * y
    if op == "/":
        return x // y if y != 0 and x % y == 0 else None
    return None


@dataclass(frozen=True)
class Fixture:
    id: str
    limit: int
    S: tuple
    D: tuple
    T: tuple
    plans: tuple  # tuple of (goal, steps) ; steps = tuple of (result, op, left, right)


def load_fixture(obj) -> Fixture:
    if not isinstance(obj, dict):
        raise FixtureError("not an object")
    missing = _KEYS - set(obj)
    if missing:
        raise FixtureError(f"missing keys {sorted(missing)}")
    if obj["version"] != 1:
        raise FixtureError("version != 1")
    limit = obj["limit"]
    if not _isint(limit) or limit < 1:
        raise FixtureError("bad limit")
    for k in ("S", "D", "T"):
        _sorted_unique(k, obj[k])
        if any(not 1 <= v <= limit for v in obj[k]):
            raise FixtureError(f"{k}: value out of range")
    S, D, T = set(obj["S"]), set(obj["D"]), set(obj["T"])
    if S & D:
        raise FixtureError("S and D intersect")
    if not D <= T:
        raise FixtureError("D not within T")
    if not isinstance(obj["plans"], list):
        raise FixtureError("plans not a list")
    plans = []
    for pi, p in enumerate(obj["plans"]):
        if not isinstance(p, dict) or "goal" not in p or "steps" not in p:
            raise FixtureError(f"plan {pi}: bad shape")
        g, steps = p["goal"], p["steps"]
        if not _isint(g) or not isinstance(steps, list) or not steps:
            raise FixtureError(f"plan {pi}: bad goal/steps")
        have, out = set(S), []
        for st in steps:
            if not isinstance(st, list) or len(st) != 4 or not _isint(st[0]) or st[1] not in "+-*/" \
                    or not (_isint(st[2]) and _isint(st[3])) or len(st[1]) != 1:
                raise FixtureError(f"plan {pi}: malformed step {st!r}")
            r, op, a, b = st
            if a not in have or b not in have:
                raise FixtureError(f"plan {pi}: operand unavailable in {st!r}")
            if _apply(op, a, b) != r or not 1 <= r <= limit:
                raise FixtureError(f"plan {pi}: bad arithmetic {st!r}")
            if r in have:
                raise FixtureError(f"plan {pi}: duplicate write of {r}")
            have.add(r)
            out.append((r, op, a, b))
        if out[-1][0] != g:
            raise FixtureError(f"plan {pi}: does not end with its goal")
        plans.append((g, tuple(out)))
    return Fixture(str(obj["id"]), limit, tuple(obj["S"]), tuple(obj["D"]), tuple(obj["T"]), tuple(plans))


def _cone(steps, S, upto):
    """Steps (dependency order) needed to produce steps[upto]'s result."""
    need = {steps[upto][0]}
    keep = []
    for i in range(upto, -1, -1):
        r, op, a, b = steps[i]
        if r in need:
            keep.append(steps[i])
            need.discard(r)
            for x in (a, b):
                if x not in S:
                    need.add(x)
    keep.reverse()
    return tuple(keep)


@dataclass
class Option:
    src: int          # index into input plans
    cut: int          # 0 = the full plan, otherwise the 1-based prefix step it ends at
    steps: tuple
    values: frozenset
    mask: int = 0


@dataclass
class Options:
    goals: tuple                      # goals needing selection (the missing obligations D), input order
    per_goal: dict                    # goal -> list[Option] (deduped, dominance-pruned, stable order)
    raw_counts: dict = field(default_factory=dict)
    bit: dict = field(default_factory=dict)
    stats: dict = field(default_factory=dict)


def build_options(fx: Fixture, prefixes: bool = True, prune: bool = True) -> Options:
    S = set(fx.S)
    Dset = set(fx.D)
    raw = {g: [] for g in fx.D}
    for pi, (g, steps) in enumerate(fx.plans):
        if g in Dset:
            raw[g].append(Option(pi, 0, steps, frozenset(s[0] for s in steps)))
        if prefixes:
            for j, st in enumerate(steps[:-1]):
                if st[0] in Dset:       # incidental production of another obligation
                    c = _cone(steps, S, j)
                    raw[st[0]].append(Option(pi, j + 1, c, frozenset(s[0] for s in c)))
    vals = sorted({v for ops in raw.values() for o in ops for v in o.values})
    bit = {v: 1 << i for i, v in enumerate(vals)}
    per, counts, pruned = {}, {}, 0
    for g in fx.D:
        ops = raw[g]
        counts[g] = len(ops)
        for o in ops:
            o.mask = sum(bit[v] for v in o.values)
        seen, ded = set(), []
        for o in ops:                       # identical value sets are interchangeable: keep first
            if o.mask not in seen:
                seen.add(o.mask)
                ded.append(o)
        if prune:                           # a proper-superset option is never needed
            keep = [o for o in ded if not any((p.mask | o.mask) == o.mask and p.mask != o.mask for p in ded)]
            pruned += len(ded) - len(keep)
            ded = keep
        per[g] = ded
    return Options(tuple(fx.D), per, counts, bit, {"pruned_dominated": pruned})


@dataclass
class Selection:
    status: str
    cost: Optional[int]
    choice: dict            # goal -> Option
    nodes: int = 0
    evals: int = 0
    best_lb: Optional[int] = None
    cpu_s: float = 0.0
    root_lb: Optional[int] = None
    greedy_cost: Optional[int] = None
    reason: str = ""


def _popc(x):
    return x.bit_count()


def _cost(choice):
    m = 0
    for o in choice.values():
        m |= o.mask
    return _popc(m)


def _missing(opts):
    return [g for g in opts.goals if not opts.per_goal[g]]


def greedy_select(opts: Options, order=None) -> Selection:
    t0 = time.process_time()
    miss = _missing(opts)
    if miss:
        return Selection(INFEASIBLE_RESTRICTED, None, {}, reason=f"no option for goals {miss}")
    cur, choice, ev = 0, {}, 0
    for g in (order or opts.goals):
        best = None
        for o in opts.per_goal[g]:
            ev += 1
            inc = _popc(o.mask & ~cur)
            if best is None or inc < best[0]:
                best = (inc, o)
        choice[g] = best[1]
        cur |= best[1].mask
    return Selection(FEASIBLE, _popc(cur), choice, evals=ev, cpu_s=time.process_time() - t0)


def greedy_restarts(opts: Options, seed=0, max_restarts=10**9, cpu_budget=float("inf")) -> Selection:
    """Fixed order first, then random orders until the restart or CPU budget is spent."""
    t0 = time.process_time()
    best = greedy_select(opts)
    if best.status != FEASIBLE:
        return best
    rng = random.Random(seed)
    goals = list(opts.goals)
    n, ev = 1, best.evals
    while n < max_restarts and time.process_time() - t0 < cpu_budget and len(goals) > 1:
        rng.shuffle(goals)
        s = greedy_select(opts, goals)
        n += 1
        ev += s.evals
        if s.cost < best.cost:
            best = s
    best.evals = ev
    best.nodes = n
    best.cpu_s = time.process_time() - t0
    return best


def greedy_all_orders(opts: Options, max_goals=5) -> Selection:
    """Best fixed-order greedy over every goal permutation (<= max_goals goals): the strongest
    order-restart control. Each permutation is charged in `evals`/`cpu_s`."""
    t0 = time.process_time()
    best, ev, n = None, 0, 0
    if len(opts.goals) > max_goals:
        return Selection(UNKNOWN, None, {}, reason="too many goals")
    for perm in itertools.permutations(opts.goals):
        s = greedy_select(opts, perm)
        if s.status != FEASIBLE:
            return s
        n += 1
        ev += s.evals
        if best is None or s.cost < best.cost:
            best = s
    best.evals, best.nodes, best.cpu_s = ev, n, time.process_time() - t0
    return best


def exact_select(opts: Options, limits: Limits | None = None, incumbent: Selection | None = None) -> Selection:
    t0 = time.process_time()
    limits = limits or Limits()
    miss = _missing(opts)
    if miss:
        return Selection(INFEASIBLE_RESTRICTED, None, {}, reason=f"no option for goals {miss}")
    inc = incumbent if incumbent is not None and incumbent.status == FEASIBLE else greedy_select(opts)
    best = {"cost": inc.cost, "choice": dict(inc.choice)}
    gcost = inc.cost
    evals = 0
    goals = list(opts.goals)
    stack_lb = []

    def rec(cur, cost, pending, choice):
        nonlocal evals
        limits.tick()
        # incremental minima; resolve zero-cost goals immediately
        info = []
        for g in pending:
            bi, bo = None, None
            for o in opts.per_goal[g]:
                evals += 1
                i = _popc(o.mask & ~cur)
                if bi is None or i < bi:
                    bi, bo = i, o
                    if i == 0:
                        break
            info.append((bi, g, bo))
        free = [x for x in info if x[0] == 0]
        for _, g, bo in free:
            choice[g] = bo
        rest = [x for x in info if x[0] > 0]
        if not rest:
            if cost < best["cost"]:
                best["cost"], best["choice"] = cost, dict(choice)
            for _, g, _ in free:
                del choice[g]
            return
        lb = cost + max(x[0] for x in rest)
        if lb >= best["cost"]:
            for _, g, _ in free:
                del choice[g]
            return
        stack_lb.append(lb)
        # branch on the goal with the largest minimum increment (fewest options on ties)
        _, g, _ = max(rest, key=lambda x: (x[0], -len(opts.per_goal[x[1]]), -goals.index(x[1])))
        nxt = [x[1] for x in rest if x[1] != g]
        order = sorted(opts.per_goal[g], key=lambda o: (_popc(o.mask & ~cur), o.src, o.cut))
        for o in order:
            c2 = cost + _popc(o.mask & ~cur)
            if c2 >= best["cost"]:
                continue
            choice[g] = o
            rec(cur | o.mask, c2, nxt, choice)
            del choice[g]
        stack_lb.pop()
        for _, gg, _ in free:
            del choice[gg]

    root = None
    status, reason, lbs = OPTIMUM, "", None
    try:
        rec(0, 0, goals, {})
    except BudgetExceeded as e:
        status, reason = FEASIBLE, str(e)
        lbs = min([best["cost"]] + stack_lb)
    res = Selection(status, best["cost"], best["choice"], nodes=limits.nodes, evals=evals,
                    best_lb=best["cost"] if status == OPTIMUM else lbs,
                    cpu_s=time.process_time() - t0, greedy_cost=gcost, reason=reason)
    # a timed-out search that never improved still returns the greedy incumbent: optimality unknown
    return res


def union_witness(fx: Fixture, choice: dict, order=None) -> list:
    """Concatenate chosen option steps in goal order, skipping results already held; replay."""
    have, out = set(fx.S), []
    for g in (order or fx.D):
        for st in choice[g].steps:
            if st[0] not in have:
                have.add(st[0])
                out.append(list(st))
    return out


def replay_union(fx: Fixture, witness) -> int:
    """Independent replay (repository Recipe order); returns number of writes. Raises ValueError."""
    recs = [Recipe(op, a, b, r) for r, op, a, b in witness]
    if len({r.result for r in recs}) != len(recs):
        raise ValueError("duplicate write")
    have = replay_recipes(fx.S, recs, fx.limit)
    if not set(fx.D) <= have:
        raise ValueError("goal not produced")
    return len(recs)


def cartesian_reference(fx: Fixture, cap: int = 2_000_000) -> Optional[int]:
    """Brute force over the raw input plans (no prefixes, no pruning), plain sets. None = a goal
    has no plan; -1 = product larger than cap."""
    lists = [[p for p in fx.plans if p[0] == g] for g in fx.D]
    if any(not l for l in lists):
        return None
    n = 1
    for l in lists:
        n *= len(l)
    if n > cap:
        return -1
    best = None
    for combo in itertools.product(*lists):
        u = set()
        for _, steps in combo:
            u.update(s[0] for s in steps)
        if best is None or len(u) < best:
            best = len(u)
    return best


def cartesian_reference_prefixes(fx: Fixture, cap: int = 2_000_000) -> Optional[int]:
    """Brute force including incidental prefix plans, built by a separate simple routine."""
    S, Dset = set(fx.S), set(fx.D)
    lists = {g: [] for g in fx.D}
    for g, steps in fx.plans:
        if g in Dset:
            lists[g].append(frozenset(s[0] for s in steps))
        for j in range(len(steps) - 1):
            r = steps[j][0]
            if r in Dset:
                # cone by fixed point on definitions
                defs = {s[0]: s for s in steps[: j + 1]}
                need, stack = set(), [r]
                while stack:
                    v = stack.pop()
                    if v in need or v in S:
                        continue
                    need.add(v)
                    stack += [defs[v][2], defs[v][3]]
                lists[r].append(frozenset(need))
    L = [lists[g] for g in fx.D]
    if any(not l for l in L):
        return None
    n = 1
    for l in L:
        n *= len(l)
    if n > cap:
        return -1
    return min(len(frozenset().union(*c)) for c in itertools.product(*L))


# ---------------------------------------------------------------------------------------------
# Own family generation (independent of U1): minimal constructible value sets with witnesses.
# ---------------------------------------------------------------------------------------------
def enumerate_minimal_sets(S, limit, goals, max_size, level_cap=20000):
    """BFS over constructible write-sets W (values written beyond S), size 1..max_size, capped at
    level_cap states per level (smallest sorted tuples kept; deterministic). Returns
    ({goal: [(size, steps), ...] cone-minimal derivations, one witness per value set}, truncated)."""
    from .arithmetic import pair_results
    S = frozenset(S)
    goals = set(goals)
    level = {frozenset(): ()}
    out = {g: [] for g in goals}
    truncated = False
    for size in range(1, max_size + 1):
        nxt = {}
        for W, wit in level.items():
            have = sorted(S | W)
            seen = set()
            for i, x in enumerate(have):
                for y in have[i:]:
                    for r in pair_results(x, y, limit):
                        v = r.result
                        if v in S or v in W or v in seen:
                            continue
                        seen.add(v)
                        W2 = W | {v}
                        if W2 not in nxt:
                            nxt[W2] = wit + ((v, r.op, r.left, r.right),)
        if len(nxt) > level_cap:
            truncated = True
            keep = sorted(nxt, key=lambda w: tuple(sorted(w)))[:level_cap]
            nxt = {w: nxt[w] for w in keep}
        for W, wit in nxt.items():
            for g in goals & W:
                c = _cone(wit, S, next(i for i, s in enumerate(wit) if s[0] == g))
                if len(c) == size:                  # every written value is needed for g
                    out[g].append((size, wit))
        level = nxt
    return out, truncated


def make_fixture(fid, S, limit, goals, K, mode, rng, max_size, level_cap=20000):
    """Fixture v1 object with up to K alternatives per goal. mode: 'shortest' (smallest size,
    sorted-set tie break) or 'random' (uniform among derivations within +2 of the shortest)."""
    fam, trunc = enumerate_minimal_sets(S, limit, goals, max_size, level_cap)
    plans = []
    for g in goals:
        ds = sorted(fam[g], key=lambda d: (d[0], tuple(sorted(s[0] for s in d[1]))))
        if not ds:
            continue
        if mode == "random":
            ds = [d for d in ds if d[0] <= ds[0][0] + 2]
            ds = rng.sample(ds, min(K, len(ds)))
        else:
            ds = ds[:K]
        for _, wit in ds:
            steps = list(wit)
            # reorder so the goal is last: truncate at the goal, cone-minimal already
            idx = next(i for i, s in enumerate(steps) if s[0] == g)
            steps = [list(s) for s in _cone(tuple(steps), set(S), idx)]
            plans.append({"goal": g, "steps": steps})
    return {"version": 1, "id": fid, "limit": limit, "S": sorted(S), "D": sorted(goals),
            "T": sorted(goals), "plans": plans}, trunc
