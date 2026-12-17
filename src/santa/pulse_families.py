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
