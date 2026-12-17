import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pulse_reference import relaxed_helpers  # noqa: E402
from santa.helper_pulse import decide  # noqa: E402
from santa.pulse_types import FEASIBLE, INFEASIBLE, UNKNOWN, Limits, Query, replay_recipes  # noqa: E402


def Q(S, T, limit=10, goals=None):
    T = frozenset(T)
    return Query(frozenset(S), T, frozenset(goals) if goals is not None else T, limit)


class TestFixtures(unittest.TestCase):
    def solve(self, q, k):
        d = decide(q, k, Limits.seconds(20))
        if d.status == FEASIBLE:
            have = replay_recipes(q.starts, d.recipes, q.limit)
            self.assertTrue(q.goals <= have)
            self.assertEqual(len({r.result for r in d.recipes}), len(d.recipes))
        return d

    def test_f1(self):
        d = self.solve(Q({2}, {2, 4, 8}), 0)
        self.assertEqual((d.status, d.helper_lb, len(d.recipes)), (FEASIBLE, 0, 2))
        d = self.solve(Q({2}, {2, 4, 8}, goals={8}), 0)
        self.assertEqual(d.status, FEASIBLE)

    def test_f2(self):
        d = self.solve(Q({2, 3}, {10, 12}, 60), 3)
        self.assertEqual((d.status, d.helper_lb, len(d.recipes)), (FEASIBLE, 1, 3))

    def test_f3(self):
        d = self.solve(Q({2}, {3, 8}), 1)
        self.assertEqual((d.status, d.exhausted, d.helper_lb), (INFEASIBLE, 1, 2))
        d = self.solve(Q({2}, {3, 8}), 2)
        self.assertEqual((d.status, d.helper_lb, len(d.recipes)), (FEASIBLE, 2, 4))
        for t in (3, 8):
            self.assertEqual(self.solve(Q({2}, {t}), 1).status, FEASIBLE)

    def test_f4(self):
        cache_a, cache_b = {}, {}
        a = decide(Q({2}, {4, 8}, goals={8}), 2, cache=cache_a)
        b = decide(Q({2}, {8}), 2, cache=cache_b)
        self.assertEqual((a.helper_lb, b.helper_lb), (0, 1))

    def test_f5(self):
        q = Q({2}, {256}, 256)
        self.assertEqual(self.solve(q, 1).status, INFEASIBLE)
        d = self.solve(q, 3)
        self.assertEqual((d.status, d.helper_lb, len(d.recipes)), (FEASIBLE, 2, 3))

    def test_f8_relaxed(self):
        d = self.solve(Q({2}, {8}), 1)
        self.assertEqual((d.status, d.helper_lb), (FEASIBLE, 1))

    def test_f10(self):
        q = Q({3}, {72}, 100)
        d = self.solve(q, 2)
        self.assertEqual((d.status, d.helper_lb, len(d.recipes)), (FEASIBLE, 2, 3))
        self.assertEqual(self.solve(q, 1).status, INFEASIBLE)

    def test_shared_cache_no_false_exclusion(self):
        """Review regression: one dict, {7} infeasible first, then {3} must stay feasible."""
        cache = {}
        a = decide(Q({2}, {7}), 1, cache=cache)
        self.assertEqual(a.status, INFEASIBLE)
        b = decide(Q({2}, {3}), 1, cache=cache)
        fresh = decide(Q({2}, {3}), 1)
        self.assertEqual((b.status, b.helper_lb), (fresh.status, fresh.helper_lb))
        self.assertEqual(b.status, FEASIBLE)
        # reuse with the same query still hits the cache and agrees
        c = decide(Q({2}, {7}), 1, cache=cache)
        self.assertEqual(c.status, INFEASIBLE)

    def test_first_helper(self):
        q = Q({2}, {3, 8})
        a = decide(q, 2, first_helper=1)
        b = decide(q, 2, first_helper=4)
        self.assertEqual({a.status, b.status}, {FEASIBLE})
        self.assertIsNone(a.helper_lb)
        c = decide(Q({2}, {256}, 256), 2, first_helper=1)
        self.assertEqual((c.status, c.helper_lb, c.exhausted), (INFEASIBLE, None, -1))


