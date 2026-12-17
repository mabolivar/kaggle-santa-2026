import sys
import time
import unittest
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pulse_reference import relaxed_helpers  # noqa: E402
from collections import Counter  # noqa: E402

from santa.bidir_pulse import ARMS, bidir_construct, bidir_exact, forward_children  # noqa: E402
from santa.io import Puzzle, load_puzzles  # noqa: E402
from santa.target_pulse import Constructor, tf_construct  # noqa: E402
from santa.verify import check_program  # noqa: E402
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


SYN = Puzzle("syn", (2, 3), (1000, 4097, 77777), 100000)
PUZZLES = Path(__file__).resolve().parents[1] / "data" / "puzzles.csv"


def _real():
    if not PUZZLES.exists():
        return None
    return {p.id: p for p in load_puzzles(PUZZLES)}.get("scored_0021")


class _Calls:
    """Deterministic budget: Constructor.out_of_time turns True after n calls (no wall clock)."""

    def __init__(self, n):
        self.n, self.orig = n, Constructor.out_of_time

    def __enter__(self):
        left = [self.n]

        def oot(_self):
            left[0] -= 1
            return left[0] < 0
        Constructor.out_of_time = oot

    def __exit__(self, *a):
        Constructor.out_of_time = self.orig


class TestLarge(unittest.TestCase):
    def test_arms_valid(self):
        puzzles = [SYN] + ([_real()] if _real() else [])
        for p in puzzles:
            for arm in ARMS:
                st, meets = Counter(), []
                prog = bidir_construct(p, arm=arm, seconds=0.5, stats=st, meets=meets, bridge=2)
                self.assertIsNotNone(prog, (p.id, arm))
                check_program(p, prog)
                self.assertEqual(st["meet_verify_fail"], 0)
                self.assertEqual(st["meet_complete_fail"], 0)
                self.assertTrue(st["best_source"])

    def test_start_has_no_forward_work(self):
        st = Counter()
        bidir_construct(SYN, arm="start", seconds=0.3, stats=st)
        for k in ("forward_labels", "probes", "bridge_queries", "direct_meets", "verified_direct"):
            self.assertEqual(st[k], 0, k)
        self.assertEqual(st["best_source"], "fallback")

    def _same_as_tf_beam(self, p):
        for n in (60, 400, 1500):
            with _Calls(n):
                a = bidir_construct(p, arm="start", seconds=1e9)
            with _Calls(n):
                b = tf_construct(p, mode="beam", seconds=1e9)
            self.assertEqual(a, b, (p.id, n))

    def test_start_equals_tf_beam_synthetic(self):
        self._same_as_tf_beam(SYN)

    def test_start_equals_tf_beam_real(self):
        p = _real()
        if p is None:
            self.skipTest("data/puzzles.csv missing")
        self._same_as_tf_beam(p)

    def test_forced_direct_meet(self):
        # deterministic budget; the forward beam holds a pool covering a reverse label's demand
        st, meets = Counter(), []
        with _Calls(3000):
            prog = bidir_construct(SYN, arm="meet", seconds=1e9, stats=st, meets=meets)
        check_program(SYN, prog)
        self.assertGreaterEqual(st["direct_meets"], 1)
        self.assertGreaterEqual(st["verified_direct"], 1)
        self.assertGreaterEqual(len(meets), 1)
        for m in meets:
            self.assertIn(m["arrival"], ("forward", "reverse"))
            self.assertTrue(set(m["demand"]) <= set(m["prefix"]))      # one prefix, D <= A
            self.assertEqual(m["kind"], "direct")
        self.assertEqual(st["meets_forward_arrival"] + st["meets_reverse_arrival"],
                         st["verified_direct"] + st["meet_verify_fail"])
        self.assertEqual(st["bridge_queries"], 0)
        self.assertEqual(st["improved_by_direct"] >= 1, st["best_source"] == "direct")

    def test_bridge_queries_and_skip(self):
        st, meets = Counter(), []
        with _Calls(3000):
            prog = bidir_construct(SYN, arm="bridge", seconds=1e9, stats=st, meets=meets, bridge=2)
        check_program(SYN, prog)
        self.assertGreaterEqual(st["bridge_queries"], 1)
        self.assertEqual(st["bridge_queries"], st["bridge_hits"] + st["bridge_certified_pair_misses"]
                         + st["bridge_unknown"])
        for m in meets:
            if m["kind"] == "bridge":
                self.assertTrue(0 < m["bridge"] <= 2)
        # r < |M| for every pair: no query is made
        st0 = Counter()
        with _Calls(3000):
            check_program(SYN, bidir_construct(SYN, arm="bridge", seconds=1e9, stats=st0, bridge=0))
        self.assertEqual(st0["bridge_queries"], 0)

    def test_deadline(self):
        t0 = time.monotonic()
        bidir_construct(SYN, arm="bridge", seconds=0.5)
        self.assertLess(time.monotonic() - t0, 0.8)
        t0 = time.monotonic()
        bidir_construct(SYN, arm="meet", seconds=0.5)
        self.assertLess(time.monotonic() - t0, 0.8)


if __name__ == "__main__":
    unittest.main()
