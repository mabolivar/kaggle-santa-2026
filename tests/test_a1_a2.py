"""A1 (forward DFS helper ranking) and A2 (matched backward search) units, owner comment
7857388132 on PR #1."""
import random
import sys
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]

from pulse_reference import relaxed_writes  # noqa: E402
from santa.a2_search import (ARMS, CpuConstructor, ordered_unique_children,  # noqa: E402
                             run_arm)
from santa.arithmetic import one_step_inverse  # noqa: E402
from santa.fwd_dfs import dfs_search, helper_rank, inverse_counts  # noqa: E402
from santa.fwd_pulse import _moves  # noqa: E402
from santa.io import Puzzle  # noqa: E402
from santa.pulse_types import replay_recipes  # noqa: E402
from santa.target_pulse import _children  # noqa: E402
from santa.verify import check_program  # noqa: E402


# ------------------------------------------------------------------------------- A1
def test_a1_owner_example_ranks_5_first():
    S = {2, 3}
    order, hits, _ = helper_rank(S, {10, 15, 20, 25}, _moves(sorted(S), S, 100), 100)
    assert order[0] == 5 and hits[5] == {10, 15, 25}


def test_a1_owner_example_keeps_zero_hit_helper():
    S = {2}
    order, hits, _ = helper_rank(S, {10}, _moves(sorted(S), S, 100), 100)
    assert 4 in order and not hits


def test_a1_inverse_counts_match_one_step_inverse():
    rng = random.Random(1)
    for _ in range(3000):
        lim = rng.randint(10, 300)
        S = set(rng.sample(range(1, lim + 1), rng.randint(1, 5)))
        t = rng.randint(1, lim)
        assert set(inverse_counts(t, S, lim)) == one_step_inverse(t, S, lim)


def test_a1_tiny_parity_both_orders():
    V = range(1, 11)
    for size in (1, 2):
        for s in combinations(V, size):
            for m in (1, 2, 3):
                for t in combinations([v for v in V if v not in s], m):
                    S, T = frozenset(s), frozenset(t)
                    want = relaxed_writes(set(S), set(T), 10)
                    for ranked in (False, True):
                        r = dfs_search(S, T, 10, ranked=ranked)
                        assert r.U == r.L == want, (s, t, ranked)
                        assert T <= replay_recipes(S, r.program, 10)


def test_a1_cap_keeps_valid_bound():
    rng = random.Random(5)
    for _ in range(20):
        lim = rng.choice([30, 60])
        S = frozenset(rng.sample(range(2, lim // 2), 2))
        T = frozenset(rng.sample([v for v in range(1, lim + 1) if v not in S], 4))
        want = relaxed_writes(set(S), set(T), lim, max_depth=8)
        if want is None:
            continue
        for ranked in (False, True):
            for cap in (0.0, 0.003):
                r = dfs_search(S, T, lim, ranked=ranked, cap_s=cap, completion=False)
                assert r.L <= want
                if r.U is not None:
                    assert r.U >= want and T <= replay_recipes(S, r.program, lim)
            r = dfs_search(S, T, lim, ranked=ranked, max_stack=3, completion=False)
            assert r.L <= want


# ------------------------------------------------------------------------------- A2
def _puzzle():
    return Puzzle("a2_test", (3, 5, 7), (1234, 4321, 999, 2026), 10**6, registers=48)


def test_a2_same_root_and_calibration_across_arms():
    p = _puzzle()
    seeds = set()
    for arm in ARMS:
        prog, rec = run_arm(p, arm, 0.3)
        seeds.add((rec["seed_U"], rec["rate"]))
        assert prog and check_program(p, prog) == rec["U"] <= rec["seed_U"]
    assert len(seeds) == 1


def test_a2_ordered_children_identical_and_sorted():
    p = _puzzle()
    c1, c2 = CpuConstructor(p, 5), CpuConstructor(p, 5)
    c1.calibrate()
    c2.calibrate()
    k1 = ordered_unique_children(c1, c1.root())
    k2 = ordered_unique_children(c2, c2.root())
    assert [(k.D, k.g) for k in k1] == [(k.D, k.g) for k in k2]
    f = [k.g + c1.h(k.D) for k in k1]
    assert f == sorted(f)
    raw = _children(c1.gen, c1.root(), c1.look)
    assert {k.D for _, k in raw} == {k.D for k in k1}
    for k in k1:                                   # lowest g kept per demand set
        assert k.g == min(ch.g for _, ch in raw if ch.D == k.D)
    rec = ordered_unique_children(c1, c1.root(), ranked=False)
    first_seen = []
    for _, ch in raw:
        if ch.D not in first_seen:
            first_seen.append(ch.D)
    assert [k.D for k in rec] == first_seen


def test_a2_dfs_safe_cut_only():
    p = _puzzle()
    prog, rec = run_arm(p, "dfs", 0.5)
    assert check_program(p, prog) == rec["U"]
    assert rec["stats"].get("dfs_pops", 0) > 0
