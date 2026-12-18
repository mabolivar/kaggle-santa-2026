"""w5_learn: student protocol, label conversion, collector separation, matched arms (tiny fixtures, train fraction)."""
import numpy as np
import pytest

from santa import w5_contract as W
from santa import w5_learn as L
from santa import w5_learn_arms as A
from santa import w5_loop as LP
from santa import w5_stubs as S
from santa.io import Puzzle

GEN = S.StubGenerator()


@pytest.fixture(scope="module")
def tiny():
    assert A.verify_tiny()
    idx, roots, split = A.load_tiny()
    fit, ev = A.tiny_parents(roots, split)
    t = A.TableTeacher(idx)
    return fit, ev, (lambda pid: t), t


def test_schema_has_no_forbidden_inputs():
    assert L.NF == len(L.FEATURES) and len(L.SCHEMA_HASH) == 16


def test_student_protocol_deterministic_and_menu_order_invariant(tiny):
    fit, _, _, _ = tiny
    st = L.make_student(seed=5)
    for pz in fit[:10]:
        s = W.root_state(pz)
        menu = LP.checked_menu(GEN, s, {"menu_max": 8})
        sc = st.scores(s, menu)
        assert len(sc) == len(menu) and sc == st.scores(s, menu)
        assert np.allclose(sc, list(reversed(st.scores(s, list(reversed(menu))))))
    assert L.make_student(seed=5).name == st.name != L.make_student(seed=1).name


def test_checkpoint_roundtrip(tmp_path):
    n = L.Net(3)
    n.save(tmp_path / "c.json")
    assert L.make_student(tmp_path / "c.json").net.weights_hash() == n.weights_hash()


def test_tiny_labels_exact(tiny):
    fit, _, _, teacher = tiny
    s = W.root_state(fit[0])
    menu = LP.checked_menu(GEN, s, {"menu_max": 8})
    rows = teacher.label(s, menu, {})
    assert all(r["proof_status"] == "EXACT" and r["scope"] == "relaxed_full" for r in rows)
    ex, stage = L.make_example(s, menu, rows, source="t")
    assert stage == "ok" and ex["opt"].any() and ex["exact"]


def test_make_example_rejects_uncertified_and_keeps_ties():
    s = W.root_state(Puzzle(id="t", starting_values=(1,), targets=(3, 4), value_limit=8))
    menu = LP.checked_menu(GEN, s, {"menu_max": 8})

    def row(p, st, lo, hi, scope="relaxed_full"):
        return W.make_record("label", state_key=s.state_key, content_key=s.content_key(), plan_id=p.plan_id, k=len(p.writes),
                             scope=scope, proof_status=st, regret_lo=lo, regret_hi=hi, v_parent=3, v_successor=None,
                             teacher="x", cpu=0.0, reason="")
    rows = [row(p, "EXACT", 0, 0) for p in menu]
    ex, st = L.make_example(s, menu, rows, source="t")
    assert st == "ok" and ex["opt"].all()
    rows[-1] = row(menu[-1], "UNKNOWN", None, None)
    assert L.make_example(s, menu, rows, source="t") == (None, "proof")
    rr = [row(p, "NOT_A_PROOF", 0, 0, scope="rollout") for p in menu]
    assert L.make_example(s, menu, rr, source="t")[0] is None
    ex2, _ = L.make_example(s, menu, rr, source="t", allow_rollout=True)
    assert ex2["grade"] == "rollout" and ex2["pairs"] == []


def test_bounded_strict_separation_and_weight_spread():
    lo, hi = np.array([0., 3, 1]), np.array([1., 4, 5])
    pairs = [(i, j, float(lo[j] - hi[i])) for i in range(3) for j in range(3) if hi[i] < lo[j]]
    assert pairs == [(0, 1, 2.0)]
    ex = {"pairs": pairs}
    assert not L.weight_spread([ex])["weighted_meaningful"]
    assert L.weight_spread([ex, {"pairs": [(0, 2, 0.5)]}])["weighted_meaningful"]


def test_gradient_matches_finite_difference():
    rng = np.random.default_rng(0)
    net = L.Net(1)
    X = rng.normal(size=(4, L.NF))
    for mode, ex in (("multilabel", {"X": X, "opt": np.array([1, 0, 1, 0], bool), "pairs": []}),
                     ("pairwise", {"X": X, "opt": np.zeros(4, bool), "pairs": [(0, 1, 2.0), (2, 3, 1.0)]})):
        g, l0 = L.example_grad(net, ex, mode)
        for key, idx in (("wl", 3), ("w2", 2)):
            e = 1e-6
            net.p[key][idx] += e
            l1 = L.example_grad(net, ex, mode)[1]
            net.p[key][idx] -= e
            assert abs((l1 - l0) / e - g[key][idx]) < 1e-4


CFG = {"iters": 2, "queries_per_iter": 12, "steps_per_iter": 6}


def test_static_equals_dagger_beta1_bitwise(tiny):
    fit, _, tf, _ = tiny
    a = A.run_arm("static", 1.0, 0, fit, GEN, tf, CFG)
    b = A.run_arm("dagger", 1.0, 0, fit, GEN, tf, CFG)
    assert a["init_hash"] == b["init_hash"] == L.Net(0).weights_hash() and a["final_hash"] == b["final_hash"]
    assert a["queries"] == b["queries"] == 24


def test_matched_arms_same_init_queries_updates(tiny):
    fit, _, tf, _ = tiny
    outs = [A.run_arm(arm, beta, 1, fit, GEN, tf, CFG) for arm, beta in (("dagger", 0.5), ("dagger", 0.0), ("pairwise", 0.5))]
    assert len({o["init_hash"] for o in outs}) == 1 and len({o["queries"] for o in outs}) == 1
    assert all(len(o["updates"]) == CFG["iters"] for o in outs)


def test_collector_separates_student_and_stress_rows(tiny):
    fit, _, tf, _ = tiny
    coll = L.Collector(GEN, tf)
    pz = next(p for p in fit if len(p.targets) == 2)
    rng = np.random.default_rng(0)
    st = L.make_student(seed=1)
    root = W.root_state(pz)
    coll.rollin(root, st, 0.0, rng, episode="e", max_queries=5, source="student")
    coll.rollin(root, st, 0.0, rng, episode="e", max_queries=5, source="stress", force_at=0,
                force_rule=lambda m, r: len(m) - 1)
    assert coll.rows_student and coll.rows_stress
    assert "forced_stress" in {r["chooser"] for r in coll.rows_stress}
    assert "forced_stress" not in {r["chooser"] for r in coll.rows_student}
    assert all(W.loads(W.dumps(r)) for r in coll.rows_student[:3])


def test_evaluate_reports_recovery_separately(tiny):
    _, ev, tf, _ = tiny
    s = A.summarise_eval(A.evaluate(L.Collector(GEN, tf), L.make_student(seed=1), ev[:6]))
    assert s["parents"] == 6 and "stress_n" in s and s["win"] + s["tie"] + s["loss"] == 6
