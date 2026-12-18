"""R2.1 section 3 golden tests, menu preparation and deployment rule edge cases. Synthetic only."""
import numpy as np
import pytest

from santa import w5_contract as W
from santa.io import Puzzle
from santa.w5r_features import (FEATURE_NAMES, NF, StateCtx, _reach, _reach_u, action_id, features, make_scale,
                                prepare_menu, raw_features, zfeatures)
from santa.w5r_policy import Policy


def st(starts, targets, limit=20):
    return W.root_state(Puzzle("g", tuple(starts), tuple(targets), limit))


def pl(writes, covers=(), kind="independent"):
    return W.make_plan(writes, kind, "t", covers=covers)


PLAN = [("+", 1, 1, 2), ("+", 2, 1, 3)]


def test_golden_goals_13_17():
    s = st((1, 10), (13, 17))
    f = features(StateCtx(s), pl(PLAN))
    # D = {13} only: 17 is not reachable (and 10-3 = 7 is not a goal here)
    assert f[FEATURE_NAMES.index("newly_reachable")] == 0.5
    assert f[FEATURE_NAMES.index("best_helper")] == 0.5
    assert f[FEATURE_NAMES.index("shared_helpers")] == 0.0
    assert f[FEATURE_NAMES.index("direct")] == 0.0 and f[FEATURE_NAMES.index("chained")] == 0.5


def test_golden_goals_7_13_sharing():
    s = st((1, 10), (7, 13))
    f = features(StateCtx(s), pl(PLAN))
    d = dict(zip(FEATURE_NAMES, f))
    assert d["newly_reachable"] == 1 and d["best_helper"] == 1 and d["shared_helpers"] == 0.5
    assert d["direct"] == 0 and d["chained"] == 0.5
    assert d["length"] == pytest.approx(np.log1p(2)) and d["setup"] == 1.0 and d["efficiency"] == 0.0
    assert d["progress_cost"] == pytest.approx(d["length"]) and d["progress_reach"] == pytest.approx(1.0)


def test_reach_operations():
    assert _reach(2, {6, 3}, {6, 3})            # exact division
    assert not _reach(2, {7, 3}, {7, 3})        # inexact division, no other route
    assert _reach(5, {3, 8}, {3, 8})            # ordered subtraction 8-3
    assert _reach(8, {4}, {4}) and _reach(16, {4}, {4}) and _reach(1, {4}, {4})   # equal operands
    assert _reach(7, {3, 4}, {3, 4})  # 3+4
    assert not _reach(3, {1}, {1})
    assert _reach_u(7, 3, {10, 3}) and _reach_u(13, 3, {10, 3}) and not _reach_u(17, 3, {10, 3})
    assert _reach_u(3, 6, {2, 6}) and _reach_u(3, 2, {6, 2})     # 6/2 and 6/2 as b/u


def test_limit_and_positivity():
    s = st((2,), (4, 3), limit=4)
    f = features(StateCtx(s), pl([("+", 2, 2, 4)], covers=(4,)))
    assert f[FEATURE_NAMES.index("direct")] == 0.5       # 4 is a target; 3 not reachable (1 absent)


def test_existing_reuse_counts_nonstart_values_in_A():
    s0 = st((1,), (5, 9))
    s1 = W.apply(s0, pl([("+", 1, 1, 2), ("+", 2, 2, 4)]))
    f = features(StateCtx(s1), pl([("+", 4, 1, 5), ("+", 5, 4, 9)], covers=(5, 9)))
    assert f[5] == pytest.approx(2 / 4)       # operands 4 (A, not a start) and 4 again; 1 and 5 do not count


def test_menu_prepare_duplicates_permutation_order():
    s = st((1,), (3, 5))
    base = pl([("+", 1, 1, 2), ("+", 2, 1, 3)], covers=(3,), kind="baseline")
    alt = pl([("+", 1, 1, 2), ("+", 2, 2, 4)], covers=(5,))
    dup = pl([("+", 1, 1, 2), ("+", 2, 1, 3)], covers=(3,))
    m1, d1 = prepare_menu([alt, dup, base], base, s)
    m2, _ = prepare_menu([base, alt], base, s)
    assert [action_id(p) for p in m1] == [action_id(p) for p in m2] and len(m1) == 2 and d1
    assert action_id(m1[0]) == action_id(base)
    # same writes, different covers: distinct actions (plan_id omits covers)
    alt2 = pl([("+", 1, 1, 2), ("+", 2, 2, 4)], covers=(3,))
    m3, _ = prepare_menu([base, alt, alt2], base, s)
    assert len(m3) == 3 and action_id(alt) != action_id(alt2) and alt.plan_id == alt2.plan_id
    with pytest.raises(W.ContractError):                  # baseline must match including covers
        prepare_menu([pl(base.writes, covers=(5,)), alt], base, s)
    with pytest.raises(W.ContractError):
        prepare_menu([pl([("+", 1, 3, 4)])], base, s)     # invalid plan


