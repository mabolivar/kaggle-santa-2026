import sys
import unittest
from collections import Counter
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pulse_reference import relaxed_helpers  # noqa: E402
from santa.pulse_types import replay_recipes  # noqa: E402
from santa.target_pulse import exact_search  # noqa: E402

MODES = {
    "backward": {},
    "ordered": dict(order=True),
    "join2": dict(order=True, join=2),
    "join2_bound": dict(order=True, join=2, bound=True),
    "elementary": dict(order=True, join=2, bound=True, elementary=True),
    "no_memo": dict(order=True, join=2, bound=True, memo=False),
    "rollback": dict(order=True, join=2, bound=True, memo=False, rollback=True),
    "rollback_memo_clean": dict(order=True, join=2, bound=True, rollback=True),
    "elementary_plain": dict(elementary=True),
    "elementary_no_memo": dict(order=True, join=2, bound=True, memo=False, elementary=True),
    "backward_dom": dict(dominance=True),
    "join2_bound_dom": dict(order=True, join=2, bound=True, dominance=True),
}


class TestRegressions(unittest.TestCase):
    def test_any_last_demand(self):
        # start 4, targets {12, 16}, limit 16: 16 = 4*4 then 12 = 16-4 (largest is not last)
        for opts in MODES.values():
            w, recs, _ = exact_search({4}, {12, 16}, 16, 4, **opts)
            self.assertEqual(w, 2)
            self.assertTrue({12, 16} <= replay_recipes({4}, recs, 16))

    def test_no_union_of_prefix_labels(self):
        # start 2: 1 and 4 each one write away, jointly two
        for opts in MODES.values():
            w, recs, _ = exact_search({2}, {1, 4}, 10, 4, **opts)
            self.assertEqual(w, 2)
        w, recs, st = exact_search({2}, {1, 4}, 10, 4, join=1, bound=True)
        self.assertEqual(w, 2)

    def test_f2(self):
        w, recs, _ = exact_search({2, 3}, {10, 12}, 60, 5, order=True, join=1)
        self.assertEqual(w, 3)
        self.assertTrue({10, 12} <= replay_recipes({2, 3}, recs, 60))


class TestAgainstBFS(unittest.TestCase):
    def test_all_modes_5430(self):
        V = range(1, 11)
        totals = {m: Counter() for m in MODES}
        n = 0
        for size in (1, 2):
            for s in combinations(V, size):
                S = frozenset(s)
                for m in (1, 2, 3):
                    for t in combinations([v for v in V if v not in S], m):
                        T = frozenset(t)
                        h = relaxed_helpers(S, T, 10, contract=True)
                        want = None if h is None else m + h
                        for name, opts in MODES.items():
                            w, recs, st = exact_search(S, T, 10, 10 - size, **opts)
                            self.assertEqual(w, want, (name, s, t))
                            if w is not None:
                                have = replay_recipes(S, recs, 10)
                                self.assertTrue(T <= have, (name, s, t))
                                self.assertLessEqual(len(recs), w)
                            totals[name].update(st)
                        n += 1
        self.assertEqual(n, 5430)
        print()
        for name, c in totals.items():
            print(f"  {name:20s} expanded={c['expanded']:7d} calls={c['calls']:7d} joins={c['joins']} "
                  f"prefix_cuts={c['prefix_cuts']} elementary={c['elementary_cuts']} rollback={c['rollback']} "
                  f"dominance={c['dominance_hits']}")



class TestJoinBudget(unittest.TestCase):
    """Constructor._join: `join` is an extra-helper budget, `join_total` a total-write budget."""

    def setUp(self):
        from santa.io import Puzzle
        self.p = Puzzle("t", (2,), (3, 128), 256)
        self.R = frozenset({3, 128})        # optimum: 4 helpers, 6 writes

    def make(self, **kw):
        from santa.target_pulse import Constructor
        return Constructor(self.p, **kw)

    def test_extra_helper_budget(self):
        from santa.verify import check_program
        c = self.make(join=4)
        self.assertEqual(c.join_helpers(self.R), 4)
        prog = c._join(self.R, [])
        self.assertIsNotNone(prog)
        self.assertEqual(len(prog), 6)
        check_program(self.p, prog)
        c = self.make(join=2)
        self.assertIsNone(c._join(self.R, []))
        self.assertEqual(c.stats["join_miss_certified"], 1)

    def test_total_write_budget(self):
        from santa.verify import check_program
        c = self.make(join_total=4)          # k = 4 - |R| = 2: excludes every 4-write completion
        self.assertEqual(c.join_helpers(self.R), 2)
        self.assertIsNone(c._join(self.R, []))
        self.assertEqual(c.stats["join_miss_certified"], 1)
        c = self.make(join_total=6)
        self.assertEqual(c.join_helpers(self.R), 4)
        prog = c._join(self.R, [])
        self.assertEqual(len(prog), 6)
        check_program(self.p, prog)
        c = self.make(join_total=1)          # negative k: skipped, no U2 call
        self.assertIsNone(c.join_helpers(self.R))
        self.assertIsNone(c._join(self.R, []))
        self.assertEqual(c.stats["join_skipped_negative"], 1)
        self.assertEqual(c.stats["join_queries"], 0)


