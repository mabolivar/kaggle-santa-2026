"""Wave 5 T: correctness of ProofTeacher labels against brute force on tiny reachable states."""
import itertools
import random

import pytest

from santa import w4_teacher as T4
from santa import w5_contract as W
from santa.io import Puzzle
from santa.w5_teacher import ProofTeacher

CAPS = {"query_cpu": 5.0, "kmax": 8, "full_max": 8, "group_max": 8, "succ_cpu_nowit": 5.0}


def _legal_writes(vals, limit):
    for a in sorted(vals):
        for b in sorted(vals):
            for op in ("+", "-", "*", "/"):
                v = W._ap(op, a, b)
                if v is not None and 0 < v <= limit and v not in vals:
                    yield (op, a, b, v)


def _plans(state, rng, n=12, kmax=3):
    """Random legal executable commitments of 1..kmax writes (shape rules are irrelevant for labelling)."""
    out, seen = [], set()
    for _ in range(n * 6):
        s, ws = state, []
        for _ in range(rng.randint(1, kmax)):
            opts = list(_legal_writes(set(state.values) | {w[3] for w in ws}, state.limit))
            if not opts:
                break
            ws.append(rng.choice(opts))
        if ws:
            p = W.make_plan(ws, "stress", "test")
            if p.plan_id not in seen:
                seen.add(p.plan_id)
                out.append(p)
        if len(out) >= n:
            break
    return out


def _walk(puz, rng, steps):
    s = W.root_state(puz)
    for _ in range(steps):
        if s.done:
            break
        opts = list(_legal_writes(set(s.values), s.limit))
        s = W.apply(s, W.make_plan([rng.choice(opts)], "stress", "test"))
    return s


def _tiny_parents():
    out = []
    for L in range(3, 9):
        for g in itertools.combinations(range(2, L + 1), 2):
            if set(g) <= T4.value_closure({1}, L):
                out.append(Puzzle(id=f"t{L}_{g[0]}_{g[1]}", starting_values=(1,), targets=g, value_limit=L))
    return out


def V(vals, goals, limit):
    return T4.bfs_min_writes(vals, goals, limit)


def test_relaxed_full_exact_matches_bruteforce_and_range():
    rng = random.Random(0)
    n = exact = strict = over1 = 0
    teacher = ProofTeacher(CAPS)
    for puz in _tiny_parents():
        for steps in (0, 1, 2):
            s = _walk(puz, rng, steps)
            if s.done:
                continue
            plans = _plans(s, rng, n=6)
            rows = teacher.label(s, plans)
            assert len(rows) == len(plans)
            for p, r in zip(plans, rows):
                succ = W.apply(s, p)
                bf = len(p.writes) + V(succ.values, succ.remaining, s.limit) - V(s.values, s.remaining, s.limit)
                assert 0 <= bf <= len(p.writes)                      # regret in [0, k]
                n += 1
                assert r["scope"] == "relaxed_full"
                assert r["regret_lo"] is None or r["regret_lo"] <= bf <= r["regret_hi"]
                if r["proof_status"] == "EXACT":
                    exact += 1
                    assert r["regret_lo"] == r["regret_hi"] == bf
                    strict += bf > 0
                    over1 += bf > 1
    assert n > 300 and exact == n                                      # tiny domain: always exact
    assert strict > 0 and over1 > 0                                    # detours and k-write regret above 1 occur


def test_pure_plan_exchange_certificate():
    puz = Puzzle(id="x", starting_values=(1,), targets=(2, 3, 5), value_limit=10)
    s = W.root_state(puz)
    p = W.make_plan([("+", 1, 1, 2), ("+", 2, 1, 3)], "stress", "t")
    r = ProofTeacher(CAPS).label(s, [p])[0]
    assert (r["proof_status"], r["regret_lo"], r["regret_hi"]) == ("EXACT", 0, 0)


def test_ties_all_minimisers_kept():
    puz = Puzzle(id="y", starting_values=(1,), targets=(4,), value_limit=8)
    s = W.root_state(puz)
    ps = [W.make_plan([("+", 1, 1, 2), ("+", 2, 2, 4)], "stress", "t"),
          W.make_plan([("+", 1, 1, 2), ("*", 2, 2, 4)], "stress", "t"),
          W.make_plan([("+", 1, 1, 2), ("+", 2, 1, 3)], "stress", "t")]
    rows = ProofTeacher(CAPS).label(s, ps)
    assert [r["regret_hi"] for r in rows] == [0, 0, 1] and all(r["proof_status"] == "EXACT" for r in rows)


def test_timeout_never_exact_loss():
    # absurdly small node cap: must degrade to BOUNDED/UNKNOWN, never an EXACT positive regret
    puz = Puzzle(id="z", starting_values=(1,), targets=(100003, 7000001), value_limit=10**7)
    s = W.root_state(puz)
    plans = [W.make_plan([("+", 1, 1, 2), ("+", 2, 2, 4)], "stress", "t"),
             W.make_plan([("+", 1, 1, 2), ("*", 2, 2, 4), ("*", 4, 4, 16)], "stress", "t")]
    rows = ProofTeacher({**CAPS, "max_nodes": 5, "query_cpu": 0.01, "full_max": 0}).label(s, plans)
    for r in rows:
        assert "interrupted" in r["reason"]                      # the cap really bit
        assert not (r["proof_status"] == "EXACT" and r["regret_lo"] > 0)
        assert r["proof_status"] in ("BOUNDED", "UNKNOWN")
        if r["proof_status"] == "UNKNOWN":
            assert r["regret_lo"] is None and r["regret_hi"] is None
