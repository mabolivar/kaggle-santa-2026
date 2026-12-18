"""R2.1 section 5: fit, gradient, normalisation, checkpoint determinism. Synthetic only."""
import numpy as np
import pytest

from santa.w5r_features import FEATURE_NAMES, NF
from santa.w5r_policy import Policy
from santa.w5r_rank import LR, PairSet, fit, load_checkpoint, save_checkpoint


def pair(parent, visit, d, rnd=1, ids=("w", "l")):
    return {"parent": parent, "round": rnd, "visit": visit, "ids": ids, "d": np.asarray(d, dtype=np.float64)}


def rand_pairs(seed=0, n=12):
    r = np.random.default_rng(seed)
    out = []
    for i in range(n):
        out.append(pair(f"p{i % 3}", f"v{i % 4}", r.normal(size=NF), ids=(f"w{i}", f"l{i}")))
    return out


def test_single_pair_step_at_zero():
    d = np.arange(1, NF + 1, dtype=np.float64) / 7
    ps = PairSet([pair("p", "v", d)])
    g = ps.grad(np.zeros(NF))
    assert np.allclose(g, -d / 2)
    w1 = np.zeros(NF) - 0.003 * g
    assert np.allclose(w1, 0.003 * d / 2)
    assert np.all(w1[d > 0] > 0)
    w, hist = fit(ps, steps=1)
    assert np.allclose(w, 0.003 * d / 2) and hist[1] <= hist[0]


def test_gradient_matches_finite_differences():
    ps = PairSet(rand_pairs())
    w = np.random.default_rng(1).normal(size=NF) * 0.3
    g = ps.grad(w)
    for j in range(NF):
        e = np.zeros(NF); e[j] = 1e-6
        fd = (ps.objective(w + e) - ps.objective(w - e)) / 2e-6
        assert fd == pytest.approx(g[j], abs=1e-7)


def test_count_normalisation_under_duplicates():
    base = [pair("p", "v", np.ones(NF)), pair("p", "v", -np.ones(NF) + 0.5, ids=("a", "b")),
            pair("q", "u", np.linspace(-1, 1, NF))]
    dup = base + [dict(base[0]), dict(base[0]), dict(base[2])]
    w = np.full(NF, 0.1)
    # duplicates inside a visit change the visit mean, so the weight is per visit, never per row count
    one_visit = [pair("p", "v", np.ones(NF)), pair("q", "u", np.linspace(-1, 1, NF))]
    dup_visit = [pair("p", "v", np.ones(NF)), pair("p", "v", np.ones(NF), ids=("x", "y")),
                 pair("q", "u", np.linspace(-1, 1, NF))]
    a, b = PairSet(one_visit), PairSet(dup_visit)
    assert a.objective(w) == pytest.approx(b.objective(w)) and np.allclose(a.grad(w), b.grad(w))
    assert PairSet(dup).n_parents == 2


def test_parent_and_visit_means():
    ps = PairSet([pair("a", "v1", np.ones(NF)), pair("a", "v2", np.ones(NF)), pair("b", "v1", np.ones(NF))])
    assert ps.wt.sum() == pytest.approx(1.0) and ps.n_parents == 2 and ps.n_visits == 3
    assert ps.wt[2] == pytest.approx(0.5)          # parent b alone carries half the mass


def test_empty_and_heldout_blocked():
    with pytest.raises(ValueError):
        PairSet([])
    with pytest.raises(ValueError):
        PairSet([pair("held", "v", np.ones(NF))], allowed_parents={"train"})
    PairSet([pair("train", "v", np.ones(NF))], allowed_parents={"train"})


def test_fit_monotone_and_deterministic(tmp_path):
    ps = PairSet(rand_pairs(3))
    w1, h1 = fit(ps)
    w2, h2 = fit(ps)
    assert np.array_equal(w1, w2) and h1 == h2 and len(h1) == 401
    assert all(h1[i + 1] <= h1[i] + 1e-10 for i in range(400))
    ck = save_checkpoint(tmp_path / "c.json", w1, np.ones(NF), [0, 1], ps.hash(), "cfg", h1, "sha")
    ck2, w, sc = load_checkpoint(tmp_path / "c.json")
    assert np.array_equal(w, w1) and ck2["checkpoint_hash"] == ck["checkpoint_hash"]
    with pytest.raises(FileExistsError):
        save_checkpoint(tmp_path / "c.json", w1, np.ones(NF), [0], "d", "c", h1, "s")
    # reload reproduces scores and choices exactly
    from santa import w5_contract as W
    from santa.io import Puzzle
    from santa.w5r_features import prepare_menu
    s = W.root_state(Puzzle("g", (1,), (50,), 1000))
    base = W.make_plan([("+", 1, 1, 2), ("+", 2, 2, 4)], "baseline", "t", covers=(50,))
    alts = [W.make_plan([("+", 1, 1, 2), ("+", 2, 2, 4), ("+", 4, k, 4 + k)], "joint", "t", covers=(50,)) for k in (1, 2, 4)]
    menu = prepare_menu([base] + alts, base, s)[0]
    a, b = Policy(w1, np.ones(NF)), Policy(w, sc)
    i1, d1 = a.decide(s, menu); i2, d2 = b.decide(s, menu)
    assert i1 == i2 and np.allclose(d1["scores"], d2["scores"], atol=1e-12, rtol=0)
    # winner relative score rises: contributions decompose the chosen score
    if i1:
        assert sum(d1["contrib_chosen"]) == pytest.approx(d1["scores"][i1], abs=1e-12)