class TestAgainstReference(unittest.TestCase):
    def test_random(self):
        rng = random.Random(1)
        n = 0
        for _ in range(400):
            limit = rng.choice((10, 20, 40))
            S = set(rng.sample(range(1, limit + 1), rng.randint(1, 2)))
            free = set(rng.sample([v for v in range(1, limit + 1) if v not in S], rng.randint(1, 4)))
            goals = set(rng.sample(sorted(free), rng.randint(1, len(free))))
            ref = relaxed_helpers(S, free, limit, goals=goals, max_depth=3)
            d = decide(Q(S, free, limit, goals), 3, Limits.seconds(10))
            if ref is None:
                self.assertEqual(d.status, INFEASIBLE, (S, free, goals, limit))
            else:
                self.assertEqual(d.status, FEASIBLE, (S, free, goals, limit))
                self.assertEqual(d.helper_lb, ref, (S, free, goals, limit))
                have = replay_recipes(S, d.recipes, limit)
                self.assertTrue(goals <= have)
                n += 1
        self.assertGreater(n, 200)

    def test_large_values(self):
        """Large limit: compare with reference on a few small pools (budget <= 2)."""
        rng = random.Random(2)
        for _ in range(30):
            limit = 10**6
            S = set(rng.sample(range(2, 30), 2))
            # targets reachable with few helpers by construction
            a, b = sorted(S)
            h = a * b + a
            T = {h * b - a, (h + b) * a} if rng.random() < 0.5 else {h * h % limit or 7}
            T -= S
            d = decide(Q(S, T, limit), 2, Limits.seconds(10))
            ref = relaxed_helpers(S, T, limit, max_depth=2)
            if ref is None:
                self.assertEqual(d.status, INFEASIBLE)
            else:
                self.assertEqual(d.helper_lb, ref)

    def test_interruptions_never_false(self):
        rng = random.Random(4)
        for _ in range(150):
            limit = 40
            S = set(rng.sample(range(1, limit + 1), 2))
            free = set(rng.sample([v for v in range(1, limit + 1) if v not in S], 3))
            q = Q(S, free, limit)
            ref = relaxed_helpers(S, free, limit, max_depth=3)
            for nodes in (1, 3, 10, 40):
                d = decide(q, 3, Limits(max_nodes=nodes))
                if d.status == INFEASIBLE:
                    self.assertIsNone(ref)
                if d.status == FEASIBLE:
                    self.assertIsNotNone(ref)
                    self.assertGreaterEqual(len(d.recipes) - len(free - S), ref)
                if d.status == UNKNOWN and ref is not None:
                    self.assertLessEqual(d.exhausted, ref - 1)
                if d.helper_lb is not None and ref is not None:
                    self.assertLessEqual(d.helper_lb, ref)


if __name__ == "__main__":
    unittest.main()


DATA = Path(__file__).resolve().parents[1] / "data/puzzles.csv"
BASE = Path(__file__).resolve().parents[1] / "submissions/v18.csv"


@unittest.skipUnless(DATA.exists() and BASE.exists(), "competition data / v18 not present")
class TestRealScale(unittest.TestCase):
    def test_against_reference_on_real_values(self):
        """Goals drawn from early values of the v18 DAG (40-60 bit numbers)."""
        from santa.io import load_puzzles, load_submission
        from santa.path_relinking import lift
        P = {p.id: p for p in load_puzzles(DATA)}
        S = load_submission(BASE)
        rng = random.Random(1)
        ids = sorted(p.id for p in P.values() if len(p.starting_values) <= 2 and p.value_limit > 1 << 30)
        n = 0
        for pid in rng.sample(ids, 4):
            p = P[pid]
            defs, _ = lift(p, S[pid])
            st = set(p.starting_values)

            def anc(v):
                out, stack = set(), [v]
                while stack:
                    x = stack.pop()
                    if x in out or x in st:
                        continue
                    out.add(x)
                    stack += [defs[x][1], defs[x][2]]
                return out
            small = sorted(v for v in defs if 2 <= len(anc(v)) <= 4)
            if len(small) < 2:
                continue
            G = frozenset(rng.sample(small, 2))
            F = G | frozenset(rng.sample(sorted(set(p.targets)), 2))
            ref = relaxed_helpers(st, F, p.value_limit, max_depth=3, goals=G)
            d = decide(Query(frozenset(st), F, G, p.value_limit), 3, Limits.seconds(30))
            if ref is None:
                self.assertEqual(d.status, INFEASIBLE)
            else:
                self.assertEqual(d.helper_lb, ref)
            n += 1
        self.assertGreater(n, 0)
