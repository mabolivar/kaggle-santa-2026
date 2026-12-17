import random
import unittest

import numpy as np

from santa import rank_fit as rf
from santa import rank_manifest as rm

MAN = {"manifest_hash": "mh", "splits": {"pilot_train": ["t1", "t2", "t3", "t4"], "pilot_val": ["v1", "v2"]}}
NF = 3


def row(puz, state, act, lb, ub, phi, status="optimal", split=None, teacher="R3", task="plan", seed=0, base=None,
        policy="p", scope="fixed_lists", cont="c", cands="cc", **kw):
    split = split or ("val" if puz.startswith("v") else "train")
    r = dict(manifest="mh", puzzle=puz, split=split, policy=policy, iteration=0, state=state, task=task, action=act,
             candidates=cands, witness=None, features=phi, teacher=teacher, scope=scope, units="window_writes",
             lb=lb, ub=ub, status=status, continuation=cont, cpu_s=0.0, seed=seed, verified=True)
    if base is not None:
        r["base"] = base
    r.update(kw)
    return rm.make_row(**r)


def toy(puzzles=("t1", "t2", "t3", "t4"), nstate=6, seed=0, cost_feat=0):
    """true cost = 2*phi0 + noise-free; lower phi0 is better, strictly separated."""
    rng = random.Random(seed)
    rows = []
    for p in puzzles:
        for s in range(nstate):
            for a in range(4):
                phi = [rng.uniform(0, 4), rng.uniform(-1, 1), rng.uniform(-1, 1)]
                v = round(2 * phi[0] + 1) * 1.0
                rows.append(row(p, f"{p}s{s}", f"a{a}", v, v, phi))
    return rows


