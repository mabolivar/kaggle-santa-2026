"""Wave 6 T2: interval validity and comparison direction on tiny exhaustive fixtures (no practice data)."""
import random

import pytest

from santa import w5_contract as W
from santa import w6_t2 as T
from santa.io import Puzzle


def brute_V(values, G, limit, max_depth=7):
    """Independent oracle: minimum number of writes (no duplicate values, 1..limit, exact division) after which
    every target of G is available. BFS over value sets. None if not reachable within max_depth."""
    start = frozenset(values)
    G = frozenset(G)
    if G <= start:
        return 0
    frontier, seen = [start], {start}
    for d in range(1, max_depth + 1):
        nxt = []
        for s in frontier:
            sl = sorted(s)
            for a in sl:
                for b in sl:
                    for op in "+-*/":
                        v = W._ap(op, a, b)
                        if v is None or not 0 < v <= limit or v in s:
                            continue
                        t = s | {v}
                        if G <= t:
                            return d
                        if t not in seen:
                            seen.add(t)
                            nxt.append(t)
        frontier = nxt
    return None


def _fixtures(n, seed):
    rng = random.Random(seed)
    out = []
    while len(out) < n:
        limit = rng.randint(20, 40)
        starts = sorted(rng.sample(range(1, 8), rng.randint(1, 2)))
        G = sorted(rng.sample(range(2, limit + 1), rng.randint(1, 3)))
        V = brute_V(starts, G, limit, max_depth=6)
        if V is None:
            continue
        out.append((starts, G, limit, V))
    return out


FIX = _fixtures(25, 7)


@pytest.mark.parametrize("starts,G,limit,V", FIX)
def test_exact_matches_brute_force(starts, G, limit, V):
    h = T.helper_interval(starts, G, limit, cap_s=20.0)
    miss = len(set(G) - set(starts))
    assert h["hi"] is not None and h["lo"] == h["hi"], h
    assert miss + h["lo"] == V


@pytest.mark.parametrize("max_nodes", [1, 30, 300, 3000])
def test_truncated_intervals_contain_truth(max_nodes):
    for starts, G, limit, V in FIX:
        h = T.helper_interval(starts, G, limit, cap_s=20.0, max_nodes=max_nodes)
        miss = len(set(G) - set(starts))
        Htrue = V - miss
        assert h["lo"] <= Htrue, (starts, G, limit, h)
        assert h["hi"] is None or Htrue <= h["hi"], (starts, G, limit, h)


def test_tiny_deadline_is_valid():
    for starts, G, limit, V in FIX:
        h = T.helper_interval(starts, G, limit, cap_s=0.0)
        Htrue = V - len(set(G) - set(starts))
        assert h["lo"] <= Htrue and (h["hi"] is None or Htrue <= h["hi"])


def test_separate_rules():
    assert T.separate(3, 3, 4, 4)["outcome"] == "a"
    assert T.separate(4, 4, 3, 3)["outcome"] == "b"
    assert T.separate(3, 3, 3, 3)["outcome"] == "tie"
    assert T.separate(2, 4, 4, 6)["outcome"] == "unresolved"      # touching, not strictly disjoint
    assert T.separate(2, 3, 4, 6) == {"outcome": "a", "margin_lo": 1}
    assert T.separate(4, 6, 2, 3) == {"outcome": "b", "margin_lo": 1}
    assert T.separate(2, None, 9, 9)["outcome"] == "unresolved"   # unbounded side can never win
    assert T.separate(2, 5, 6, None)["outcome"] == "a"            # it can only lose
    assert T.separate(6, None, 2, 5)["outcome"] == "b"
    assert T.separate(3, None, 4, None)["outcome"] == "unresolved"
    # smaller upper bound is never a winner
    assert T.separate(1, 5, 2, 6)["outcome"] == "unresolved"
    for a in [(1, 1), (1, 3), (2, None), (4, 4), (0, 2)]:
        for b in [(1, 1), (1, 3), (2, None), (4, 4), (5, 9)]:
            x, y = T.separate(*a, *b)["outcome"], T.separate(*b, *a)["outcome"]
            assert {"a": "b", "b": "a"}.get(x, x) == y


