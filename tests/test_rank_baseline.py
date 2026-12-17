import unittest
from pathlib import Path

import numpy as np

from santa import dagger
from santa import rank_baseline as rb
from santa.io import load_puzzles

DATA = Path(__file__).resolve().parents[1] / "data" / "practice_puzzles.csv"


class PairMath(unittest.TestCase):
    def test_zero_correction_recovers_base_order(self):
        base = [1.0, 2.0, 2.0, 3.5]
        X = np.random.default_rng(0).normal(size=(4, 19))
        self.assertEqual(rb.order_scores(base, X, np.zeros(19)), [0, 1, 2, 3])
        self.assertEqual(rb.order_scores(base, X, np.ones(19), alpha=0.0), [0, 1, 2, 3])

    def test_swap_pair_and_sign_preserves_loss(self):
        rng = np.random.default_rng(1)
        X, b, wt, w = rng.normal(size=(7, 5)), rng.normal(size=7), rng.uniform(0.1, 2, 7), rng.normal(size=5)
        l1 = rb.pair_loss(X, b, np.ones(7), wt, w, lam=0.5)
        l2 = rb.pair_loss(-X, -b, -np.ones(7), wt, w, lam=0.5)
        self.assertAlmostEqual(l1, l2, places=12)

    def test_fit_agrees_with_pair_loss_minimiser(self):
        rng = np.random.default_rng(2)
        X, b, wt = rng.normal(size=(20, 4)), rng.normal(size=20), rng.uniform(0.5, 1.5, 20)
        w = np.array(dagger.fit(X, b, wt, lam=0.3))
        f = rb.pair_loss(X, b, np.ones(20), wt, w, lam=0.3)
        for _ in range(20):
            self.assertLessEqual(f, rb.pair_loss(X, b, np.ones(20), wt, w + rng.normal(scale=0.05, size=4), lam=0.3) + 1e-9)

    def test_fitted_toy_pair_prefers_lower_cost(self):
        rec = dict(X=[[1.0, 0.0], [0.0, 1.0]], base=[0.0, 0.0], Q={"0": 3.0, "1": 5.0})
        w = rb.fit_records([rec], lam=0.1)
        self.assertEqual(rb.order_scores([0.0, 0.0], rec["X"], w)[0], 0)
        rec2 = dict(X=[[1.0, 0.0], [0.0, 1.0]], base=[0.0, 0.0], Q={"0": 5.0, "1": 3.0})
        w2 = rb.fit_records([rec2], lam=0.1)
        self.assertEqual(rb.order_scores([0.0, 0.0], rec2["X"], w2)[0], 1)

    def test_weights_writer_refuses_packaged_file(self):
        with self.assertRaises(ValueError):
            rb.write_weights(dagger.WEIGHTS_PATH, "x", [0.0] * dagger.NF, 1.0, 1)

    def test_pi7_loaded_explicitly(self):
        pol = rb.load_pi7()
        self.assertEqual(pol["alpha"], 1.5)
        self.assertEqual(len(pol["w"]), dagger.NF)
        self.assertNotEqual(pol["w"], dagger.load_pol(name="pi4")["w"])   # default ("selected") is pi4


@unittest.skipUnless(DATA.exists(), "practice data not present")
class Controls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        prac = load_puzzles(DATA)
        cls.p = [p for p in prac if p.family == "tiny"][0]
        cls.q = [p for p in prac if p.family == "shared"][0]

    def test_zero_weight_policy_equals_base(self):
        base = dagger.solve_vr(self.p, None)
        zero = dagger.solve_vr(self.p, dict(w=[0.0] * dagger.NF, alpha=1.5, M=10, gate=0.0, mu=0.0))
        self.assertEqual(base, zero)

    def test_instrumented_equals_plain(self):
        pol = rb.load_pi7()
        tr = {}
        self.assertEqual(dagger.solve_vr(self.p, pol), dagger.solve_vr(self.p, pol, trace=tr))

    def test_control_and_combine(self):
        r128 = dict(rb.run_control(self.p, "anchor", 128), K=128, seed=None)
        self.assertTrue(r128["ok"] and rb.replay_ok(self.p, r128["prog"]))
        r96 = dict(rb.run_control(self.p, "anchor", 96), K=96, seed=None)
        c = rb.combine([r128, r96], "both")
        self.assertEqual(c["physical"], min(r128["physical"], r96["physical"]))
        self.assertEqual(c["n_runs"], 2)
        c = rb.combine([r128, r96], "cond96")
        if r128["exact_fit"]:
            self.assertEqual(c["n_runs"], 1)   # retry only after a non-exact 128 squeeze

    def test_collect_smoke(self):
        recs, summ = rb.collect_puzzle(self.p, rb.load_pi7(), nroot=1, nrand=1, kmax=2, kx=0, H=1)
        self.assertEqual(summ["puzzle"], self.p.id)
        for r in recs:
            self.assertEqual(len(r["X"]), len(r["base"]))


if __name__ == "__main__":
    unittest.main()