class Reader(unittest.TestCase):
    def test_prefers_lower_cost_both_models(self):
        rows = toy()
        ex = rf.certified_queries(rows, "R3", "plan")
        lin = rf.LinearRanker().fit(ex)
        w = lin.raw_weights()
        self.assertGreater(w[0], 0)            # higher phi0 -> higher score -> lower cost preferred
        val = rf.labelled_queries(toy(("v1", "v2"), seed=5), "R3", "plan")
        r_lin = rf.evaluate(val, lin.score)
        r_base = rf.evaluate(val, None)
        self.assertLess(r_lin["regret"], 0.5)
        cb = rf.make_challenger().fit(ex)
        self.assertLess(rf.evaluate(val, cb.score)["regret"], 1.0)
        self.assertIsNotNone(r_base["regret"])

    def test_identical_example_sets(self):
        ex = rf.certified_queries(toy(), "R3", "plan")
        before = ex.pair_set()
        rf.LinearRanker().fit(ex)
        rf.make_challenger().fit(ex)
        rf.ExpansionRanker().fit(ex)
        self.assertEqual(before, ex.pair_set())      # models consume one object and do not alter it
        ex2 = rf.certified_queries(toy(), "R3", "plan")
        self.assertEqual(ex2.pair_set(), before)

    def test_permutation_invariance(self):
        rows = toy()
        a = rf.certified_queries(rows, "R3", "plan")
        rnd = random.Random(1)
        sh = rows[:]
        rnd.shuffle(sh)
        b = rf.certified_queries(sh, "R3", "plan")
        self.assertEqual(a.pair_set(), b.pair_set())
        self.assertTrue(np.allclose(np.sort(a.w), np.sort(b.w)))
        wa = rf.LinearRanker().fit(a).w
        wb = rf.LinearRanker().fit(b).w
        self.assertTrue(np.allclose(wa, wb, atol=1e-6))

    def test_duplicates_and_conflicts(self):
        rows = toy(nstate=2)
        base = rf.certified_queries(rows, "R3", "plan")
        dup = rf.certified_queries(rows + rows[:5], "R3", "plan")     # exact duplicate rows
        self.assertEqual(base.pair_set(), dup.pair_set())
        self.assertEqual(base.report["pairs"], dup.report["pairs"])
        r0 = rows[0]
        conflict = dict(r0, features=[9.0, 9.0, 9.0])                   # same action, different features
        c = rf.certified_queries(rows + [conflict], "R3", "plan")
        self.assertEqual(c.report["quarantined_queries"], 1)

    def test_zero_gap_and_unknown_and_bounded(self):
        rows = [row("t1", "s", "a", 3, 3, [1, 0, 0]), row("t1", "s", "b", 3, 3, [2, 0, 0]),       # certified tie
                row("t1", "s", "c", 5, 5, [3, 0, 0]),
                row("t1", "s", "d", None, 9, [4, 0, 0], status="unknown"),                        # interrupted
                row("t1", "s", "e", 4, 8, [5, 0, 0], status="bounded")]                           # overlaps c? 5<8, 4<5
        ex = rf.certified_queries(rows, "R3", "plan")
        pairs = {(a, b) for _, a, b in ex.pair_ids}
        self.assertEqual(ex.report["certified_ties"], 1)
        self.assertEqual(ex.report["uncertified_rows"], 1)
        self.assertTrue(all("d" not in p for p in pairs))          # unknown never a winner nor a negative
        self.assertIn(("a", "c"), pairs)
        self.assertIn(("b", "c"), pairs)
        self.assertNotIn(("a", "b"), pairs)
        self.assertNotIn(("c", "e"), pairs)                        # UB(c)=5 !< LB(e)=4
        self.assertNotIn(("e", "c"), pairs)                        # UB(e)=8 !< LB(c)=5
        # weights are capped at 3 and the single state sums to 1 (one puzzle)
        self.assertAlmostEqual(float(ex.w.sum()), 1.0)

    def test_weight_cap_and_normalisation(self):
        rows = [row("t1", "s", "a", 1, 1, [1, 0, 0]), row("t1", "s", "b", 10, 10, [2, 0, 0]),
                row("t1", "s", "c", 2, 2, [3, 0, 0]),
                row("t2", "s", "a", 1, 1, [1, 0, 0]), row("t2", "s", "b", 2, 2, [2, 0, 0])]
        q = rf.certified_queries(rows, "R3", "plan")
        raw = {q_.puzzle: sorted(g for _, _, g in q_.pairs) for q_ in q.queries}
        self.assertEqual(raw["t1"], [1.0, 3.0, 3.0])               # min(3, 9), min(3, 1)... a<c sep 1
        self.assertAlmostEqual(float(q.w.sum()), 2.0)              # each puzzle balanced to 1
        for p in ("t1", "t2"):
            s = sum(w for w, (k, _, _) in zip(q.w, q.pair_ids) if k[0] == p)
            self.assertAlmostEqual(s, 1.0)

    def test_offset_direction(self):
        rows = [row("t1", "s", "a", 1, 3, [0.0, 0, 0], status="bounded", base=2.0),
                row("t1", "s", "b", 5, 6, [0.0, 0, 0], status="bounded", base=0.5)]
        ex = rf.certified_queries(rows, "R3", "plan")
        self.assertEqual(len(ex.b), 1)
        self.assertAlmostEqual(float(ex.b[0]), 0.5 - 2.0)          # base(j) - base(i), i = a preferred

    def test_absent_features_excluded(self):
        rows = toy(nstate=1)
        rows.append(dict(rows[0], action="zz", features=None))
        ex = rf.certified_queries(rows, "R3", "plan")
        self.assertEqual(ex.report["dropped_rows"]["absent_features"], 1)
        rows2 = [dict(r, features=[r["features"][0], None, 0.0]) if r["action"] == "a1" else r for r in toy(nstate=1)]
        ex2 = rf.certified_queries(rows2, "R3", "plan")
        self.assertFalse(any("a1" in (a, b) for _, a, b in ex2.pair_ids))
        names = ["x", "y", "z"]
        r3 = rf.rows_with_names([dict(rows[0], features={"x": 1, "y": 2, "z": 3})], names)
        self.assertEqual(r3[0]["features"], [1, 2, 3])

    def test_never_cross_teacher_or_task_or_scope(self):
        rows = toy(nstate=1) + [dict(r, teacher="R2") for r in toy(nstate=1)]
        a = rf.certified_queries(rows, "R3", "plan")
        self.assertTrue(all(k[5] == "R3" and k[3] == "plan" for k, _, _ in a.pair_ids))
        self.assertEqual(a.report["pairs"], rf.certified_queries(toy(nstate=1), "R3", "plan").report["pairs"])
        rows = toy(nstate=1) + [dict(r, scope="unrestricted_relaxed") for r in toy(nstate=1)]
        with self.assertRaises(ValueError):
            rf.certified_queries(rows, "R3", "plan")
        self.assertEqual(rf.certified_queries(rows, "R3", "plan", scope="fixed_lists").report["scopes"], ["fixed_lists"])
        self.assertEqual(rf.certified_queries(toy(nstate=1), "R3", "group").report["pairs"], 0)

    def test_join_keys_include_puzzle_and_policy(self):
        self.assertIn("puzzle", rf.QUERY_KEYS)
        self.assertIn("policy", rf.QUERY_KEYS)
        # identical state hash under two policies stay separate queries (no cross-policy pairs)
        rows = [row("t1", "s", "a", 1, 1, [1, 0, 0], policy="p1"), row("t1", "s", "b", 5, 5, [2, 0, 0], policy="p2")]
        self.assertEqual(rf.certified_queries(rows, "R3", "plan").report["pairs"], 0)

    def test_observed_never_certified_and_empirical_pairs(self):
        obs = [row("t1", "s", "a", None, 10, [1, 0, 0], status="observed", seed=0),
               row("t1", "s", "a", None, 12, [1, 0, 0], status="observed", seed=1),
               row("t1", "s", "b", None, 13, [2, 0, 0], status="observed", seed=0),
               row("t1", "s", "b", None, 13, [2, 0, 0], status="observed", seed=1),
               row("t1", "s", "c", None, 5, [3, 0, 0], status="observed", seed=7)]      # no common seed
        self.assertEqual(rf.certified_queries(obs, "R3", "plan").report["pairs"], 0)
        e = rf.empirical_queries(obs, "R3", "plan")
        self.assertEqual(e.kind, "empirical")
        self.assertEqual(e.report["pairs"], 1)
        self.assertEqual(e.pair_ids[0][1:], ("a", "b"))
        # paired mean gap = ((13-10)+(13-12))/2 = 2 (not the unpaired best/worst); zero gap is excluded
        self.assertAlmostEqual(e.queries[0].pairs[0][2], 2.0)
        tie = [dict(r, ub=11 if r["action"] == "a" else 11) if r["action"] in "ab" else r for r in obs]
        self.assertEqual(rf.empirical_queries(tie, "R3", "plan").report["zero_gap_pairs"], 1)

    def test_split_guard(self):
        rows = toy(("t1",), 1) + toy(("v1",), 1)
        rf.check_rows(rows, MAN)
        bad = [dict(rows[0], split="val")] + rows[1:]
        with self.assertRaises(rf.SplitError):
            rf.check_rows(bad, MAN)
        with self.assertRaises(rf.SplitError):                       # puzzle in neither split
            rf.check_rows(toy(("zz",), 1), MAN)
        with self.assertRaises(rf.SplitError):                       # manifest hash mismatch
            rf.check_rows([dict(rows[0], manifest="other")], MAN)
        leak = toy(("t1",), 1) + [dict(r, split="val") for r in toy(("t1",), 1)]
        with self.assertRaises(rf.SplitError):
            rf.check_rows(leak, MAN)
        # val rows never enter a train example set
        ex = rf.certified_queries(rows, "R3", "plan", split="train")
        self.assertEqual(ex.puzzles, ["t1"])

    def test_unseen_family_and_unseen_puzzle_scoring(self):
        tr = rf.certified_queries(toy(("t1", "t2")), "R3", "plan")
        m = rf.LinearRanker().fit(tr)
        # unseen puzzles / feature scale never seen in training: scores finite
        s = m.score(np.array([[100.0, -50, 7], [0, 0, 0]]), base=np.array([0.0, 0.0]))
        self.assertTrue(np.all(np.isfinite(s)))
        c = rf.make_challenger().fit(tr)
        self.assertTrue(np.all(np.isfinite(c.score(np.array([[100.0, -50, 7]])))))

    def test_ablation_switch(self):
        names = ["k_add", "share", "srel", "pressure48", "rad"]
        self.assertEqual(list(rf.feature_mask(names, ["sharing"])), [True, False, False, True, True])
        self.assertEqual(list(rf.feature_mask(names, ["pressure"])), [True, True, True, False, True])
        ex = rf.with_names(rf.certified_queries(toy(), "R3", "plan"), ["a", "share", "pressure"])
        m = rf.LinearRanker(drop=["sharing", "pressure"]).fit(ex)
        w = m.raw_weights()
        self.assertEqual(w[1], 0.0)
        self.assertEqual(w[2], 0.0)

    def test_metrics(self):
        val = rf.labelled_queries(toy(("v1",), nstate=3), "R3", "plan", split="val")
        oracle = lambda phi, base: 2 * phi[:, 0]
        r = rf.evaluate(val, oracle, beam=1)
        self.assertEqual(r["regret"], 0.0)
        self.assertEqual(r["recall@1"], 1.0)
        worst = rf.evaluate(val, lambda phi, base: -phi[:, 0], beam=1)
        self.assertGreater(worst["regret"], 0)
        self.assertGreater(worst["decisions_changed"], 0)
        b = rf.paired_bootstrap(r, worst)
        self.assertEqual(b["losses"], 0)

    def test_adapter_fallback_and_scoring(self):
        class D:
            index = 0
            pool = None
            rem = None
        calls = []
        ad = rf.ScoredAdapter(lambda d: ([{"steps": 1}, {"steps": 2}], [[0.0], [1.0]], [0.0, 0.0]),
                              lambda phi, base: phi[:, 0])
        import santa.rank_manifest as m
        orig = m.state_hash
        m.state_hash = lambda p, r: "x"
        try:
            self.assertEqual(ad(D()), {"steps": 1})
            bad = rf.ScoredAdapter(lambda d: ([{"steps": 1}], [[0.0]], [0.0]), lambda phi, base: [float("nan")])
            self.assertIsNone(bad(D()))
            self.assertEqual(bad.fallback, 1)
        finally:
            m.state_hash = orig


if __name__ == "__main__":
    unittest.main()


class LoopIntegration(unittest.TestCase):
    def test_none_adapter_matches_control_and_scored_adapter_runs(self):
        from pathlib import Path
        from santa.io import load_puzzles
        data = Path(__file__).resolve().parents[1] / "data" / "practice_puzzles.csv"
        if not data.exists():
            self.skipTest("no practice data")
        p = [x for x in load_puzzles(data) if x.family == "tiny"][0]
        c = rf.run_policy(p, None, K=128, nalt=1)
        self.assertTrue(c["valid"])
        # adapter that always picks the anchor plan (candidate 0 = dec.steps) must reproduce the control
        ad = rf.ScoredAdapter(lambda d: ([{"steps": d.steps}], [[0.0]], [0.0]), lambda phi, base: phi[:, 0])
        r = rf.run_policy(p, ad, K=128, nalt=1)
        self.assertEqual((r["virtual"], r["physical"]), (c["virtual"], c["physical"]))
        self.assertGreater(ad.n, 0)
        self.assertEqual(ad.changed, 0)
        self.assertGreaterEqual(r["cpu_cand"], 0.0)
