"""Phase-1 smoke tests for w4_rank on synthetic labels only (contract fixture and toy parents)."""
import copy
import os
import tempfile
import unittest

import numpy as np

from santa import w4_contract as C
from santa import w4_rank as R

FIX = {"starts": [1], "goals": [3, 4], "limit": 8}
PARENT = R.parent_dict(**FIX)


def fresh():
    return R.ArithEnv(registers=6), R.SyntheticRelaxedLabels()


def trained_common(seed=0, steps=60):
    env, lab = R.ArithEnv(registers=6), R.SyntheticRelaxedLabels()
    demo = R.synthetic_parents(6, 11)
    demo = [(p, s) for p, s in demo if s == "train"] or demo[:3]
    return env, lab, demo, R.make_common(seed, env, lab, demo, steps)


class TestEnv(unittest.TestCase):
    def test_fixture_pool_and_labels(self):
        env, lab = fresh()
        st = env.reset(PARENT)
        pool = env.pool(st)
        self.assertEqual([(a["op"], a["inputs"], a["result"]) for a in pool], [("+", [1, 1], 2)])
        l0 = lab.label(st, pool)
        self.assertEqual((l0.status, l0.V), ("certified", C.FIXTURE_TINY["optimum"]))
        st2 = env.step(st, pool[0])
        pool2 = env.pool(st2)
        l2 = lab.label(st2, pool2)
        self.assertEqual(l2.V, 2)
        got = sorted(a["result"] for a, o in zip(pool2, l2.opt) if o)
        self.assertEqual(sorted(set(got)), [3, 4])                       # {1} -> {3,4}: both 2+1 and 2+2 are optimal after 2

    def test_state_hashes_after_detour(self):
        env, _ = fresh()
        st = env.reset(PARENT)
        a2 = env.pool(st)[0]
        s2 = env.step(st, a2)
        by_res = {a["result"]: a for a in env.pool(s2)}
        path_a = env.step(env.step(s2, by_res[3]), {a["result"]: a for a in env.pool(env.step(s2, by_res[3]))}[4])
        s4 = env.step(s2, by_res[4])
        path_b = env.step(s4, {a["result"]: a for a in env.pool(s4)}[3])
        self.assertEqual(path_a.values, path_b.values)
        self.assertEqual(path_a.content_key, path_b.content_key)        # same state content, path independent
        self.assertNotEqual(path_a.prefix_hash, path_b.prefix_hash)     # contract state_key records the path
        ka = env.to_contract_state(path_a, "train", 0, 8)["state_key"]
        kb = env.to_contract_state(path_b, "train", 0, 8)["state_key"]
        self.assertNotEqual(ka, kb)
        # deterministic replay reproduces the exact hashes
        st_r = env.step(env.step(env.reset(PARENT), a2), by_res[3])
        self.assertEqual(env.to_contract_state(st_r, "train", 0, 8)["state_key"],
                         env.to_contract_state(env.step(env.step(env.reset(PARENT), a2), by_res[3]), "train", 0, 8)["state_key"])

    def test_action_order_permutation(self):
        env, _ = fresh()
        st = env.step(env.reset(PARENT), env.pool(env.reset(PARENT))[0])
        pool = env.pool(st)
        m = R.Scorer(3)
        X = R.featurize(env, st, pool, 8)
        m.set_norm(np.vstack([X, X * 0.5]))
        s = dict(zip([a["action_id"] for a in pool], m.score(X)))
        perm = list(reversed(range(len(pool))))
        pool2 = [pool[i] for i in perm]
        X2 = R.featurize(env, st, pool2, 8)
        s2 = dict(zip([a["action_id"] for a in pool2], m.score(X2)))
        for k in s:
            self.assertAlmostEqual(s[k], s2[k], places=12)
        pol = R.LearnedPolicy(m, env)
        self.assertEqual(pool[pol.choose(st, pool, X, None)]["action_id"], pool2[pol.choose(st, pool2, X2, None)]["action_id"])

    def test_features_exclude_ids_and_labels(self):
        self.assertEqual(len(R.FEATURES), R.NF)
        self.assertFalse([f for f in R.FEATURES if any(b in f.lower() for b in ("action_id", "_id", "hash", "label", "prov", "future", "cost", "q_"))])
        env, _ = fresh()
        st = env.reset(PARENT)
        pool = env.pool(st)
        a = R.featurize(env, st, pool, 8)
        pool_b = [dict(p, action_id="zzzz") for p in pool]          # features cannot depend on the id
        np.testing.assert_array_equal(a, R.featurize(env, st, pool_b, 8))


