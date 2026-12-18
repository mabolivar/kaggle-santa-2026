import random
import sys
import unittest
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pulse_reference import ordered_moves, relaxed_helpers  # noqa: E402
from santa.arithmetic import (close, enumerate_recipes, extend, one_step_inverse,  # noqa: E402
                              pair_results, produce)
from santa.pulse_types import Query, replay_recipes  # noqa: E402


class TestGenerator(unittest.TestCase):
    def test_f9(self):
        idx = enumerate_recipes({2, 3}, 10)
        self.assertEqual(idx.results(), frozenset({1, 4, 5, 6, 9}))
        idx2 = extend(idx, {5})
        self.assertIn(10, idx2.results())
        self.assertNotIn(5, idx2.results())
        self.assertEqual(idx.results(), frozenset({1, 4, 5, 6, 9}))   # parent untouched

    def test_against_ordered_reference(self):
        rng = random.Random(7)
        for limit in (10, 30, 1000, 10**18):
            for _ in range(60):
                k = rng.randint(1, 6)
                hi = min(limit, 60 if limit < 1000 else limit)
                A = frozenset(rng.randint(1, hi) for _ in range(k))
                ref = ordered_moves(A, limit)
                idx = enumerate_recipes(A, limit)
                self.assertEqual(set(idx.by_result), set(ref))
                for v, ws in idx.by_result.items():
                    for r in ws:
                        self.assertIn((r.op, r.left, r.right), ref[v])
                    # every witness ordered or its commutative mirror is in the reference
                    for (op, a, b) in ref[v]:
                        if op in "+*":
                            a, b = min(a, b), max(a, b)
                        self.assertIn((op, a, b), {(r.op, r.left, r.right) for r in ws})

    def test_edges(self):
        L = 10**18
        self.assertEqual([r.op for r in pair_results(7, 7, 100)], ["+", "*", "/"])
        self.assertEqual(pair_results(10**9, 10**9, L)[1].result, 10**18)      # x*y == limit ok
        self.assertFalse(any(r.op == "*" for r in pair_results(10**9, 10**9 + 1, L)))
        self.assertFalse(any(r.op == "/" for r in pair_results(2, 3, 10)))     # inexact
        self.assertFalse(any(r.result <= 0 for r in pair_results(5, 5, 10)))  # no zero
        self.assertEqual([r.op for r in pair_results(L - 1, 1, L)], ["+", "-", "*", "/"])
        self.assertEqual([r.op for r in pair_results(L, 1, L)], ["-", "*", "/"])

    def test_incremental_matches_rebuild(self):
        rng = random.Random(3)
        for limit in (50, 10**6):
            for _ in range(40):
                A = set(rng.sample(range(1, min(limit, 200)), rng.randint(1, 5)))
                idx = enumerate_recipes(A, limit)
                for _ in range(4):
                    add = {rng.choice(sorted(idx.results()))} if len(idx) else set()
                    if rng.random() < 0.3:
                        add.add(rng.randint(1, min(limit, 200)))
                    child = extend(idx, add)
                    A |= add
                    full = enumerate_recipes(A, limit)
                    self.assertEqual(child.by_result, full.by_result)
                    idx = child

    def test_inverse_complete(self):
        rng = random.Random(11)
        limit = 300
        for _ in range(200):
            A = frozenset(rng.sample(range(1, 60), rng.randint(1, 4)))
            t = rng.randint(1, limit)
            if t in A:
                continue
            inv = one_step_inverse(t, A, limit)
            for h in range(1, limit + 1):
                if h in A:
                    continue
                makes = t in ordered_moves(A | {h}, limit)
                if makes and t not in ordered_moves(A, limit):
                    self.assertIn(h, inv, (A, t, h))

    def test_produce(self):
        self.assertEqual(produce(8, {2, 4}, 10).result, 8)
        self.assertIsNone(produce(7, {2}, 10))


