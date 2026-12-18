"""R2.2 amendments on scripted fixtures: singleton roots, timeout as missing supervision, symmetric exclusion at the
affected depth only, and the 40 CPU-s caps. The R2.1 worked fixture stays in test_w5r_collect.py."""
import sys
from pathlib import Path

import numpy as np

from santa import w5_contract as W
from santa.io import Puzzle
from santa.w5r_collect import CpuTimeout, FixtureEnv, QStore, pairs_from_rows, retain, visit
from santa.w5r_features import NF, action_id, prepare_menu
from test_w5r_collect import FIX, Scripted

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))


class SingletonRootEnv(FixtureEnv):
    """Root menu holds only the baseline B; after B the menu has a baseline and one real alternative."""
    def __init__(self, puzzle):
        super().__init__(puzzle)
        self.Z2 = W.make_plan([("+", 3, 3, 6), ("-", 6, 1, 5)], "joint", "fix", covers=(5,))

    def menu(self, state):
        if 4 not in state.values and 2 not in state.values:
            return prepare_menu([self.B], self.B, state)[0]
        if 3 in state.values and 5 not in state.values and 4 not in state.values:
            return prepare_menu([self.Z, self.Z2], self.Z, state)[0]
        return super().menu(state)


class TimeoutEnv(FixtureEnv):
    def __init__(self, puzzle, bad):
        super().__init__(puzzle)
        self.bad = bad

    def complete(self, state):
        if self.bad(state):
            raise CpuTimeout("cap")
        return super().complete(state)


def test_caps_are_forty():
    import w5r22_run as R22
    assert R22.OFFLINE_CAP == 40.0 and R22.ONLINE_CAP == 40.0
    assert R22.TOTAL == 3600.0 and sum(R22.CAPS.values()) == 3600.0
    assert R22.CAPS == {"offline": 2100.0, "checks": 1200.0, "tests": 300.0}


def test_singleton_root_zero_pairs_executes_sole_plan_and_regenerates_menu():
    env = SingletonRootEnv(FIX)
    store = QStore()
    rows, _ = visit(env, store, "fix", "D", 2, Scripted([0, 1]), "ck", cap=40.0)
    r1, r2 = rows
    assert r1["retention_reason"] == "singleton_menu" and not r1["complete"] and not r1.get("pair")
    assert r1["executed"] == action_id(env.B) and r1["queried"] == []
    s = W.root_state(FIX)
    t = W.apply(s, env.B)
    assert r2["state_key"] == t.state_key                     # the actual next menu was regenerated at the real successor
    assert r2["complete"] and r2["pair"]["lengths"] == [5, 6]
    assert r2["pair"]["ids"][0] == action_id(env.Z)
    # the root baseline Qroll is still computed once (it is Q(t, b2)) and reused, never a second completion
    assert store.counts["fresh"] == 2


def test_timeout_is_missing_never_a_loss():
    env = TimeoutEnv(FIX, lambda st: 4 in st.values and 8 not in st.values)      # every C branch times out
    store = QStore()
    rows, _ = visit(env, store, "fix", "D", 2, Scripted([1, 1]), "ck", cap=40.0)
    r1, r2 = rows
    assert store.counts["timeout"] == 1 and store.counts["fresh"] == 2     # B and Y completed; C timed out
    assert [q["status"] for q in r1["queried"]] == ["ok", "timeout"]
    assert not r1["complete"] and "pair" not in r1 and not r1.get("prevention_correction")
    assert not r2["complete"] and "pair" not in r2          # run continued from the legal state; nothing imputed
    assert pairs_from_rows(rows) == []
    # timed-out entries are cached as missing and never retried
    q, prov = store.q(env, W.root_state(FIX), env.C, cap=40.0)
    assert q["status"] == "timeout" and prov.startswith("cache")


def test_symmetric_exclusion_at_affected_depth_only():
    s_env = FixtureEnv(FIX)
    d_env = TimeoutEnv(FIX, lambda st: 8 in st.values)                              # only branch Y fails
    s_rows, _ = visit(s_env, QStore(), "fix", "S", 2, Scripted([1, 1]), "ck", cap=40.0)
    d_rows, _ = visit(d_env, QStore(), "fix", "D", 2, Scripted([1, 1]), "ck", cap=40.0)
    assert s_rows[0]["complete"] and d_rows[0]["complete"]
    assert not d_rows[1]["complete"]                                                # missing at depth 2 in D
    c = retain(s_rows, d_rows)
    assert s_rows[0]["retention"] == d_rows[0]["retention"] == "retained"           # root survives a missing successor
    assert s_rows[1]["retention"] == d_rows[1]["retention"] == "excluded"          # depth 2 dropped in BOTH arms
    assert c == {"retained": 2, "excluded": 2}
    prs = pairs_from_rows(s_rows + d_rows)
    assert len(prs) == 2 and all(p["visit"].endswith(":1:S") or p["visit"].endswith(":1:D") for p in prs)