class TestCollection(unittest.TestCase):
    def setUp(self):
        self.env, self.lab = fresh()
        self.model = R.Scorer(5)
        self.parents = [(PARENT, "train")]

    def episode(self, beta, seed=0, model=None, env=None, sample=False):
        env = env or self.env
        pol = R.LearnedPolicy(model or self.model, env)
        ds = R.Dataset()
        eps = R.collect_round(env, self.parents * 3, pol, self.lab, beta, seed, 0, "t", ds, 0, sample=sample)
        return eps, ds

    def test_beta_endpoints(self):
        eps, _ = self.episode(1.0)
        for e in eps:                                              # beta = 1: expert executes everything, no mistakes
            for r in e["rows"]:
                self.assertFalse(r["intervention"]["mistake"])
                self.assertEqual(r["intervention"]["source"], "expert")
            self.assertEqual(e["outcome"], "solved")
            self.assertEqual(e["length"], 3)
        eps0, _ = self.episode(0.0)
        for e in eps0:                                             # beta = 0: executed == student's own (greedy) choice
            for r in e["rows"]:
                self.assertEqual(r["executed_action"], r["proposed_action"])
        eps5, _ = self.episode(0.5, seed=3)
        srcs = {r["intervention"]["source"] for e in eps5 for r in e["rows"]}
        self.assertTrue(srcs <= {"expert", "student"})
        for e in eps + eps0 + eps5:
            for r in e["rows"]:
                self.assertTrue(r["expert_queried"])

    def test_episode_rows_roundtrip_and_logging(self):
        eps, _ = self.episode(0.0)
        for r in eps[0]["rows"]:
            r2 = C.loads(C.dumps(r), "episode")
            self.assertEqual(r2["row_hash"], r["row_hash"])

    def test_aggregation_across_rounds(self):
        env, lab, demo, (m0, ds0, info) = trained_common()
        n0 = len(ds0.samples)
        rp = [[(p, s) for p, s in R.synthetic_parents(5, 30 + i)] for i in range(2)]
        out = R.run_arm("D", 0, env, lab, demo, rp, steps=20, common=(m0, ds0))
        self.assertEqual(len(ds0.samples), n0)                              # common dataset untouched
        tot = [l["total_states"] for l in out["log"]]
        self.assertTrue(n0 < tot[0] < tot[1])
        self.assertEqual(tot[0], n0 + out["log"][0]["new_states"])
        self.assertEqual(tot[1], tot[0] + out["log"][1]["new_states"])
        rounds = {s.round for s in out["ds"].samples}
        self.assertEqual(rounds, {0, 1, 2})                                 # data from every round retained
        self.assertEqual([l["beta"] for l in out["log"]], [0.5, 0.0])

    def test_S_frozen_rollin_vs_D_current(self):
        env, lab, demo, (m0, ds0, _) = trained_common()
        h0 = m0.weights_hash()
        rp = [R.synthetic_parents(4, 40 + i) for i in range(2)]
        s = R.run_arm("S", 0, env, lab, demo, rp, steps=25, common=(m0, ds0))
        d = R.run_arm("D", 0, env, lab, demo, rp, steps=25, common=(m0, ds0))
        self.assertEqual(m0.weights_hash(), h0)                             # common checkpoint never mutated
        self.assertNotEqual(s["model"].weights_hash(), h0)
        # round 1 is identical (same roll-in policy = common, same seeds): same states visited
        k = lambda out: [(r["state_key"]) for e in out["episodes"][0] for r in e["rows"]]   # noqa: E731
        self.assertEqual(k(s), k(d))
        self.assertEqual(s["log"][0]["roll_in"], "frozen_common")
        self.assertEqual(d["log"][0]["roll_in"], "current")

    def test_absent_best_action_is_coverage_miss_not_injected(self):
        oracle = R.SyntheticRelaxedLabels()

        def drop_optimal(st, acts):                       # restriction that removes every optimal write where something else is left
            l = oracle.label(st, acts)
            keep = [a for a, o in zip(acts, l.opt) if not o]
            return keep if keep and len(keep) < len(acts) else acts
        env = R.ArithEnv(registers=6, pool_filter=drop_optimal)
        ds = R.Dataset()
        ps = R.synthetic_parents(6, 2)
        eps = R.collect_round(env, ps, R.LearnedPolicy(R.Scorer(1), env), self.lab, 1.0, 0, 0, "t", ds)
        miss = [s for s in ds.samples if s.status == "coverage_miss"]
        self.assertGreater(len(miss), 0)
        for m in miss:
            self.assertFalse(m.opt.any())                 # no optimal target was injected
            self.assertFalse(R.eligible(m, "nll"))        # and the state is excluded from the set-valued loss
        for e in eps:                                     # beta = 1 but nothing certified to execute: executed comes from the pool (student)
            for r in e["rows"]:
                if r["intervention"]["label_status"] == "coverage_miss":
                    self.assertTrue(r["intervention"]["expert_unavailable"])
                    self.assertEqual(r["executed_action"], r["proposed_action"])

    def test_all_ties(self):
        q = np.array([3.0, 3.0, 3.0])
        self.assertIsNone(R.pair_state(np.array([0.1, 0.2, 0.3]), q))
        s = R.Sample("p", "train", 0, "k", np.zeros((3, R.NF)), ["a", "b", "c"], q, np.ones(3, bool), "certified")
        self.assertFalse(R.eligible(s, "pairwise"))
        ds = R.Dataset([s])
        st = R.stats_fraction(ds)
        self.assertEqual(st["all_tie_fraction"], 1.0)
        m = R.Scorer(0)
        h = m.weights_hash()
        R.fit(m, ds, "pairwise", 5, 0)
        self.assertEqual(m.weights_hash(), h)                               # no preference -> no update

    def test_empty_mask_falls_back_and_counts(self):
        env = R.ArithEnv(pool_filter=lambda st, acts: [])
        ds = R.Dataset()
        eps = R.collect_round(env, [(PARENT, "train")] * 2, R.LearnedPolicy(R.Scorer(1), env), self.lab, 0.5, 0, 0, "t", ds)
        self.assertTrue(all(e["outcome"] == "fallback" and e["fallback"]["reason"] == "empty_pool" for e in eps))
        self.assertEqual(len(ds.samples), 0)
        self.assertEqual(eps[0]["fallback"]["baseline_status"], "empty_pool")   # H sees the same masked env, so it also fails

    def test_step_cap_fallback_uses_baseline(self):
        env = R.ArithEnv(max_steps=1)
        ds = R.Dataset()
        eps = R.collect_round(env, [(PARENT, "train")], R.LearnedPolicy(R.Scorer(1), env), self.lab, 1.0, 0, 0, "t", ds)
        self.assertEqual((eps[0]["outcome"], eps[0]["fallback"]["reason"]), ("fallback", "step_cap"))
        env2 = R.ArithEnv()
        st, acts = R.rollout_policy(env2, PARENT, R.HeuristicPolicy(env2))
        self.assertEqual((st, len(acts)), ("solved", 3))

    def test_recovery_hook_on_mistake(self):
        calls = []
        env, lab, demo, (m0, ds0, _) = trained_common()
        ds = R.Dataset()
        ps = R.synthetic_parents(8, 5)
        eps = R.collect_round(env, ps, R.LearnedPolicy(R.Scorer(9), env), lab, 0.0, 0, 1, "t", ds, 0, hooks={"on_mistake": lambda s, a, n: calls.append(n.content_key)})
        n_m = sum(len(e["mistakes"]) for e in eps)
        self.assertEqual(len(calls), n_m)
        self.assertGreater(n_m, 0)
        for e in eps:
            for m in e["mistakes"]:
                self.assertIn("pre_state", m)
                self.assertIn("succ_content_key", m)

    def test_norm_uses_train_parents_only(self):
        env, lab, demo, (m0, ds0, _) = trained_common()
        mu, sd = m0.mu.copy(), m0.sd.copy()
        extra = R.Dataset(list(ds0.samples))
        for s in ds0.samples[:5]:
            extra.samples.append(R.Sample(s.parent_key, "heldout", 1, s.content_key, s.X + 100.0, s.action_ids, s.q, s.opt, s.status))
        m = R.Scorer(0)
        R.fit_norm(m, extra)
        np.testing.assert_allclose(m.mu, mu)
        np.testing.assert_allclose(m.sd, sd)

    def test_synthetic_split_respected(self):
        ps = R.synthetic_parents(10, 3)
        for p, sp in ps:
            self.assertEqual(sp, C.synthetic_split(p["starts"], p["goals"], p["limit"]))
        self.assertTrue({s for _, s in R.synthetic_parents(40, 3)} == {"train", "heldout"})


