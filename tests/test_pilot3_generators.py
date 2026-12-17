import unittest

from santa import pilot3_generators as P3
from santa import pulse_sbalt as PS
from santa import rank_generate as G
from santa import rank_manifest as rm
from santa.io import Puzzle
from santa.pulse_union import load_fixture
from santa.split_beam import Pool, plan_target


def tiny(targets=(65, 130), starts=(1, 2, 3, 5)):
    p = Puzzle("t", starts, targets, 10 ** 9)
    pool = Pool(p, 128)
    pool.build()
    return p, pool


class Witness(unittest.TestCase):
    def test_legal_and_illegal(self):
        _, pool = tiny()                                                            # starts 1 2 3 5
        self.assertTrue(P3.legal_witness(pool, [(6, "+", 1, 5), (12, "*", 6, 2)]))
        self.assertFalse(P3.legal_witness(pool, [(12, "*", 6, 2)]))                 # 6 not available (foreign import)
        self.assertFalse(P3.legal_witness(pool, [(0, "-", 5, 5)]))                  # non-positive
        self.assertFalse(P3.legal_witness(pool, [(6, "+", 1, 5), (6, "+", 3, 3)]))  # duplicate value
        self.assertFalse(P3.legal_witness(pool, [(7, "+", 5, 2), (3, "/", 7, 2)]))  # 3 is not 7/2 (and exists)

    def test_exact_division(self):
        _, pool = tiny()
        self.assertTrue(P3.legal_witness(pool, [(7, "+", 5, 2), (14, "*", 7, 2), (28, "*", 14, 2), (4, "/", 28, 7)]))
        self.assertFalse(P3.legal_witness(pool, [(7, "+", 5, 2), (14, "*", 7, 2), (4, "/", 14, 3)]))   # 14/3 inexact


class Cyclic(unittest.TestCase):
    def test_mutual_chain_plans_replay_legally(self):
        p, pool = tiny()
        targets = frozenset(p.targets)
        full, base = {}, {}
        for t in p.targets:
            st = plan_target(pool, t, width=2, depth=10, nprod=3)[1]
            base[t] = PS.alternatives(pool, t, st, 8, targets)
            full[t] = G.alternatives_ext(pool, t, st, 8, targets, families=("chain",))
        for t in p.targets:
            extras = [N for _, N in full[t][len(base[t]):]]
            self.assertTrue(extras)
            other = [x for x in p.targets if x != t][0]
            for N in extras:
                self.assertTrue(P3.legal_witness(pool, N))                         # self-contained, no import
            self.assertTrue(any(s[0] == other for N in extras for s in N))         # t really goes through u
        # 65 via 130 AND 130 via 65 in the same window: the union loads, the committed plan replays legally
        mutual = {t: [full[t][len(base[t])]] + [full[t][0]] for t in p.targets}
        load_fixture(PS.fixture_for(pool, p, mutual))
        opt, _ = PS.select_window(PS.fixture_for(pool, p, mutual), [65, 130], "exact")
        self.assertTrue(P3.legal_witness(pool, [list(x) for x in opt.steps]))


class Zero(unittest.TestCase):
    def test_zero_coverage_is_identity(self):
        p, pool = tiny(targets=(1000003, 2000011, 3000017), starts=(1, 2))
        self.assertIsNone(P3.pick_partner(pool, 1000003, set(p.targets), {u: (9, [1]) for u in p.targets}, {1000003}))
        self.assertEqual(P3.rate(0, 0), 0.0)
        self.assertEqual(P3.rate(3, 4), 0.75)

    def test_partner_tie_is_deterministic(self):
        _, pool = tiny()
        pr = {65: (4, [1]), 130: (4, [1]), 66: (4, [1])}
        a = P3.pick_partner(pool, 64, {65, 130, 66, 64}, pr, set())
        b = P3.pick_partner(pool, 64, {66, 130, 65, 64}, pr, set())
        self.assertEqual(a, b)
        self.assertEqual(a[0], 65)                                                 # |64-65| = 1 is a start-cost value


class Arms(unittest.TestCase):
    def test_arms_equal_control_when_nothing_to_choose(self):
        p, pool = tiny(targets=(65, 130, 9), starts=(1, 2, 3, 5))
        pool.build()
        P3.reset_stats()
        out = {}

        def hook(dec):
            acts, meta, cpu, base = P3.evaluate_state(p, dec, ("A", "P", "S"))
            out[dec.index] = (acts, meta)
            return P3.forced_action(dec, acts["C"], base)

        rm.run_loop(p, nalt=8, hook=hook)
        self.assertTrue(out)
        for i, (acts, meta) in out.items():
            if meta["S"]["n_cands"] == 1:
                self.assertEqual(acts["S"], acts["C"])
            if not meta["A"]["eligible"]:
                self.assertEqual(acts["A"], acts["C"])
            if meta["P"]["extras_window"] == 0:
                self.assertEqual(acts["P"], acts["C"])
        self.assertEqual(P3.STATS["legal_violations"], 0)


if __name__ == "__main__":
    unittest.main()
