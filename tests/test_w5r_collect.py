"""R2.1 section 4 worked fixture (mandatory regression), cache keys, retention and fallbacks. No real parents."""
import numpy as np
import pytest

from santa import w5_contract as W
from santa.io import Puzzle
from santa.verify import check_program
from santa.w5r_collect import (CpuTimeout, FixtureEnv, QStore, cpu_cap, hash_order, mix_executes_proposal,
                               online_run, pairs_from_rows, retain, visit)
from santa.w5r_features import NF, action_id
from santa.w5r_rank import PairSet

FIX = Puzzle("fix", (1,), (3, 5, 10, 20), 20)


class Scripted:
    """Student that proposes the menu entry at a fixed index at every state (fixture control of D's choices)."""
    def __init__(self, picks, scale=None):
        self.picks, self.scale = list(picks), np.ones(NF) if scale is None else scale
        self.calls = 0

    def decide(self, state, menu, F=None):
        from santa.w5r_features import raw_features, zfeatures
        i = min(self.picks[min(self.calls, len(self.picks) - 1)], len(menu) - 1)
        self.calls += 1
        F = raw_features(state, menu)
        Z = zfeatures(F, self.scale)
        return i, {"scores": [0.0] + [1.0] * (len(menu) - 1), "features": F.tolist(), "z": Z.tolist(),
                   "contrib_chosen": [], "error": None}


def _menus(env):
    s = W.root_state(FIX)
    m = env.menu(s)
    return s, m


def _idx(menu, plan):
    return next(i for i, p in enumerate(menu) if action_id(p) == action_id(plan))


def test_worked_fixture():
    env = FixtureEnv(FIX)
    store = QStore()
    s, m = _menus(env)
    iC = _idx(m, env.C)
    assert action_id(m[0]) == action_id(env.B)
    # the D student proposes C then Y (round 2: D always executes its proposal)
    t_menu = env.menu(W.apply(s, env.C))
    iY = _idx(t_menu, env.Y)
    pol = Scripted([iC, iY])
    rows, _ = visit(env, store, "fix", "D", 2, pol, "ckpt", scale=None)
    r1, r2 = rows
    # three programs, replayed with check_program
    lens = {}
    for name, plans in {"B": [env.B], "CX": [env.C, env.X], "CY": [env.C, env.Y]}.items():
        st_ = s
        for p in plans:
            st_ = W.apply(st_, p)
        end = env.complete(st_)
        prog, info = W.finish(FIX, end)
        assert check_program(FIX, prog) == info["replayed_len"]
        lens[name] = info["replayed_len"]
    assert lens == {"B": 5, "CX": 6, "CY": 7}
    # exactly two preference rows with the specified winners, never B vs Y
    assert r1["pair"]["lengths"] == [5, 6] and r1["pair"]["ids"] == [action_id(env.B), action_id(env.C)]
    assert r2["pair"]["lengths"] == [6, 7] and r2["pair"]["ids"] == [action_id(env.X), action_id(env.Y)]
    assert r1["prevention_correction"] and r2["second_decision_correction"]
    assert r1["executed"] == action_id(env.C) and r2["proposed"] == action_id(env.Y)
    assert r2["state_key"] != r1["state_key"] and r2["state_key"] == W.apply(s, env.C).state_key
    # exactly 3 distinct completed branches; Q(t, X) reused from Q(s, C) with no new completion
    assert store.counts["fresh"] == 3 and r2["queried"][0]["provenance"].startswith("reused")
    assert r2["queried"][0]["length"] == 6 and r2["student_second_choice_len"] == 7
    assert r2["e_inferior_at_root"] and not r2["recovery_after_mistake"]
    # independent replay confirms the reuse equality
    env2 = FixtureEnv(FIX)
    t = W.apply(s, env2.C)
    q_indep = W.finish(FIX, env2.complete(W.apply(t, env2.X)))[1]["replayed_len"]
    assert q_indep == r2["queried"][0]["length"]
    # retain both depths, build pairs
    other = [dict(r, arm="S") for r in rows]
    c = retain(other, rows)
    assert c["retained"] == 4
    pairs = pairs_from_rows(rows)
    assert len(pairs) == 2 and {tuple(p["ids"]) for p in pairs} == {(action_id(env.B), action_id(env.C)),
                                                                     (action_id(env.X), action_id(env.Y))}
    for p in pairs:
        d = p["d"]
        assert np.any(d != 0)
        ps = PairSet([p])
        w = np.zeros(NF) - 0.003 * ps.grad(np.zeros(NF))
        assert np.allclose(w, 0.003 * d / 2)          # winner's relative score rises
        assert float(w @ d) > 0