class TestLoss(unittest.TestCase):
    def fd(self, f, s, eps=1e-6):
        g = np.zeros_like(s)
        for i in range(len(s)):
            a, b = s.copy(), s.copy()
            a[i] += eps
            b[i] -= eps
            g[i] = (f(a) - f(b)) / (2 * eps)
        return g

    def test_nll_set_valued(self):
        s = np.array([0.3, -0.2, 1.1, 0.0])
        opt = np.array([True, False, True, False])
        l, g = R.nll_state(s, opt)
        p = R.softmax(s)
        self.assertAlmostEqual(l, -np.log(p[0] + p[2]))
        np.testing.assert_allclose(g, self.fd(lambda x: R.nll_state(x, opt)[0], s), atol=1e-6)

    def test_pairwise_regret_capped_and_gradient(self):
        s = np.array([0.4, -0.3, 0.9])
        q = np.array([2.0, 9.0, 3.0])       # (0,1) gap 7 -> capped at 5 ; (0,2) gap 1 ; (2,1) gap 6 -> capped 5
        l, g = R.pair_state(s, q)
        sp = lambda d: np.logaddexp(0, d)    # noqa: E731
        want = (5 * sp(s[1] - s[0]) + 1 * sp(s[2] - s[0]) + 5 * sp(s[1] - s[2])) / 3
        self.assertAlmostEqual(l, want)
        np.testing.assert_allclose(g, self.fd(lambda x: R.pair_state(x, q)[0], s), atol=1e-6)
        lu, _ = R.pair_state(s, q, weight="unweighted")
        self.assertAlmostEqual(lu, (sp(s[1] - s[0]) + sp(s[2] - s[0]) + sp(s[1] - s[2])) / 3)
        # unknown labels and ties are skipped
        q2 = np.array([2.0, np.nan, 2.0])
        self.assertIsNone(R.pair_state(s, q2))

    def test_parent_averaging(self):
        env, lab, demo, (m0, ds0, _) = trained_common()
        m = m0.clone()
        c, l = R.fit(m, ds0, "nll", 3, 0)
        self.assertTrue(np.isfinite(l))

    def test_backward_gradient(self):
        m = R.Scorer(2)
        X = np.random.default_rng(0).normal(size=(5, R.NF))
        m.set_norm(X)
        ds = np.random.default_rng(1).normal(size=5)
        g = m.backward(X, ds)
        f = lambda: float(ds @ m.score(X))   # noqa: E731
        for k in ("W1", "w2", "b1", "b2"):
            arr = m.p[k]
            idx = (0, 0) if arr.ndim == 2 else (0,)
            old = arr[idx]
            arr[idx] = old + 1e-6
            a = f()
            arr[idx] = old - 1e-6
            b = f()
            arr[idx] = old
            self.assertAlmostEqual(g[k][idx], (a - b) / 2e-6, places=5)