def test_operand_order_is_a_distinct_transition():
    s = st((1,), (4,))
    a = pl([("+", 1, 1, 2), ("+", 2, 1, 3), ("+", 3, 1, 4)], covers=(4,), kind="baseline")
    b = pl([("+", 1, 1, 2), ("+", 1, 2, 3), ("+", 3, 1, 4)], covers=(4,))
    assert a.plan_id == b.plan_id                         # the pinned id sorts commutative operands
    m, d = prepare_menu([a, b], a, s)
    assert len(m) == 1 and d                              # same action_id: second dropped and logged


def test_scale_and_z():
    assert np.all(make_scale(None) == 1) and np.all(make_scale(np.zeros((3, NF))) == 1)
    x = np.zeros((2, NF)); x[:, 0] = 2.0
    sc = make_scale(x)
    assert sc[0] == pytest.approx(2.0) and sc[1] == 1.0
    F = np.zeros((3, NF)); F[1, 0] = 100.0
    Z = zfeatures(F, sc)
    assert np.all(Z[0] == 0) and Z[1, 0] == 5.0
    with pytest.raises(W.ContractError):
        zfeatures(np.full((2, NF), np.nan), sc)


ALTS = [[("+", 1, 1, 2), ("+", 2, 2, 4), ("+", 4, 1, 5)], [("+", 1, 1, 2), ("+", 2, 2, 4), ("+", 4, 2, 6)],
        [("+", 1, 1, 2), ("+", 2, 2, 4), ("+", 4, 4, 8)], [("+", 1, 1, 2), ("+", 2, 2, 4), ("*", 4, 4, 16)],
        [("+", 1, 1, 2), ("+", 2, 2, 4), ("*", 4, 2, 8)], [("+", 1, 1, 2), ("+", 2, 2, 4), ("-", 4, 1, 3)],
        [("+", 1, 1, 2), ("+", 2, 1, 3), ("*", 3, 3, 9)]]


def _menu_n(n):
    s = st((1,), (50,), limit=1000)
    base = pl([("+", 1, 1, 2), ("+", 2, 2, 4)], covers=(50,), kind="baseline")
    alts = [pl(ALTS[i], covers=(50,)) for i in range(n - 1)]
    return s, prepare_menu([base] + alts, base, s)[0]


@pytest.mark.parametrize("n", [1, 8])
def test_policy_menu_sizes_and_baseline_zero(n):
    s, menu = _menu_n(n)
    assert len(menu) == n
    pol = Policy(np.ones(NF), np.ones(NF))
    F, Z, sc = pol.score_menu(s, menu)
    assert sc[0] == 0.0 and Z.shape == (n, NF)
    i, det = pol.decide(s, menu)
    assert 0 <= i < n and (n > 1 or i == 0)


def test_policy_ties_threshold_and_fallback():
    s, menu = _menu_n(4)
    zero = Policy(np.zeros(NF), np.ones(NF))
    assert zero.decide(s, menu)[0] == 0                   # all ties at zero: baseline
    pol = Policy(np.ones(NF), np.ones(NF))
    i, det = pol.decide(s, menu)
    top = max(det["scores"][1:])
    if top > 1e-12:
        tied = [k for k in range(1, 4) if det["scores"][k] >= top - 1e-12]
        assert i == min(tied, key=lambda k: (menu[k].plan_id, action_id(menu[k])))
    bad = Policy(np.full(NF, np.nan), np.ones(NF))
    j, d = bad.decide(s, menu)
    assert j == 0 and d["error"]
    neg = Policy(-np.ones(NF), np.ones(NF))
    assert neg.decide(s, menu)[0] in range(4)
    assert Policy(np.ones(NF), np.ones(NF)).decide(s, menu[:1])[0] == 0


def test_policy_has_no_teacher_calls():
    import inspect
    from santa import w5r_policy
    src = inspect.getsource(w5r_policy)
    assert "complete(" not in src and "Completion" not in src and "finish(" not in src
