import sys
import unittest
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pulse_reference import relaxed_helpers  # noqa: E402
from santa.bidir_pulse import ARMS, bidir_exact, forward_children  # noqa: E402
from santa.pulse_types import BudgetExceeded, Limits, replay_recipes  # noqa: E402


class TestMeets(unittest.TestCase):
    def test_forward_label_arrives_last(self):
        # reverse layer first: 8 = 4 + 4 leaves {4}; the forward pool {2, 4} arrives afterwards
        w, recs, st = bidir_exact({2}, {8}, 10, 6, arm="meet", schedule=("r", "f"))
        self.assertEqual(w, 2)
        self.assertEqual(st["meet"]["arrival"], "forward")
        self.assertEqual(st["meet"]["f"] + st["meet"]["b"], 2)
        self.assertTrue({8} <= replay_recipes({2}, recs, 10))

    def test_reverse_label_arrives_last(self):
        w, recs, st = bidir_exact({2}, {8}, 10, 6, arm="meet", schedule=("f", "r"))
        self.assertEqual(w, 2)
        self.assertEqual(st["meet"]["arrival"], "reverse")
        self.assertTrue({8} <= replay_recipes({2}, recs, 10))

    def test_single_prefix_no_union(self):
        # {1} and {4} are each one write from {2}, but no single one-write prefix holds both
        for arm in ARMS:
            w, recs, st = bidir_exact({2}, {1, 4}, 10, 6, arm=arm)
            self.assertEqual(w, 2, arm)
            self.assertTrue({1, 4} <= replay_recipes({2}, recs, 10))

    def test_regressions(self):
        for arm in ARMS:
            self.assertEqual(bidir_exact({4}, {12, 16}, 16, 4, arm=arm)[0], 2)
            self.assertEqual(bidir_exact({2, 3}, {10, 12}, 60, 5, arm=arm)[0], 3)

    def test_bridge_record(self):
        w, recs, st = bidir_exact({2, 3}, {10, 12}, 60, 5, arm="bridge", bridge=2)
        m = st["meet"]
        self.assertEqual(w, m["f"] + m["b"] + m.get("bridge", 0))

    def test_interrupt_raises(self):
        with self.assertRaises(BudgetExceeded):
            bidir_exact({2}, {3, 128}, 256, 8, arm="start", limits=Limits(max_nodes=2000))

    def test_forward_children(self):
        kids = forward_children(frozenset({2, 3}), 10)
        self.assertEqual(set(kids), {1, 4, 5, 6, 9})


class TestAgainstBFS(unittest.TestCase):
    def test_all_arms_5430(self):
        V = range(1, 11)
        n = 0
        for size in (1, 2):
            for s in combinations(V, size):
                S = frozenset(s)
                for m in (1, 2, 3):
                    for t in combinations([v for v in V if v not in S], m):
                        T = frozenset(t)
                        h = relaxed_helpers(S, T, 10, contract=True)
                        want = None if h is None else m + h
                        for arm in ARMS:
                            w, recs, st = bidir_exact(S, T, 10, 10 - size, arm=arm)
                            self.assertEqual(w, want, (arm, s, t))
                            if w is not None:
                                self.assertTrue(T <= replay_recipes(S, recs, 10), (arm, s, t))
                                self.assertLessEqual(len(recs), w)
                        n += 1
        self.assertEqual(n, 5430)


if __name__ == "__main__":
    unittest.main()