class TestCheckpoint(unittest.TestCase):
    def test_deterministic_reload_and_refit(self):
        env, lab, demo, (m0, ds0, _) = trained_common(seed=2)
        with tempfile.TemporaryDirectory() as d:
            h = m0.save(os.path.join(d, "a.json"))
            m1 = R.Scorer.load(os.path.join(d, "a.json"))
            self.assertEqual(h, m1.save(os.path.join(d, "b.json")))
            self.assertEqual(m0.weights_hash(), m1.weights_hash())
            X = ds0.samples[0].X
            np.testing.assert_array_equal(m0.score(X), m1.score(X))
            a, b = m0.clone(), m1.clone()
            R.fit(a, ds0, "nll", 15, 4)
            R.fit(b, ds0, "nll", 15, 4)
            self.assertEqual(a.weights_hash(), b.weights_hash())            # identical continuation
        m2 = R.make_common(2, env, lab, demo, 60)[0]
        self.assertEqual(m2.weights_hash(), m0.weights_hash())              # same seed -> same checkpoint


class TestQueryRows(unittest.TestCase):
    def test_rows_roundtrip(self):
        env, lab = fresh()
        st = env.step(env.reset(PARENT), env.pool(env.reset(PARENT))[0])
        pool = env.pool(st)
        rows = lab.query_rows(st, pool, lab.label(st, pool), "train", 0, 8, env)
        self.assertEqual(len(rows), len(pool))
        for r in rows:
            self.assertEqual(C.loads(C.dumps(r), "query")["row_hash"], r["row_hash"])