def test_student_proposal_always_queried_and_s_arm_executes_baseline():
    env = FixtureEnv(FIX)
    store = QStore()
    s, m = _menus(env)
    iC = _idx(m, env.C)
    rows, _ = visit(env, store, "fix", "S", 1, Scripted([iC, 1]), "ck")
    assert [q["index"] for q in rows[0]["queried"]] == [0, iC] and rows[0]["queried"][1]["reason"] == "proposal"
    assert rows[0]["executed"] == action_id(env.B)
    assert rows[0]["proposed"] == action_id(env.C) and rows[0]["executed_index"] == 0
    assert rows[1]["retention_reason"] == "terminal" or rows[1]["state_key"] == W.apply(s, env.B).state_key


def test_challenger_when_proposal_is_baseline_and_hash_order_stable():
    env = FixtureEnv(FIX)
    store = QStore()
    rows, _ = visit(env, store, "fix", "S", 1, Scripted([0, 0]), "ck")
    q = rows[0]["queried"]
    assert q[1]["reason"] == "hash_challenger" and rows[0]["proposal_status"] == "p_equals_baseline"
    s, m = _menus(env)
    assert hash_order(m, 1, s) == hash_order(m, 1, s)
    assert mix_executes_proposal(2, "x") and isinstance(mix_executes_proposal(1, "x"), bool)


def test_labels_identical_snapshots_and_rewind():
    env = FixtureEnv(FIX)
    s, m = _menus(env)
    key0, pre = s.state_key, s.prefix
    t = W.apply(s, env.C)
    assert s.state_key == key0 and s.prefix == pre and t.state_key != key0 and env.menu(t)[0].writes != m[0].writes
    store = QStore()
    r1, _ = store.q(env, s, env.B)
    r2, _ = store.q(env, s, env.C)
    assert r1["state_key"] == r2["state_key"] == key0 and s.state_key == key0       # rewind leaves parent unchanged


def test_cache_keys_and_duplicate_costs():
    env = FixtureEnv(FIX)
    store = QStore()
    s = W.root_state(FIX)
    p1 = W.make_plan([("+", 1, 1, 2)], "joint", "t")
    p2 = W.make_plan([("+", 2, 1, 3)], "joint", "t")
    pj = W.make_plan([("+", 1, 1, 2), ("+", 2, 1, 3)], "joint", "t")
    a = W.apply(W.apply(s, p1), p2)
    b = W.apply(s, pj)
    assert a.values == b.values and a.state_key != b.state_key
    nxt = W.make_plan([("+", 3, 2, 5)], "joint", "t")
    assert QStore.key(env, a, nxt) != QStore.key(env, b, nxt)
    store.q(env, a, nxt); store.q(env, a, nxt)
    assert store.counts["fresh"] == 1 and store.counts["cache_mem"] == 1
    # covers are part of the key
    c = W.make_plan([("+", 3, 2, 5)], "joint", "t", covers=(5,))
    assert QStore.key(env, a, nxt) != QStore.key(env, a, c)


def test_dropped_writes_change_replayed_length():
    tiny = Puzzle("tiny", (1,), (3,), 8)
    env = FixtureEnv(tiny)
    s = W.root_state(tiny)
    plan = W.make_plan([("+", 1, 1, 2), ("+", 2, 2, 4), ("+", 2, 1, 3)], "joint", "t", covers=(3,))
    rec, _ = QStore().q(env, s, plan)
    assert rec["committed"] == 3 and rec["length"] == 2         # 4 is never used: the allocator drops it


def test_arm_dropout_paired():
    a = [{"round": 1, "parent": "p", "depth": 1, "complete": True, "pair": None},
         {"round": 1, "parent": "p", "depth": 2, "complete": True, "pair": None}]
    b = [dict(a[0]), dict(a[1], complete=False)]
    retain(a, b)
    assert a[0]["retention"] == b[0]["retention"] == "retained"
    assert a[1]["retention"] == b[1]["retention"] == "excluded"
    assert pairs_from_rows(a) == []


def test_heldout_rows_cannot_enter_fitting():
    rows = [{"retention": "retained", "round": 1, "arm": "D", "depth": 1, "parent": "held",
             "pair": {"ids": ["a", "b"], "d": [1.0] * NF}}]
    with pytest.raises(ValueError):
        PairSet(pairs_from_rows(rows), allowed_parents={"train"})


def test_online_fallback_and_cpu_cap():
    env = FixtureEnv(FIX)

    def boom(s, menu, step):
        raise RuntimeError("bad")
    r = online_run(env, "fix", boom, ctl_len=5)
    assert r["status"] == "error" and r["retained_length"] == 5
    ok = online_run(env, "fix", lambda s, m, k: (0, {"error": None}), ctl_len=5)
    assert ok["status"] == "ok" and ok["length"] == 5 and ok["retained_length"] == 5
    with pytest.raises(CpuTimeout):
        with cpu_cap(0.05):
            while True:
                sum(range(1000))
