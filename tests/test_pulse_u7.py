import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pulse_reference import ordered_moves, relaxed_helpers  # noqa: E402
from santa.arithmetic import close  # noqa: E402
from santa.helper_pulse import decide  # noqa: E402
from santa.pulse_bounds import make_bound  # noqa: E402
from santa.pulse_types import Limits, Query  # noqa: E402


def Q(S, T, limit=10, goals=None):
    T = frozenset(T)
    return Query(frozenset(S), T, frozenset(goals) if goals is not None else T, limit)


class TestBounds(unittest.TestCase):
    def test_admissible_on_reachable_states(self):
        rng = random.Random(3)
        n = 0
        for _ in range(60):
            limit = rng.choice((10, 20))
            S = set(rng.sample(range(1, limit + 1), rng.randint(1, 2)))
            free = set(rng.sample([v for v in range(1, limit + 1) if v not in S], 3))
            q = Q(S, free, limit)
            # walk a few random helpers to reach closed states
            A, _ = close(S, free, limit)
            for depth in range(3):
                truth = relaxed_helpers(A, free, limit, max_depth=4)
                for kind in ("layers", "subsets", "both"):
                    b = make_bound(kind)(q, A, 4, Limits.seconds(10))
                    self.assertGreaterEqual(b, 0)
                    if truth is not None:
                        self.assertLessEqual(b, truth, (kind, A, free, limit))
                    else:
                        pass
                n += 1
                moves = sorted(ordered_moves(A, limit))
                if not moves:
                    break
                A, _ = close(A | {rng.choice(moves)}, free, limit)
        self.assertGreater(n, 100)

    def test_fixtures(self):
        b = make_bound("both")
        self.assertEqual(b(Q({2}, {3, 8}), frozenset({2}), 3, Limits()), 2)   # F3 joint
        self.assertEqual(b(Q({2}, {4, 8}, goals={8}), close({2}, {4, 8}, 10)[0], 3, Limits()), 0)  # F4
        self.assertLessEqual(b(Q({2, 3}, {10, 12}, 60), frozenset({2, 3}), 3, Limits()), 1)       # F2

    def test_decide_unchanged(self):
        rng = random.Random(8)
        for _ in range(150):
            limit = rng.choice((10, 20, 40))
            S = set(rng.sample(range(1, limit + 1), 2))
            free = set(rng.sample([v for v in range(1, limit + 1) if v not in S], 3))
            q = Q(S, free, limit)
            base = decide(q, 3)
            for kind in ("layers", "subsets", "both"):
                d = decide(q, 3, bound=make_bound(kind))
                self.assertEqual((d.status, d.helper_lb), (base.status, base.helper_lb), kind)


if __name__ == "__main__":
    unittest.main()