class TestClose(unittest.TestCase):
    def check_close(self, S, T, limit):
        A, recs = close(S, T, limit)
        have = replay_recipes(S, recs, limit)
        self.assertEqual(have, set(A))
        # fixed point: no free value reachable in one step
        self.assertFalse(set(ordered_moves(A, limit)) & (set(T) - A))
        return A, recs

    def test_f1(self):
        A, recs = self.check_close({2}, {2, 4, 8}, 10)
        self.assertEqual(A, {2, 4, 8})
        self.assertEqual(len(recs), 2)

    def test_random_fixed_points(self):
        rng = random.Random(5)
        for _ in range(300):
            limit = rng.choice((10, 40, 500))
            S = set(rng.sample(range(1, min(limit, 40) + 1), rng.randint(1, 3)))
            T = set(rng.sample(range(1, limit + 1), rng.randint(1, 6)))
            self.check_close(S, T, limit)

    def test_query_validation(self):
        with self.assertRaises(ValueError):
            Query(frozenset({2}), frozenset({4}), frozenset({8}), 10)
        with self.assertRaises(ValueError):
            Query(frozenset({20}), frozenset({4}), frozenset({4}), 10)


def appendix_search(S, T, contract, moves):
    """Verbatim Appendix A search: (depth, distinct states)."""
    def cl(A):
        if contract:
            while (hits := moves(A) & T):
                A = A | hits
        return A
    level = {cl(S)}
    seen = set(level)
    depth = 0
    while level:
        if any(T <= A for A in level):
            return depth, len(seen)
        level = {cl(A | {z}) for A in level for z in moves(A)} - seen
        seen.update(level)
        depth += 1
    return None, len(seen)


class TestAppendixA(unittest.TestCase):
    def test_states_and_decide(self):
        """Appendix A: 5,430 agreements, 274,479 plain vs 17,711 closed states, and decide()
        returns the same optimum on every case."""
        from functools import cache
        from collections import Counter
        from itertools import product
        from santa.helper_pulse import decide
        from santa.pulse_types import FEASIBLE

        @cache
        def moves(A):
            return frozenset(z for x, y in product(A, repeat=2)
                             for z in (x + y, x - y, x * y, x // y if x % y == 0 else 0)
                             if 1 <= z <= 10) - A
        V = frozenset(range(1, 11))
        raw = closed = 0
        counts = Counter()
        for k, m in product((1, 2), (1, 2, 3)):
            for s in combinations(V, k):
                S = frozenset(s)
                for t in combinations(V - S, m):
                    T = frozenset(t)
                    d, a = appendix_search(S, T, False, moves)
                    h, b = appendix_search(S, T, True, moves)
                    self.assertEqual(d, None if h is None else m + h)
                    raw += a
                    closed += b
                    counts[h] += 1
                    dec = decide(Query(S, T, T, 10), 3)
                    self.assertEqual(dec.status, FEASIBLE)
                    self.assertEqual(dec.helper_lb, h)
                    self.assertEqual(len(dec.recipes), m + h)
                    self.assertTrue(T <= replay_recipes(S, dec.recipes, 10))
        self.assertEqual(sum(counts.values()), 5430)
        self.assertEqual((raw, closed), (274479, 17711))

    def test_counts(self):
        """Appendix A: contracted and plain BFS agree on 5,430 cases; helper histogram."""
        from collections import Counter
        V = range(1, 11)
        counts = Counter()
        n = 0
        for k in (1, 2):
            for s in combinations(V, k):
                S = frozenset(s)
                rest = [v for v in V if v not in S]
                for m in (1, 2, 3):
                    for t in combinations(rest, m):
                        h = relaxed_helpers(S, t, 10, contract=True)
                        counts[h] += 1
                        n += 1
        self.assertEqual(n, 5430)
        self.assertEqual(dict(counts), {0: 1962, 1: 2730, 2: 715, 3: 23})


if __name__ == "__main__":
    unittest.main()