class TestLibraryRegression(unittest.TestCase):
    """Two-action fixture: the explicit mixture reproduces imitation's InteractiveTrajectoryCollector (earlier pilot semantics)."""

    def test_library_executed_sequence(self):
        try:
            import gymnasium as gym
            from imitation.algorithms.dagger import InteractiveTrajectoryCollector
            from stable_baselines3.common.vec_env import DummyVecEnv
        except Exception as e:                                          # pragma: no cover
            self.skipTest(f"imitation unavailable: {e}")
        T = 6
        executed = []

        class Chain(gym.Env):
            observation_space = gym.spaces.Box(0, T, (1,), np.float32)
            action_space = gym.spaces.Discrete(2)

            def reset(self, *, seed=None, options=None):
                self.i = 0
                return np.array([0], np.float32), {}

            def step(self, a):
                executed.append(int(a))
                self.i += 1
                return np.array([self.i], np.float32), 0.0, self.i >= T, False, {}

        expert = lambda i: i % 2                       # noqa: E731
        robot = lambda i: 1 - (i % 2)                  # noqa: E731
        for beta in (1.0, 0.5, 0.0, 0.3):
            for seed in range(5):
                executed.clear()
                with tempfile.TemporaryDirectory() as d:
                    coll = InteractiveTrajectoryCollector(DummyVecEnv([Chain]), get_robot_acts=lambda o: np.array([robot(int(o[0][0]))]),
                                                          beta=beta, save_dir=d, rng=np.random.default_rng(seed))
                    coll.reset()
                    for i in range(T):
                        coll.step(np.array([expert(i)]))
                lib = list(executed)
                rng = np.random.default_rng(seed)
                mine = []
                for i in range(T):
                    j, _ = R.mix_action(rng, beta, expert(i), robot(i))
                    mine.append(j)
                self.assertEqual(lib, mine, (beta, seed))


REL = os.path.join(os.path.dirname(__file__), "..", "docs/plans/w4_exchange/w4_teacher")


class TestTeacherJoin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.T = R.TeacherReleaseLabels(REL)                  # verifies SHA256SUMS sha 2be2b0e9... and every file

    def test_content_key_matches_teacher_on_every_released_state(self):
        from santa import w4_teacher as WT
        n = 0
        for sk, st in self.T.states.items():
            ck = self.T.state_ck[sk]
            vals = [int(v) for v in st["registers"]]
            rem = [int(g) for g in st["remaining_goals"]]
            lim = int(st["value_limit"])
            self.assertEqual(R.teacher_content_key(vals, rem, lim, "relaxed_full"), ck)
            self.assertEqual(WT.content_key(vals, rem, lim, "relaxed_full"), ck)
            n += 1
        self.assertEqual(n, len(self.T.state_ck))
        self.assertGreater(n, 2000)

    def test_env_state_key_equals_index_for_all_reachable_states(self):
        env = R.ArithEnv()
        seen = joined = 0
        for par, split in self.T.parents():
            frontier = [env.reset(par)]
            visited = set()
            while frontier:
                st = frontier.pop()
                if st.values in visited or env.terminal(st):
                    joined += st.content_key in self.T.index
                    seen += 1
                    continue
                visited.add(st.values)
                self.assertIn(st.content_key, self.T.index)
                seen += 1
                joined += 1
                for a in env.pool(st):
                    frontier.append(env.step(st, a))
        self.assertGreater(seen, 0)
        self.assertEqual(joined, seen)                          # 100% of states the environment can visit

    def test_labels_agree_with_brute_force_and_join_nonzero(self):
        env = R.ArithEnv()
        bf = R.SyntheticRelaxedLabels()
        for par, split in self.T.parents()[:20]:
            st = env.reset(par)
            while not env.terminal(st):
                pool = env.pool(st)
                a, b = self.T.label(st, pool), bf.label(st, pool)
                self.assertEqual((a.status, a.V), (b.status, b.V))
                np.testing.assert_array_equal(a.q, b.q)
                np.testing.assert_array_equal(a.opt, b.opt)
                st = env.step(st, pool[int(np.flatnonzero(a.opt)[0])])
        self.T.assert_joined()
        self.assertEqual(self.T.missed, 0)
        self.assertGreater(self.T.joined, 0)

    def test_empty_join_is_an_error(self):
        T2 = R.TeacherReleaseLabels(REL)
        with self.assertRaises(R.JoinError):
            T2.assert_joined()

    def test_bad_sums_rejected(self):
        with self.assertRaises(R.JoinError):
            R.TeacherReleaseLabels(REL, expect_sums_sha="0" * 64)


if __name__ == "__main__":
    unittest.main()
