"""Forward Pulse units U1-U4 (plan 2026-12-18-1617). Select a unit with `-k u1` .. `-k u4`.

Brute-force set: the 5,430 tiny cases of tests/test_target_pulse.py::test_all_modes_5430
(starts of size 1-2 from 1..10, 1-3 targets, limit 10), reference pulse_reference.relaxed_writes.
On these cases a root `decide` call or the first completion usually settles the answer, so the
sweeps also run with the bound and completion switched off (lb=False, completion=False) and with
a tiny decide allowance, which forces the queue, dominance and L to do the work.

Every sweep runs the full 5,430 set (the whole file takes well under a minute), so there is no
FWD_FULL switch.
"""
import random
import sys
from functools import lru_cache
from itertools import combinations
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pulse_reference import relaxed_writes  # noqa: E402
from santa.fwd_pulse import (DominanceStore, LBTable, Result, _Cap, _Engine, _unroll,  # noqa: E402
                             _Node, ids_min_writes, search)
from santa.helper_pulse import decide  # noqa: E402
from santa.pulse_types import Limits, Query, replay_recipes  # noqa: E402

LIMIT = 10


@lru_cache(maxsize=None)
def tiny_cases():
    """The 5,430 cases of test_all_modes_5430 with their BFS optimum, in the same order."""
    V = range(1, 11)
    out = []
    for size in (1, 2):
        for s in combinations(V, size):
            S = frozenset(s)
            for m in (1, 2, 3):
                for t in combinations([v for v in V if v not in S], m):
                    T = frozenset(t)
                    out.append((S, T, relaxed_writes(S, T, LIMIT)))
    assert len(out) == 5430
    return tuple(out)


