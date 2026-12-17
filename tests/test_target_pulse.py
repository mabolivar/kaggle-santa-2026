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
                  f"prefix_cuts={c['prefix_cuts']} elementary={c['elementary_cuts']} rollback={c['rollback']}")


if __name__ == "__main__":
    unittest.main()
