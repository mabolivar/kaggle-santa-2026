import json
import random
import sys
import unittest
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from santa import pulse_families as pf  # noqa: E402
from santa.arithmetic import enumerate_recipes  # noqa: E402


def repo_bfs_opt(S, limit):
    """Joint optimum per disjoint pair by BFS over frozensets using the repository's recipe index
    (independent of the bitmask BFS in pulse_families)."""
    goals = [v for v in range(1, limit + 1) if v not in S]
    left = set(combinations(goals, 2))
    opt = {}
    layer = {frozenset()}
    n = 0
    while left:
        n += 1
        nxt = set()
        for B in layer:
            A = frozenset(S) | B
            for z in enumerate_recipes(A, limit).by_result:
                nxt.add(B | {z})
        layer = nxt
        for B in layer:
            for pr in combinations(sorted(B), 2):
                if pr in left:
                    opt[pr] = n
                    left.discard(pr)
    return opt


class TestTiny(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary, cls.rows = pf.evaluate_tiny()

    def test_reach_matches_repo(self):
        rng = random.Random(3)
        reach = pf._make_reach(20)
        for _ in range(200):
            A = rng.sample(range(1, 21), rng.randint(1, 6))
            idx = enumerate_recipes(A, 20)
            got = set(pf.bits_of(reach(pf.mask_of(A)))) - set(A)
            self.assertEqual(got, set(idx.by_result))

    def test_expected_counts(self):
        c = self.summary["counts"]
        self.assertEqual(c["cases"], 1008)
        self.assertEqual((c["('write', 0)"], c["('write', 1)"], c["('write', 2)"]), (915, 92, 1))
        self.assertEqual((c["('helper', 0)"], c["('helper', 1)"]), (1000, 8))
        self.assertEqual(c["full_hit"], 1008)
        # cumulative counts quoted in the research note
        self.assertEqual(915 + 92, 1007)

    def test_joint_opt_against_repo_bfs(self):
        for s in ((7,), (2, 3), (5,)):
            fam = pf.tiny_families(s)
            self.assertEqual(fam["opt"], repo_bfs_opt(set(s), 20), s)

    def test_share7_regression(self):
        fam = pf.tiny_families((7,))
        self.assertEqual(fam["opt"][(11, 15)], 5)
        T = pf.mask_of((11, 15))
        P = fam["plans"]
        # the five-write union exists in the complete families
        self.assertEqual(pf.best_union(P[11], P[15]), 5)
        # each goal's local optimum is 4 writes; with one extra write per goal the best union is 6
        a = min(pf.popcount(p) for p in P[11])
        b = min(pf.popcount(p) for p in P[15])
        self.assertEqual((a, b), (4, 3))
        lx = [p for p in P[11] if pf.popcount(p) <= a + 1]
        ly = [p for p in P[15] if pf.popcount(p) <= b + 1]
        self.assertEqual(pf.best_union(lx, ly), 6)
        lx = [p for p in P[11] if pf.popcount(p) <= a + 2]
        ly = [p for p in P[15] if pf.popcount(p) <= b + 2]
        self.assertEqual(pf.best_union(lx, ly), 5)
        # the frozen witness replays and is the union of two plans
        w = pf.replay_steps([7], [s for p in pf.SHARE7["plans"] for s in p["steps"]][:4], 20)
        self.assertEqual(w, {1, 2, 4, 11})
        pf.validate_fixture_row(pf.SHARE7)
        self.assertEqual(pf.SHARE7["plans"][1]["steps"][-1], [15, "+", 11, 4])

    def test_policies_monotone_and_k16_recovers(self):
        c = self.summary["counts"]
        for pol in ("shortest", "helper", "helper_div"):
            hits = [c[f"('{pol}', {K}, 'hit')"] for K in (4, 8, 16)]
            self.assertEqual(hits, sorted(hits))
        self.assertEqual(c["('helper', 16, 'hit')"], 1008)

    def test_retain_deterministic_and_bounded(self):
        fam = pf.tiny_families((7,))
        T = pf.mask_of((11, 15))
        for pol in ("shortest", "helper", "helper_div"):
            a = pf.retain(fam["plans"][11], 1 << 11, T, 8, pol)
            b = pf.retain(list(reversed(fam["plans"][11])), 1 << 11, T, 8, pol)
            self.assertEqual(a, b)
            self.assertEqual(len(a), 8)
            self.assertEqual(len(set(a)), 8)

    def test_fixture_rows_replay(self):
        rows = list(pf.tiny_fixture_rows(pools=((7,), (2, 3))))
        self.assertGreater(len(rows), 300)
        for r in rows:
            pf.validate_fixture_row(json.loads(json.dumps(r)))
            for p in r["plans"]:
                self.assertEqual(p["steps"][-1][0], p["goal"])

    def test_fixture_validation_rejects(self):
        bad = json.loads(json.dumps(pf.SHARE7))
        bad["plans"][0]["steps"][3][3] = 5
        with self.assertRaises(ValueError):
            pf.validate_fixture_row(bad)
        bad = json.loads(json.dumps(pf.SHARE7))
        bad["S"] = [11, 7]
        with self.assertRaises(ValueError):
            pf.validate_fixture_row(bad)


if __name__ == "__main__":
    unittest.main()
