import unittest

from santa import pulse_sbalt as PS
from santa import rank_generate as G
from santa import rank_manifest as rm
from santa.io import Puzzle, load_puzzles
from santa.pulse_union import load_fixture
from santa.split_beam import Pool, plan_target


def tiny():
    p = Puzzle("t", (1, 2, 3, 5), (65, 130), 10 ** 9)
    pool = Pool(p, 128)
    pool.build()
    return p, pool


class SharedDerivation(unittest.TestCase):
    def test_longer_first_action_wins_by_sharing_and_target_is_intermediate(self):
        p, pool = tiny()
        targets = frozenset(p.targets)
        c65, s65 = plan_target(pool, 65, width=2, depth=10, nprod=3)
        c130, s130 = plan_target(pool, 130, width=2, depth=10, nprod=3)
        base = {65: PS.alternatives(pool, 65, s65, 8, targets), 130: PS.alternatives(pool, 130, s130, 8, targets)}
        ext = {65: G.alternatives_ext(pool, 65, s65, 8, targets), 130: G.alternatives_ext(pool, 130, s130, 8, targets)}
        self.assertGreater(len(ext[65]), len(base[65]))
        # the extra plan for 65 is built from the target 130 (target reused as an intermediate)
        extra = [N for _, N in ext[65][len(base[65]):]]
        via = [N for N in extra if any(s[0] == 130 for s in N)]
        self.assertTrue(via)
        order = [65, 130]
        mixed = {65: ext[65], 130: base[130]}                     # only 65 may use the shared derivation
        ob, ib = PS.select_window(PS.fixture_for(pool, p, base), order, "exact")
        oe, ie = PS.select_window(PS.fixture_for(pool, p, mixed), order, "exact")
        self.assertLess(ie["chosen"], ib["chosen"])               # local saving through sharing (6 -> 4)
        anchor_len = len(ext[65][0][1])
        chosen_len = len(oe.steps)
        self.assertTrue(any(s[0] == 130 for s in oe.steps))
        self.assertGreaterEqual(chosen_len, anchor_len)           # first action is not shorter than the anchor's

    def test_recipes_are_valid_bounded_exact(self):
        p, pool = tiny()
        for t in p.targets:
            for tag, N, _ in G.chain_candidates(pool, t, set(p.targets)) + G.qr_candidates(pool, t, set(p.targets)):
                self.assertEqual(N[-1][0], t)
                have = set(pool.starts) | set(pool.defs)
                for v, op, a, b in N:
                    self.assertIn(a, have)
                    self.assertIn(b, have)
                    self.assertTrue(0 < v <= pool.L)
                    self.assertEqual(G._apply(op, a, b), v)       # exact division included (-1 otherwise)
                    have.add(v)


class Witnesses(unittest.TestCase):
    def test_equal_value_sets_keep_both_recipes_but_one_option(self):
        p = Puzzle("w", (3, 4, 5, 7), (12,), 1000)
        pool = Pool(p, 128)
        pool.build()
        _, st = plan_target(pool, 12, 2, 10, nprod=3)
        old = G.chain_candidates
        G.chain_candidates = lambda *a, **k: [("a", [(12, "+", 5, 7)], 1), ("b", [(12, "*", 3, 4)], 1)]
        try:
            G.reset_stats()
            info = {}
            out = G.alternatives_ext(pool, 12, st, 8, frozenset(p.targets), families=("chain",), info=info)
        finally:
            G.chain_candidates = old
        sets = [frozenset(s[0] for s in N) for _, N in out]
        self.assertEqual(len(sets), len(set(sets)))               # deduplicated by value set
        self.assertEqual(G.STATS["witness_variants"], 1)
        rec = list(info["recipes"].values())
        self.assertEqual(len(rec), 1)
        self.assertEqual(sorted(rec[0]), [((12, "*", 3, 4),), ((12, "+", 5, 7),)])      # both witnesses preserved


class ZeroIntervention(unittest.TestCase):
    def test_no_families_equals_base_and_patch_restores(self):
        P = {q.id: q for q in load_puzzles("data/practice_puzzles.csv")}
        p = P["practice_0007"]
        orig = rm.alternatives
        seen = []

        def hook(dec):
            targets = frozenset(p.targets)
            a = PS.alternatives(dec.pool, dec.t, dec.steps, 8, targets)
            b = G.alternatives_ext(dec.pool, dec.t, dec.steps, 8, targets, families=())
            c = G.alternatives_ext(dec.pool, dec.t, dec.steps, 8, targets)
            seen.append((a, b, c))
            for _, N in c:
                load_fixture(PS.fixture_for(dec.pool, p, {dec.t: [(None, N)]}))   # replays recipe, validates
            self.assertEqual(c[:len(a)], a)                       # slot 0 and base alternatives untouched
            return None
        rm.run_loop(p, nalt=1, hook=hook, stop_at=8)
        self.assertTrue(seen)
        for a, b, c in seen:
            self.assertEqual(a, b)
        with G.patched(families=("chain",)):
            self.assertIsNot(rm.alternatives, orig)
        self.assertIs(rm.alternatives, orig)


if __name__ == "__main__":
    unittest.main()
