import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from santa.helper_pulse import decide  # noqa: E402
from santa.pulse_types import FEASIBLE, INFEASIBLE, UNKNOWN, Limits, Query, replay_recipes  # noqa: E402

try:
    import ortools  # noqa: F401
    HAVE = True
except Exception:  # noqa: BLE001
    HAVE = False

if HAVE:
    from santa.arithmetic_dag import decide_dag


def Q(S, T, limit=10, goals=None):
    T = frozenset(T)
    return Query(frozenset(S), T, frozenset(goals) if goals is not None else T, limit)


@unittest.skipUnless(HAVE, "ortools not installed")
class TestDag(unittest.TestCase):
    def check(self, q, k, want):
        d = decide_dag(q, k, Limits.seconds(20))
        self.assertEqual(d.status, want, d.reason)
        if d.status == FEASIBLE:
            self.assertTrue(q.goals <= replay_recipes(q.starts, d.recipes, q.limit))
        return d

    def test_fixtures(self):
        self.check(Q({2}, {2, 4, 8}), 0, FEASIBLE)                       # F1
        self.check(Q({2, 3}, {10, 12}, 60), 1, FEASIBLE)                 # F2
        self.check(Q({2, 3}, {10, 12}, 60), 0, INFEASIBLE)
        self.check(Q({2}, {3, 8}), 1, INFEASIBLE)                        # F3
        self.check(Q({2}, {3, 8}), 2, FEASIBLE)
        self.check(Q({2}, {4, 8}, goals={8}), 0, FEASIBLE)               # F4
        self.check(Q({2}, {8}), 0, INFEASIBLE)
        self.check(Q({2}, {8}), 1, FEASIBLE)

    def test_f8_restricted(self):
        q = Q({2}, {8})
        d = decide_dag(q, 1, W={2, 8})
        self.assertEqual((d.status, d.scope, d.helper_lb), (INFEASIBLE, "restricted_dag", None))
        # candidate graph with only 4 = 8/2 and 8 = 4+4: the cycle is rejected by ranks
        d = decide_dag(q, 1, W={2, 4, 8})
        self.assertEqual(d.status, FEASIBLE)
        self.assertEqual([r.result for r in d.recipes], [4, 8])

    def test_mutual_dependency_rejected(self):
        # W = {3, 6, 9}: 9 = 6+3 and 6 = 9-3 form a 2-cycle; only 6 = 3+3 starts it
        q = Q({3}, {9}, 20)
        d = decide_dag(q, 1, W={3, 6, 9})
        self.assertEqual(d.status, FEASIBLE)
        replay_recipes(q.starts, d.recipes, q.limit)

    def test_against_u2(self):
        rng = random.Random(6)
        for _ in range(60):
            limit = rng.choice((10, 20))
            S = set(rng.sample(range(1, limit + 1), rng.randint(1, 2)))
            free = set(rng.sample([v for v in range(1, limit + 1) if v not in S], rng.randint(1, 3)))
            q = Q(S, free, limit)
            for k in (0, 1, 2):
                a = decide(q, k, Limits.seconds(10)).status
                b = decide_dag(q, k, Limits.seconds(10)).status
                if b != UNKNOWN:
                    self.assertEqual(a, b, (S, free, limit, k))


if __name__ == "__main__":
    unittest.main()