def _tiny_cases():
    """Synthetic states with two legal plans each; true cost via brute force."""
    rng = random.Random(3)
    cases = []
    tries = 0
    while len(cases) < 12 and tries < 4000:
        tries += 1
        limit = rng.randint(20, 36)
        starts = tuple(sorted(rng.sample(range(1, 6), 2)))
        targets = tuple(sorted(set(rng.sample(range(6, limit + 1), 3)) - set(starts)))
        pz = Puzzle(id="fix", starting_values=starts, targets=targets, value_limit=limit)
        s = W.root_state(pz)
        def rand_plan():
            vals, ws = set(s.values), []
            for _ in range(rng.randint(1, 3)):
                a, b = rng.choice(sorted(vals)), rng.choice(sorted(vals))
                op = rng.choice("+-*")
                v = W._ap(op, a, b)
                if v is None or not 0 < v <= limit or v in vals:
                    return None
                ws.append((op, a, b, v))
                vals.add(v)
            return W.make_plan(ws, "independent", "fixture", covers=(rng.choice(targets),))
        p1, p2 = rand_plan(), rand_plan()
        if p1 is None or p2 is None or p1.plan_id == p2.plan_id:
            continue
        G = T.residual_group(s, [p1, p2])
        if not G:
            continue
        truth = []
        for p in (p1, p2):
            succ = W.apply(s, p)
            v = brute_V(succ.values, G, limit, max_depth=6)
            truth.append(None if v is None else len(p.writes) + v)
        if None in truth:
            continue
        cases.append((s, p1, p2, G, truth))
    return cases


def test_action_cost_direction_and_sign():
    cases = _tiny_cases()
    assert len(cases) >= 8
    for s, p1, p2, G, truth in cases:
        for nodes in (10 ** 12, 200, 5, 1):
            c1 = T.action_cost(s, p1, G, 20.0, max_nodes=nodes)
            c2 = T.action_cost(s, p2, G, 20.0, max_nodes=nodes)
            for c, t in ((c1, truth[0]), (c2, truth[1])):
                assert c["cost_lo"] <= t and (c["cost_hi"] is None or t <= c["cost_hi"])
            o = T.separate(c1["cost_lo"], c1["cost_hi"], c2["cost_lo"], c2["cost_hi"])["outcome"]
            if o == "a":
                assert truth[0] < truth[1]
            elif o == "b":
                assert truth[1] < truth[0]
            elif o == "tie":
                assert truth[0] == truth[1]
            if nodes == 10 ** 12:      # unlimited: exact, so separated iff the truth differs
                assert o == ("tie" if truth[0] == truth[1] else ("a" if truth[0] < truth[1] else "b"))


def test_menu_key_order_sensitive_and_cover_sorted():
    p = W.make_plan([("+", 1, 2, 3)], "independent", "x", covers=(5, 3))
    q = W.make_plan([("+", 2, 1, 3)], "independent", "x", covers=(3, 5))
    r = W.make_plan([("+", 1, 2, 3)], "independent", "x", covers=(3, 5))
    assert p.plan_id == q.plan_id and T.menu_key(p) != T.menu_key(q)
    assert T.menu_key(p) == T.menu_key(r)


def test_select_pair_first_legal_by_key_and_records_exclusions():
    pz = Puzzle(id="fix", starting_values=(1, 2), targets=(7, 9, 11), value_limit=40)
    s = W.root_state(pz)
    base = W.make_plan([("+", 1, 2, 3)], "baseline", "b")
    good = [W.make_plan([("+", 2, 2, 4), ("+", 4, 1, 5)], "independent", "g", covers=(7,))]
    good.append(W.make_plan([("*", 2, 2, 4), ("+", 4, 2, 6)], "independent", "g", covers=(11,)))
    bad = W.make_plan([("+", 2, 2, 4), ("+", 4, 50, 54)], "independent", "g")        # operand missing
    short = W.make_plan([("+", 2, 2, 4)], "independent", "g")                          # 1-write non-terminal
    menu = [base, bad, short] + good
    sel = T.select_pair(s, menu, base)
    assert sel["alt"].plan_id == min(good, key=T.menu_key).plan_id
    assert len(sel["exclusions"]) == 2 and sel["n_legal_nonbaseline"] == 2
    none = T.select_pair(s, [base, bad], base)
    assert none["alt"] is None and len(none["exclusions"]) == 1