@lru_cache(maxsize=None)
def medium_cases():
    """Deterministic harder cases (limits 30-100, 3-5 targets) with the U1 optimum."""
    rng = random.Random(7)
    out = []
    for _ in range(40):
        lim = rng.choice([30, 60, 100])
        S = frozenset(rng.sample(range(2, lim // 2), rng.choice([1, 2])))
        T = frozenset(rng.sample([v for v in range(1, lim + 1) if v not in S], rng.choice([3, 4, 5])))
        out.append((S, T, lim, ids_min_writes(S, T, lim, canonical=True)))
    return tuple(out)


def check_result(r: Result, S, T, limit, want):
    assert r.U == want and r.L == want and r.tag == "proved", (sorted(S), sorted(T), r.U, r.L)
    assert len(r.program) == r.U
    assert T <= replay_recipes(S, r.program, limit)
    Ls = [t[2] for t in r.trace]
    assert all(a <= b for a, b in zip(Ls, Ls[1:])), r.trace


# ------------------------------------------------------------------------------------- U1
def test_u1_ids_parity_and_canonical_expansions():
    for S, T, want in tiny_cases():
        st_off, st_on = {}, {}
        a = ids_min_writes(S, T, LIMIT, stats=st_off)
        b = ids_min_writes(S, T, LIMIT, canonical=True, stats=st_on)
        assert a == want and b == want, (sorted(S), sorted(T), a, b, want)
        assert st_on["expansions"] <= st_off["expansions"], (sorted(S), sorted(T))


def test_u1_engine_canonical_parity():
    """The canonical order inside the engine (dominance off) on the 5,430 cases."""
    for S, T, want in tiny_cases():
        r = search(S, T, LIMIT, dominance=False, canonical=True, lb=False, completion=False)
        check_result(r, S, T, LIMIT, want)


def test_u1_medium_canonical_matches_plain():
    for S, T, lim, want in medium_cases()[:12]:
        assert ids_min_writes(S, T, lim) == want


# ------------------------------------------------------------------------------------- U2
@pytest.mark.parametrize("R", [1, 4, 64, None])
def test_u2_dominance_parity(R):
    for S, T, want in tiny_cases():
        r = search(S, T, LIMIT, dominance=True, canonical=False, R=R, lb=False, completion=False)
        check_result(r, S, T, LIMIT, want)


def test_u2_pop_recheck_and_generation_prunes_fire():
    """The R=1 sweep reaches the pop-time re-check (only after an eviction); R=64 prunes at
    generation."""
    pop = gen = 0
    for S, T, lim, want in medium_cases()[:15]:
        pop += search(S, T, lim, R=1, lb=False, completion=False).stats["prune_dominance_pop"]
        gen += search(S, T, lim, R=64, lb=False, completion=False).stats["prune_dominance"]
    assert pop > 0 and gen > 0, (pop, gen)


@pytest.mark.parametrize("R", [1, 64])
def test_u2_dominance_parity_medium(R):
    for S, T, lim, want in medium_cases()[:15]:
        r = search(S, T, lim, R=R, lb=False, completion=False, dive=1)
        check_result(r, S, T, lim, want)


def test_u2_canonical_with_dominance_raises():
    with pytest.raises(ValueError):
        search({2}, {1, 4}, 10, dominance=True, canonical=True)


def test_u2_cheaper_superset_arrives_second():
    """A costlier state X is kept first; a cheaper superset Y arrives later. At X's pop the
    store must report X dominated (by Y, not by X's own label), so X's descendants are never
    generated. A later state (X | {w}, g+1) with w in Y is dominated as well."""
    bit = {v: 1 << i for i, v in enumerate([1, 2, 3, 4, 5, 6])}
    m = lambda vals: sum(bit[v] for v in vals)  # noqa: E731
    ds = DominanceStore(R=4)
    X, Y = {2, 3, 4}, {2, 3, 4, 5}
    ds.insert(m(X), 0, len(X), 3, lid=0)
    assert not ds.dominated(m(X), 0, len(X), 3, exclude=0)        # own label does not count
    assert ds.dominated(m(X), 0, len(X), 3)                         # same state arriving again
    assert not ds.dominated(m(Y), 0, len(Y), 2)                     # not yet
    ds.insert(m(Y), 0, len(Y), 2, lid=1)
    assert ds.dominated(m(X), 0, len(X), 3, exclude=0)              # X is dropped at its pop
    assert ds.dominated(m(X | {5}), 0, len(X) + 1, 4)               # and its child too
    assert not ds.dominated(m(X | {6}), 0, len(X) + 1, 4)           # 6 not in Y
    assert not ds.dominated(m(Y), 0, len(Y), 2, exclude=1)          # Y is not dominated by X
    # A' must contain A
    ds2 = DominanceStore(R=None)
    ds2.insert(m(Y), 0b0, len(Y), 2, lid=5)
    assert not ds2.dominated(m(X), 0b1, len(X), 3)
    ds2.insert(m(Y), 0b1, len(Y), 2, lid=6)
    assert ds2.dominated(m(X), 0b1, len(X), 3)


def test_u2_cap_r_evicts_oldest():
    ds = DominanceStore(R=1)
    ds.insert(0b011, 0, 2, 1, lid=0)
    ds.insert(0b101, 0, 2, 1, lid=1)          # evicts lid 0
    assert not ds.dominated(0b011, 0, 2, 1)
    assert ds.dominated(0b101, 0, 2, 1)


# ------------------------------------------------------------------------------------- U3
class _RecordingEngine(_Engine):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.seen = []

    def _lb_full(self, node):
        v = super()._lb_full(node)
        self.seen.append((node.S, v))
        return v


def _engine(S, T, limit, **kw):
    base = dict(cap_s=None, dominance=True, canonical=False, R=64, lb=True, completion=True,
                completion_share=0.2, dive=2, decide_limits=None, on_incumbent=None,
                initial_U=None)
    base.update(kw)
    return _RecordingEngine(S, T, limit, **base)


def test_u3_lb_never_overestimates():
    """LB <= true remaining writes (BFS from the state) at every state where LB was computed."""
    checked = 0
    for S, T, want in tiny_cases():
        for kw in (dict(completion=False), dict(completion=False, decide_limits={"max_nodes": 3}),
                   dict()):
            eng = _engine(S, T, LIMIT, **kw)
            r = eng.run()
            assert r.U == want and r.L == want
            for Sx, lbv in eng.seen:
                rem = relaxed_writes(Sx, T, LIMIT)
                assert lbv <= rem, (sorted(S), sorted(T), sorted(Sx), lbv, rem)
                checked += 1
    assert checked > 500


def test_u3_lb_never_overestimates_medium():
    for S, T, lim, want in medium_cases()[:10]:
        eng = _engine(S, T, lim, completion=False, decide_limits={"max_nodes": 40})
        r = eng.run()
        assert r.U == want == r.L
        root_lb = [v for Sx, v in eng.seen if Sx == S]
        assert all(v <= want for v in root_lb)


def _root(eng):
    S = eng.S0
    smask = 0
    for v in sorted(S):
        smask |= eng._b(v)
    n = len(eng.T - S)
    return _Node(S, sorted(S), smask, smask & eng.tbit, 0, n, n, None, None, 0)


def test_u3_interrupted_decide_not_stored():
    S, T, lim = frozenset({17}), frozenset({1, 32, 41, 55, 59}), 60
    eng = _engine(S, T, lim, completion=False, decide_limits={"max_nodes": 2})
    eng.U = 50
    node = _root(eng)
    lbv = eng._lb_full(node)
    assert eng.st["lb_unknown"] == 1
    assert eng.table.by_goals == {}
    assert len(T) <= lbv <= 10                         # optimum is 10
    # a complete exclusion is stored
    eng2 = _engine(S, T, lim, completion=False)
    eng2.U = 8                                          # allowance 8 - 1 - 0 - 5 = 2
    lbv2 = eng2._lb_full(_root(eng2))
    assert eng2.st["lb_infeasible"] == 1 and lbv2 == 5 + 2 + 1
    assert eng2.table.excluded(_root(eng2).smask, _root(eng2).amask) == 2


def test_u3_subset_inherits_same_goals_only():
    tb = LBTable()
    tb.store(0b1111, 0b0001, 3)
    assert tb.excluded(0b0111, 0b0001) == 3           # subset, same goals
    assert tb.excluded(0b1111, 0b0001) == 3           # itself
    assert tb.excluded(0b10111, 0b0001) == -1         # not a subset
    assert tb.excluded(0b0111, 0b0011) == -1          # different goals
    # semantic check: decide exclusions on a superset are valid for its subsets (BFS)
    checked = 0
    for sup in (frozenset({2, 3}), frozenset({4, 6}), frozenset({3, 7}), frozenset({5, 9})):
        for t in combinations([v for v in range(1, 11) if v not in sup], 3):
            T = frozenset(t)
            G = T - sup
            d = decide(Query(sup, G, G, LIMIT), 6, Limits())
            if d.exhausted < 0:
                continue
            for sub in (frozenset({min(sup)}), frozenset({max(sup)})):
                assert relaxed_writes(sub, T, LIMIT) >= len(G) + d.exhausted + 1
                checked += 1
    assert checked > 20


def test_u3_engine_table_inheritance_used():
    """Within a run, a state looked up after a superset entry with the same goals reuses it."""
    S, T, lim = frozenset({17}), frozenset({1, 32, 41, 55, 59}), 60
    eng = _engine(S, T, lim, completion=False)
    eng.U = 9
    root = _root(eng)
    sup_mask = root.smask | eng._b(18) | eng._b(19)
    eng.table.store(sup_mask, root.amask, 4)           # pretend: budgets 0..4 excluded on S+{18,19}
    lbv = eng._lb_full(root)                            # allowance 9-1-0-5 = 3 <= 4: no decide
    assert eng.st["lb_calls"] == 0 and eng.st["lb_table_hits"] == 1 and lbv == 5 + 4 + 1


# ------------------------------------------------------------------------------------- U4
def test_u4_no_cap_default_parity():
    for S, T, want in tiny_cases():
        r = search(S, T, LIMIT)
        check_result(r, S, T, LIMIT, want)


@pytest.mark.parametrize("kw", [dict(completion=False), dict(lb=False),
                                dict(decide_limits={"max_nodes": 3}, completion=False),
                                dict(dive=1, lb=False, completion=False),
                                dict(dive=3, lb=False, completion=False)])
def test_u4_no_cap_switch_matrix(kw):
    for S, T, want in tiny_cases():
        check_result(search(S, T, LIMIT, **kw), S, T, LIMIT, want)


def test_u4_no_cap_medium():
    for S, T, lim, want in medium_cases():
        for kw in (dict(), dict(decide_limits={"max_nodes": 30}),
                   dict(decide_limits={"max_nodes": 30}, completion=False)):
            check_result(search(S, T, lim, **kw), S, T, lim, want)


@pytest.mark.parametrize("cap", [0.0, 0.002, 0.02])
def test_u4_tiny_cap_bounds(cap):
    cases = [(S, T, lim, w) for S, T, lim, w in medium_cases() if w >= 8][:8]
    assert cases
    for S, T, lim, want in cases:
        for kw in (dict(decide_limits={"max_nodes": 30}), dict(lb=False),
                   dict(lb=False, completion=False)):
            r = search(S, T, lim, cap_s=cap, **kw)
            assert r.L <= want, (sorted(T), kw, r.L)
            if r.U is not None:
                assert want <= r.U == len(r.program)
                assert T <= replay_recipes(S, r.program, lim)
            assert r.tag == ("proved" if r.U == r.L else "best within T")
            Ls = [t[2] for t in r.trace]
            assert all(a <= b for a, b in zip(Ls, Ls[1:])), r.trace
            Us = [t[1] for t in r.trace if t[1] is not None]
            assert all(a >= b for a, b in zip(Us, Us[1:]))


def test_u4_tiny_cap_tiny_cases():
    for S, T, want in tiny_cases():
        r = search(S, T, LIMIT, cap_s=0.0, lb=False, completion=False)
        assert r.L <= want and (r.U is None or r.U >= want)


def test_u4_completion_share():
    S, T, lim = frozenset({7, 43}), frozenset({17, 27, 52, 94, 99}), 100
    for share in (0.2, 0.05):
        r = search(S, T, lim, cap_s=0.4, lb=False, completion_share=share)
        st = r.stats
        assert st["completion_calls"] >= 2
        # the first call is unconditional; later calls keep the total within the share
        # (slack: one call can overshoot its predicted cost)
        assert st["completion_cpu"] - st["completion_first_cpu"] <= share * st["cpu_s"] + 0.01, st


def test_u4_on_incumbent_and_initial_U():
    S, T, lim = frozenset({17}), frozenset({1, 32, 41, 55, 59}), 60
    seen = []
    r = search(S, T, lim, lb=False, on_incumbent=lambda p, u: seen.append((list(p), u)))
    assert r.U == r.L == 10 and seen
    assert [u for _, u in seen] == sorted({u for _, u in seen}, reverse=True)
    assert seen[-1][1] == 10 and len(seen[-1][0]) == 10
    # known 10-write program: nothing shorter exists, L reaches 10 without a program
    r2 = search(S, T, lim, initial_U=10, completion=False, decide_limits={"max_nodes": 30})
    assert r2.U is None and r2.program == [] and r2.L == 10 and r2.tag == "best within T"
    # initial_U above the optimum: the optimum is still found
    r3 = search(S, T, lim, initial_U=12, completion=False, lb=False)
    assert r3.U == 10 == r3.L


def test_u4_deterministic_without_cap():
    S, T, lim = frozenset({10, 12}), frozenset({4, 21, 23}), 30
    a = search(S, T, lim, completion=False)
    b = search(S, T, lim, completion=False)
    assert a.program == b.program and a.stats["expansions"] == b.stats["expansions"]


def test_u4_trivial_and_start_targets():
    r = search({3, 5}, {3, 5}, 10)
    assert r.U == 0 and r.L == 0 and r.tag == "proved" and r.program == []
    r = search({5, 6}, {1, 5, 7}, 8)
    assert r.U == r.L == 2


class _StopAt(_Engine):
    """Cap fired deterministically at the stop_at-th cap check (anywhere: generation, dive,
    pop)."""

    def __init__(self, stop_at, *a, **kw):
        super().__init__(*a, **kw)
        self.stop_at = stop_at

    def _check(self, force=False):
        self.ticks += 1
        if self.ticks >= self.stop_at:
            raise _Cap()


_STOP_CFGS = [dict(lb=False, completion=False, dive=1), dict(lb=False, completion=False, dive=2),
              dict(lb=False, completion=False, dive=3),
              dict(decide_limits={"max_nodes": 3}, completion=False),
              dict(dominance=False, canonical=True, lb=False, completion=False),
              dict(decide_limits={"max_nodes": 3})]


def _stop_sweep(S, T, lim, want, grow):
    """stop_at = 1, 2, ... (grow=None) or geometric (stop * grow) up to an uncapped run."""
    for kw in _STOP_CFGS:
        base = dict(cap_s=None, dominance=True, canonical=False, R=64, lb=True, completion=True,
                    completion_share=0.2, dive=2, decide_limits=None, on_incumbent=None,
                    initial_U=None)
        base.update(kw)
        stop = 1
        while True:
            eng = _StopAt(stop, S, T, lim, **base)
            r = eng.run()
            assert r.L <= want, (sorted(S), sorted(T), kw, stop, r.L)
            if r.U is not None:
                assert r.U >= want and len(r.program) == r.U
                assert T <= replay_recipes(S, r.program, lim)
            Ls = [t[2] for t in r.trace]
            assert all(a <= b for a, b in zip(Ls, Ls[1:])), (kw, stop, r.trace)
            if not r.stats.get("capped"):
                assert r.U == r.L == want
                break
            stop = stop + 1 if grow is None else max(stop + 1, int(stop * grow))


def test_u4_cap_at_every_check_tiny():
    for i, (S, T, want) in enumerate(tiny_cases()):
        if i % 13 == 0:
            _stop_sweep(S, T, LIMIT, want, None)


def test_u4_cap_at_every_check_medium():
    for S, T, lim, want in medium_cases()[:3]:
        _stop_sweep(S, T, lim, want, 1.5)


# ------------------------------------------------------------------------------------- U8
# Every sweep above runs with forced target writes on (the default). These check the switch,
# that the rule fires, the queue cap and the compact queue.
def test_u8_forced_off_parity():
    for S, T, want in tiny_cases():
        check_result(search(S, T, LIMIT, forced=False, lb=False, completion=False), S, T, LIMIT, want)
    for S, T, lim, want in medium_cases():
        check_result(search(S, T, lim, forced=False, lb=False, completion=False), S, T, lim, want)


def test_u8_forced_fires_and_never_hurts():
    fired = 0
    for S, T, lim, want in medium_cases():
        on = search(S, T, lim, lb=False, completion=False)
        off = search(S, T, lim, lb=False, completion=False, forced=False)
        assert on.U == off.U == want
        assert on.stats["forced"] > 0 or off.stats["expansions"] == on.stats["expansions"]
        fired += on.stats["forced"] > 0
    assert fired > 0


def test_u8_forced_ignored_with_canonical():
    for S, T, lim, want in medium_cases()[:10]:
        r = search(S, T, lim, canonical=True, dominance=False, lb=False, completion=False)
        assert r.U == want and r.stats["forced"] == 0


@pytest.mark.parametrize("mq", [1, 2, 5, 50, 500])
def test_u8_max_queue_bounds(mq):
    capped = 0
    for S, T, lim, want in medium_cases():
        for kw in (dict(lb=False, completion=False), dict(decide_limits={"max_nodes": 30})):
            r = search(S, T, lim, max_queue=mq, **kw)
            assert r.L <= want, (sorted(T), mq, kw, r.L)
            assert r.stats["max_heap"] <= mq
            if r.U is not None:
                assert want <= r.U == len(r.program)
                assert T <= replay_recipes(S, r.program, lim)
            if r.stats.get("capped"):
                capped += 1
                assert r.stats["cap_reason"] == "memory"
            else:
                assert r.U == r.L == want
            Ls = [t[2] for t in r.trace]
            assert all(a <= b for a, b in zip(Ls, Ls[1:])), r.trace
    if mq <= 5:
        assert capped > 0


def test_u8_max_queue_validation():
    with pytest.raises(ValueError):
        search(frozenset({1}), frozenset({5}), LIMIT, max_queue=0)


def test_u8_queued_states_are_compact():
    S, T, lim, want = max(medium_cases(), key=lambda c: c[3])
    eng = _Engine(S, T, lim, cap_s=None, dominance=True, canonical=False, R=64, lb=False,
                  completion=False, completion_share=0.2, dive=2, decide_limits=None,
                  on_incumbent=None, initial_U=None, max_queue=40)
    r = eng.run()
    assert r.stats.get("cap_reason") == "memory" and eng.heap
    for _, _, _, node in eng.heap:
        assert node.S is None and node.vals is None and node.smask is None
        eng._fill(node)                     # the rebuilt state matches its write chain
        prog = _unroll(node.prefix)
        assert node.S == frozenset(replay_recipes(S, prog, lim))
        assert node.vals == sorted(node.S) and len(prog) == node.g
        assert node.n == len(T - node.S)
