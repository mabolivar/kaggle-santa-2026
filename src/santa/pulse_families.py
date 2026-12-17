"""U1 (parallel Pulse research): families of alternative derivations. Opt-in research code.

Tiny part (exact, unlimited retention and complete families):
  tiny_families(S, limit)  -> inclusion-minimal feasible write sets per goal (own forward BFS over
                              bitmasks, independent of the repository's arithmetic module),
                              plus the independent joint optimum of every disjoint target pair.
  evaluate_tiny(...)       -> coverage counts of the local selection rules and capped policies.
Real part (bounded, never enumerates the value range):
  gen_real_plans(...)      -> alternative derivations of one value from a pool, helpers bounded.
Fixture v1 helpers: witness_for_set, fixture_row, validate_fixture_row.
"""
from __future__ import annotations

import time
from functools import lru_cache
from itertools import combinations

TINY_LIMIT = 20
TINY_POOLS = ((2, 3), (2,), (3,), (4,), (5,), (7,))


# ----------------------------------------------------------------------------- tiny BFS
def _make_reach(limit: int):
    """reach(mask) -> mask of every value 1..limit obtainable in one step from the values in mask
    (operands may repeat; x-y needs x>y; x/y needs exact division)."""
    @lru_cache(maxsize=None)
    def reach(mask: int) -> int:
        vals = [v for v in range(1, limit + 1) if mask >> v & 1]
        out = 0
        for i, a in enumerate(vals):
            for b in vals[i:]:
                for z in (a + b, a * b, b - a, (b // a if b % a == 0 else 0)):
                    if 1 <= z <= limit:
                        out |= 1 << z
        return out
    return reach


def mask_of(vals) -> int:
    m = 0
    for v in vals:
        m |= 1 << v
    return m


def bits_of(mask: int):
    return tuple(v for v in range(mask.bit_length()) if mask >> v & 1)


def tiny_families(S, limit: int = TINY_LIMIT):
    """Forward BFS layers of feasible write sets B (values outside S, each derivable in some
    order from S plus earlier members). Returns dict with
      plans[i]   list of inclusion-minimal feasible sets (masks) containing goal i, by size then mask
      opt[(x,y)] fewest writes of any feasible set containing both x and y (joint BFS truth)
      layers     number of feasible sets per size, nmax the deepest layer expanded."""
    reach = _make_reach(limit)
    smask = mask_of(S)
    goals = [v for v in range(1, limit + 1) if v not in S]
    pairs_left = set(combinations(goals, 2))
    plans = {i: [] for i in goals}
    opt = {}
    layer = {0}
    sizes = [1]
    n = 0
    while pairs_left:
        n += 1
        nxt = set()
        for B in layer:
            avail = smask | B
            new = reach(avail) & ~avail
            while new:
                low = new & -new
                nxt.add(B | low)
                new ^= low
        layer = nxt
        sizes.append(len(layer))
        for B in sorted(layer):
            members = bits_of(B)
            for i in members:
                if not any(p & B == p for p in plans[i]):
                    plans[i].append(B)
            for pr in combinations(members, 2):
                if pr in pairs_left:
                    opt[pr] = n
                    pairs_left.discard(pr)
    return {"S": tuple(S), "limit": limit, "plans": plans, "opt": opt, "sizes": sizes, "nmax": n}


def popcount(m: int) -> int:
    return m.bit_count()


# ----------------------------------------------------------------------------- witnesses
def _first_recipe(z: int, have, limit: int):
    """Deterministic [result, op, left, right] producing z from the available values `have`."""
    for a in sorted(have):
        b = z - a
        if b >= a and b in have:
            return [z, "+", a, b]
    for a in sorted(have):
        if z % a == 0 and z // a >= a and (z // a) in have:
            return [z, "*", a, z // a]
    for a in sorted(have):
        b = a - z
        if b >= 1 and b in have and a <= limit:
            return [z, "-", a, b]
    for b in sorted(have):
        a = z * b
        if a in have:
            return [z, "/", a, b]
    return None


def witness_for_set(S, B, goal, limit: int):
    """Execution-order steps producing every value of B from S with `goal` last, or None when B is
    not feasible with the goal last (B must be inclusion-minimal for the goal)."""
    have = set(S)
    steps = []
    rest = set(B) - {goal}
    while rest:
        for z in sorted(rest):
            r = _first_recipe(z, have, limit)
            if r is not None:
                steps.append(r)
                have.add(z)
                rest.discard(z)
                break
        else:
            return None
    r = _first_recipe(goal, have, limit)
    if r is None:
        return None
    steps.append(r)
    return steps


def apply_op(op, a, b):
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op == "*":
        return a * b
    if op == "/":
        return a // b if b and a % b == 0 else None
    return None


def replay_steps(S, steps, limit):
    """Independent replay of fixture steps [result, op, left, right]; raises ValueError."""
    have = set(S)
    written = set()
    for st in steps:
        z, op, a, b = st
        if a not in have or b not in have:
            raise ValueError(f"operand missing in {st}")
        v = apply_op(op, a, b)
        if v is None or v != z or not (1 <= v <= limit):
            raise ValueError(f"bad step {st}")
        if z in have or z in written:
            raise ValueError(f"duplicate write {st}")
        have.add(z)
        written.add(z)
    return written


FIXTURE_KEYS = {"version", "id", "limit", "S", "D", "T", "plans"}


def validate_fixture_row(row: dict):
    """Check keys, disjointness, sorted-unique arrays and replay every plan. Raises ValueError."""
    if set(row) != FIXTURE_KEYS or row["version"] != 1:
        raise ValueError("bad keys/version")
    for k in ("S", "D", "T"):
        if row[k] != sorted(set(row[k])) or not all(type(v) is int and v >= 1 for v in row[k]):
            raise ValueError(f"{k} not sorted unique ints")
    if set(row["S"]) & set(row["D"]):
        raise ValueError("S and D overlap")
    if not set(row["D"]) <= set(row["T"]):
        raise ValueError("D not within T")
    for p in row["plans"]:
        w = replay_steps(row["S"], p["steps"], row["limit"])
        if not p["steps"] or p["steps"][-1][0] != p["goal"]:
            raise ValueError("plan does not end with its goal")
        if p["goal"] not in w:
            raise ValueError("goal not written")


def fixture_row(rid, limit, S, D, T, plan_list):
    """plan_list: [(goal, steps)] -> fixture v1 dict."""
    return {"version": 1, "id": rid, "limit": limit, "S": sorted(S), "D": sorted(D), "T": sorted(T),
            "plans": [{"goal": g, "steps": s} for g, s in plan_list]}


# ----------------------------------------------------------------------------- policies
def _rank_key(policy: str, p: int, T: int):
    if policy == "shortest":
        return (popcount(p), p)
    return (popcount(p & ~T), popcount(p), p)


def retain(plans, goalbit: int, T: int, K: int, policy: str):
    """Deterministic top-K of `plans` (masks) for `goal` under the policy.
      shortest    fewest writes, then smaller mask
      helper      fewest writes outside T, then fewest writes, then smaller mask
      helper_div  as helper, but inside each tie group of equal (helper cost, writes) pick greedily
                  the plan adding the most intermediate values (outside T and the goal) not yet
                  present in an already retained plan, then smaller mask"""
    if policy in ("shortest", "helper"):
        return sorted(plans, key=lambda p: _rank_key(policy, p, T))[:K]
    if policy != "helper_div":
        raise ValueError(policy)
    ordered = sorted(plans, key=lambda p: _rank_key("helper", p, T))
    out = []
    seen = 0
    i = 0
    while i < len(ordered) and len(out) < K:
        kk = (popcount(ordered[i] & ~T), popcount(ordered[i]))
        j = i
        while j < len(ordered) and (popcount(ordered[j] & ~T), popcount(ordered[j])) == kk:
            j += 1
        group = ordered[i:j]
        while group and len(out) < K:
            best = max(group, key=lambda p: (popcount(p & ~T & ~goalbit & ~seen), -p))
            group.remove(best)
            out.append(best)
            seen |= best & ~T & ~goalbit
        i = j
    return out


def best_union(lx, ly):
    """Exhaustive cross product: smallest |p | q|."""
    return min(popcount(p | q) for p in lx for q in ly)


def evaluate_tiny(limit: int = TINY_LIMIT, pools=TINY_POOLS, ks=(4, 8, 16),
                  policies=("shortest", "helper", "helper_div"), cases_out=None, fam_cache=None):
    """Coverage of rules against the joint BFS optimum on every disjoint target pair of every pool.
    Returns (summary dict, per-case rows)."""
    from collections import Counter
    C = Counter()
    rows = []
    cpu = Counter()
    for s in pools:
        t0 = time.process_time()
        fam = tiny_families(s, limit)
        cpu["generate"] += time.process_time() - t0
        if fam_cache is not None:
            fam_cache[tuple(s)] = fam
        plans, opt = fam["plans"], fam["opt"]
        for (x, y), o in sorted(opt.items()):
            T = mask_of((x, y))
            row = {"S": list(s), "x": x, "y": y, "opt": o, "nplans": [len(plans[x]), len(plans[y])]}
            C["cases"] += 1
            full = best_union(plans[x], plans[y])
            row["full_union"] = full
            C["full_hit"] += full == o
            for mode in ("write", "helper"):
                def cost(p):
                    return popcount(p) if mode == "write" else popcount(p & ~T)
                a = min(cost(p) for p in plans[x])
                b = min(cost(p) for p in plans[y])
                slack = min(max(cost(p) - a, cost(q) - b) for p in plans[x] for q in plans[y]
                            if popcount(p | q) == o)
                C[mode, slack] += 1
                row["slack_" + mode] = slack
            for pol in policies:
                ox = retain(plans[x], 1 << x, T, len(plans[x]), pol)
                oy = retain(plans[y], 1 << y, T, len(plans[y]), pol)
                lo, hi = 1, max(len(ox), len(oy))        # union is monotone in K: bisect smallest K
                while lo < hi:
                    mid = (lo + hi) // 2
                    if best_union(ox[:mid], oy[:mid]) == o:
                        hi = mid
                    else:
                        lo = mid + 1
                row["kmin_" + pol] = lo
                for K in ks:
                    t0 = time.process_time()
                    lx = retain(plans[x], 1 << x, T, K, pol)
                    ly = retain(plans[y], 1 << y, T, K, pol)
                    cpu[pol, K] += time.process_time() - t0
                    u = best_union(lx, ly)
                    C[pol, K, "hit"] += u == o
                    C[pol, K, "excess"] += u - o
                    C[pol, K, "maxlist"] = max(C[pol, K, "maxlist"], len(lx), len(ly))
                    row[f"{pol}_{K}"] = u
            rows.append(row)
    return {"counts": dict((str(k), v) for k, v in C.items()),
            "cpu": dict((str(k), round(v, 4)) for k, v in cpu.items())}, rows


# ----------------------------------------------------------------------------- tiny export
SHARE7 = {"version": 1, "id": "share-7", "limit": 20, "S": [7], "D": [11, 15], "T": [11, 15],
          "plans": [{"goal": 11, "steps": [[1, "/", 7, 7], [2, "+", 1, 1], [4, "+", 2, 2],
                                           [11, "+", 7, 4]]},
                    {"goal": 15, "steps": [[1, "/", 7, 7], [2, "+", 1, 1], [4, "+", 2, 2],
                                           [11, "+", 7, 4], [15, "+", 11, 4]]}]}


def tiny_fixture_rows(limit=TINY_LIMIT, pools=TINY_POOLS, variants=(("shortest", 8), ("helper", 8),
                      ("helper_div", 8), ("helper_div", 4), ("full", 0))):
    """Yield fixture v1 rows for every pool and disjoint pair (deterministic order)."""
    yield dict(SHARE7)
    for s in pools:
        fam = tiny_families(s, limit)
        plans = fam["plans"]
        tag = "_".join(map(str, s))
        for (x, y) in sorted(fam["opt"]):
            T = mask_of((x, y))
            for pol, K in variants:
                lists = []
                for g in (x, y):
                    if pol == "full":
                        lst = sorted(plans[g], key=lambda p: _rank_key("helper", p, T))
                    else:
                        lst = retain(plans[g], 1 << g, T, K, pol)
                    lists.append((g, lst))
                pl = []
                for g, lst in lists:
                    for m in lst:
                        w = witness_for_set(s, bits_of(m), g, limit)
                        if w is None:
                            raise AssertionError(("no witness", s, g, bits_of(m)))
                        pl.append((g, w))
                rid = f"tiny-S{tag}-{x}-{y}-{pol}" + (f"{K}" if pol != "full" else "")
                yield fixture_row(rid, limit, s, (x, y), (x, y), pl)


# ----------------------------------------------------------------------------- real instances
def incumbent_dag(puzzle, program):
    """value -> (op, a, b) for every instruction of a program with pairwise distinct written
    values and no write of a start value (true for the v18 incumbent); order = written values."""
    regs = [None] * puzzle.registers
    for i, v in enumerate(puzzle.starting_values):
        regs[i] = v
    par, order = {}, []
    for op, i, j, d in program:
        a, b = regs[i], regs[j]
        v = apply_op(op, a, b)
        if v in par or v in puzzle.starting_values:
            raise ValueError("repeated value; unsupported by the cone analysis")
        par[v] = (op, a, b)
        order.append(v)
        regs[d] = v
    return par, order


def private_cone(par, x, y, protected, starts):
    """Largest set R containing x,y whose non-goal members are non-start, non-protected values all
    of whose consumers lie in R (so removing R leaves every other value derivable)."""
    kids = {v: set() for v in par}
    for v, (_, a, b) in par.items():
        for u in (a, b):
            if u in kids:
                kids[u].add(v)
    R = {x, y}
    changed = True
    while changed:
        changed = False
        for v in sorted(R):
            if v in par:
                for u in par[v][1:]:
                    if u in par and u not in R and u not in protected and u not in starts \
                            and kids[u] <= R:
                        R.add(u)
                        changed = True
    return R


def _feasible_goal(S, B, goal, limit):
    """True when every value of B (goal included) can be produced from S in some order."""
    from .arithmetic import produce
    have = set(S)
    rest = set(B)
    progress = True
    while rest and progress:
        progress = False
        for z in sorted(rest):
            if produce(z, have, limit) is not None:
                have.add(z)
                rest.discard(z)
                progress = True
    return not rest


def gen_plans(S, goal, limit, max_helpers: int, node_cap: int):
    """Inclusion-minimal feasible write sets for `goal` from S with at most max_helpers helpers.

    Layered forward enumeration of feasible helper sets B (layer j = size j, every z in F(S|B)),
    plus the last-helper inverse: for each visited B, the plan B + {z} for every z in
    Inv(goal, S|B) that is one-step reachable. A minimal plan always has such a last helper, so
    all plans with <= max_helpers helpers are produced when every layer 0..max_helpers-1 is
    visited. Deterministic: nodes are visited in sorted order and counted against node_cap.
    Returns dict(plans=[frozenset], nodes, status in {'complete','capped'}, layers=[visited counts],
    layer_sizes=[sizes], helpers_complete=int)."""
    from .arithmetic import enumerate_recipes, extend, one_step_inverse
    S = frozenset(S)
    found = {}
    nodes = 0
    root = enumerate_recipes(S, limit)
    layer = {frozenset(): root}
    visited, sizes = [], []
    status = "complete"
    helpers_complete = -1
    for j in range(max_helpers):
        sizes.append(len(layer))
        nxt = {}
        done = 0
        for B in sorted(layer, key=lambda b: tuple(sorted(b))):
            if nodes >= node_cap:
                status = "capped"
                break
            nodes += 1
            done += 1
            idx = layer[B]
            A = idx.pool
            if goal in idx.by_result:
                found[B | {goal}] = 1
            for z in one_step_inverse(goal, A, limit):
                if z in idx.by_result and z != goal:
                    found[B | {z, goal}] = 1
            if j + 1 < max_helpers:
                for z in sorted(idx.by_result):
                    if z == goal:
                        continue
                    C = B | {z}
                    if C not in nxt:
                        nxt[C] = (idx, z)
        visited.append(done)
        if status == "capped":
            break
        helpers_complete = j + 1
        # materialize child indexes lazily (only for the next layer's visited nodes)
        layer = _LazyLayer(nxt)
    plans = []
    for P in sorted(found, key=lambda p: (len(p), tuple(sorted(p)))):
        if any(q < P for q in plans):
            continue
        if any(_feasible_goal(S, P - {e}, goal, limit) for e in P if e != goal):
            continue
        plans.append(P)
    return {"plans": plans, "nodes": nodes, "status": status, "visited": visited,
            "layer_sizes": sizes, "helpers_complete": helpers_complete, "found_raw": len(found)}


class _LazyLayer(dict):
    """Layer whose child indexes are built on first access from (parent index, added value)."""
    def __init__(self, nxt):
        super().__init__()
        self._pending = nxt

    def __iter__(self):
        return iter(self._pending)

    def __len__(self):
        return len(self._pending)

    def __getitem__(self, B):
        from .arithmetic import extend
        idx, z = self._pending[B]
        return extend(idx, {z})


def boundary_pool(par, R, starts):
    """Starts plus every operand of a value of R that lies outside R."""
    S = set(starts)
    for v in R:
        for u in par[v][1:]:
            if u not in R:
                S.add(u)
    return frozenset(S)


def to_recipes(steps):
    """Fixture step order [result, op, left, right] -> repository Recipe(op, left, right, result)."""
    from .pulse_types import Recipe
    return [Recipe(op, a, b, z) for z, op, a, b in steps]


def plan_masks(plans_by_goal, goals):
    """Local bit index over every value used by the given plans; returns (value->bit, masks...)."""
    vals = sorted({v for g in goals for P in plans_by_goal[g] for v in P})
    bit = {v: 1 << i for i, v in enumerate(vals)}
    return bit, {g: [sum(bit[v] for v in P) for P in plans_by_goal[g]] for g in goals}


def score_pair(S, x, y, limit, gx, gy, ks=(4, 8, 16), policies=("shortest", "helper", "helper_div"),
               cross_cap=400):
    """Union sizes of the retained lists against the control (one shortest plan per goal) and the
    generated lists. Pure bookkeeping on generated plans; no search. Returns dict."""
    out = {"nplans": [len(gx["plans"]), len(gy["plans"])]}
    if not gx["plans"] or not gy["plans"]:
        out["status"] = "no_plans"
        return out
    bit, masks = plan_masks({x: gx["plans"], y: gy["plans"]}, (x, y))
    T = sum(bit.get(v, 0) for v in (x, y))
    if x not in bit or y not in bit:
        out["status"] = "goal_missing"
        return out
    mx, my = masks[x], masks[y]
    out["status"] = "ok"
    out["min_writes"] = [min(map(popcount, mx)), min(map(popcount, my))]
    out["sum_shortest"] = out["min_writes"][0] + out["min_writes"][1]
    ctl_x = retain(mx, bit[x], T, 1, "shortest")
    ctl_y = retain(my, bit[y], T, 1, "shortest")
    out["control_union"] = best_union(ctl_x, ctl_y)
    # generated lists, cross product bounded by helper rank
    rx = retain(mx, bit[x], T, cross_cap, "helper")
    ry = retain(my, bit[y], T, cross_cap, "helper")
    out["generated_union"] = best_union(rx, ry)
    out["generated_truncated"] = len(rx) < len(mx) or len(ry) < len(my)
    for pol in policies:
        for K in ks:
            lx = retain(mx, bit[x], T, K, pol)
            ly = retain(my, bit[y], T, K, pol)
            out[f"{pol}_{K}"] = best_union(lx, ly)
    return out