class TestQueueSwitches(unittest.TestCase):
    """Queue arms with cuts off and best-g reopening return verified programs."""

    def test_modes(self):
        from santa.io import Puzzle
        from santa.target_pulse import tf_construct
        from santa.verify import check_program
        p = Puzzle("t", (2, 3), (1000, 4097, 77777), 100000)
        for cuts in (True, False):
            for reopen in (False, True):
                st = Counter()
                prog = tf_construct(p, mode="queue", seconds=0.3, pause=2, cuts=cuts, reopen=reopen,
                                    stats=st)
                self.assertIsNotNone(prog)
                check_program(p, prog)
                if not cuts:
                    self.assertEqual(st["insert_cuts"] + st["pop_cuts"], 0)
                if not reopen:
                    self.assertEqual(st["reopens"], 0)
                else:
                    self.assertEqual(st["rejected_cheaper"], 0)


class TestDominance(unittest.TestCase):
    """M10: subset index over unconditional exclusions; only supersets at budgets <= b."""

    def test_directions_and_budgets(self):
        from santa.target_pulse import SubsetIndex
        ix = SubsetIndex({2}, 10)
        ix.add(frozenset({1, 4}), 1)                  # {1,4} needs 2 writes from {2}
        self.assertIsNotNone(ix.dominated(frozenset({1, 4, 5}), 1))   # superset, same budget
        self.assertIsNotNone(ix.dominated(frozenset({1, 4, 5}), 0))   # superset, smaller budget
        self.assertIsNone(ix.dominated(frozenset({1, 4, 5}), 2))      # larger budget: unknown
        self.assertIsNone(ix.dominated(frozenset({1}), 1))            # converse is unsafe
        self.assertIsNone(ix.dominated(frozenset({4}), 1))
        w1, _, _ = exact_search({2}, {1}, 10, 4, index=ix)
        w4, _, _ = exact_search({2}, {4}, 10, 4, index=ix)
        self.assertEqual((w1, w4), (1, 1))
        with self.assertRaises(ValueError):
            ix.add(frozenset(), 3)

    def test_cache_isolation(self):
        from santa.target_pulse import SubsetIndex
        ix = SubsetIndex({2}, 10)
        exact_search({2}, {1, 4}, 10, 4, index=ix)
        with self.assertRaises(ValueError):
            exact_search({3}, {1, 4}, 10, 4, index=ix)
        with self.assertRaises(ValueError):
            exact_search({2}, {1, 4}, 12, 4, index=ix)
        with self.assertRaises(ValueError):
            exact_search({2}, {1, 4}, 10, 4, memo=False, dominance=True)

    def test_entries_are_true_exclusions_even_when_interrupted(self):
        from santa.pulse_types import BudgetExceeded, Limits
        from santa.target_pulse import SubsetIndex
        checked = 0
        for S, T in (({2}, {7, 9, 10}), ({3}, {1, 7, 8}), ({2, 5}, {1, 8, 9}), ({4}, {3, 5, 9})):
            for budget in (50, 400, None):
                ix = SubsetIndex(S, 10)
                lim = Limits(max_nodes=budget) if budget else Limits()
                try:
                    exact_search(S, T, 10, 8, order=True, join=2, bound=True, index=ix, limits=lim)
                except BudgetExceeded:
                    pass
                for D, b in ix.best.items():
                    h = relaxed_helpers(frozenset(S), D, 10, contract=True)
                    self.assertTrue(h is None or len(D - frozenset(S)) + h > b, (S, D, b))
                    checked += 1
        self.assertGreater(checked, 0)


if __name__ == "__main__":
    unittest.main()
