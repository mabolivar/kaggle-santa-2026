import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from santa import w4_contract as C  # noqa: E402
from santa import w4_teacher as T  # noqa: E402
from santa.bidir_pulse import bidir_exact  # noqa: E402


class TestStatuses(unittest.TestCase):
    def test_exact_fixture(self):
        c = T.solve_relaxed({1}, {3, 4}, 8)
        self.assertEqual((c.status, c.lower, c.upper), (T.EXACT, 3, 3))
        self.assertEqual(c.upper, T.bfs_min_writes({1}, {3, 4}, 8))

    def test_clean_failed_cap_is_bounded_not_infeasible(self):
        c = T.solve_relaxed({1}, {7}, 8, cap=2)
        self.assertEqual(c.status, T.BOUNDED)
        self.assertEqual(c.lower, 3)
        self.assertIsNone(c.upper)

    def test_infeasible_by_closure(self):
        self.assertEqual(T.solve_relaxed({1}, {9}, 8).status, T.INFEAS)

    def test_cancellation_is_unknown_and_not_cached(self):
        cache, cnt = T.TeacherCache(), T.Counters()
        c = T.solve_relaxed({2}, {3, 128}, 256, cap=8, arm="start", cache=cache, max_nodes=2000, counters=cnt)
        self.assertEqual(c.status, T.UNKNOWN)
        self.assertEqual(cnt.unknown_interrupted, 1)
        self.assertEqual(len(cache.exact) + len(cache.bounded), 0)

    def test_corrupt_witness_blocks_certificate(self):
        def bad(starts, goals, limit, cap, **kw):
            w, recs, st = bidir_exact(starts, goals, limit, cap, **kw)
            return w, recs[:-1], st                       # drops the last write
        cnt = T.Counters()
        c = T.solve_relaxed({1}, {3, 4}, 8, counters=cnt, engine_fn=bad)
        self.assertEqual(c.status, T.UNKNOWN)
        self.assertEqual(cnt.false_certificates, 1)

    def test_none_at_sufficient_cap_is_a_defect(self):
        cnt = T.Counters()
        c = T.solve_relaxed({1}, {3}, 8, counters=cnt, engine_fn=lambda *a, **k: (None, (), {}))
        self.assertEqual(c.status, T.UNKNOWN)
        self.assertEqual(cnt.false_certificates, 1)


class TestCache(unittest.TestCase):
    def test_hit_stale_and_limit(self):
        cache = T.TeacherCache("v-a")
        T.solve_relaxed({1}, {3, 4}, 8, cache=cache, version="v-a")
        c = T.solve_relaxed({1}, {3, 4}, 8, cache=cache, version="v-a")
        self.assertTrue(c.cached)
        c2 = T.solve_relaxed({1}, {3, 4}, 8, cache=cache, version="v-b")        # solver version changed
        self.assertFalse(c2.cached)
        self.assertGreaterEqual(cache.stats["stale_miss"], 1)
        # a changed value limit is a different key: {1} -> {5} needs 3 writes at limit 5 but 3 at limit 8 too; use 6
        a = T.solve_relaxed({2}, {6}, 6, cache=cache)
        b = T.solve_relaxed({2}, {6}, 100, cache=cache)
        self.assertFalse(b.cached)
        self.assertEqual(a.upper, T.bfs_min_writes({2}, {6}, 6))
        self.assertEqual(b.upper, T.bfs_min_writes({2}, {6}, 100))

    def test_bounded_cap_keyed(self):
        cache = T.TeacherCache()
        T.solve_relaxed({1}, {7}, 8, cap=2, cache=cache)
        c = T.solve_relaxed({1}, {7}, 8, cap=3, cache=cache)
        self.assertFalse(c.cached)


class TestLabels(unittest.TestCase):
    def test_fixture_ties_and_detour(self):
        lab = T.label_state({1, 2}, {3, 4}, 8)
        self.assertEqual(lab["V"].upper, 2)
        by = {r["action"]["result"]: r for r in lab["rows"]}
        self.assertEqual(by[3]["regret"], 0)
        self.assertEqual(by[4]["regret"], 0)
        self.assertEqual(by[2]["regret"], 1)                 # repeated value wastes a write
        lab2 = T.label_state({1, 2, 3}, {4}, 8)
        self.assertEqual(lab2["V"].upper, 1)
        self.assertEqual({r["action"]["result"] for r in lab2["rows"] if r["minimiser"]}, {4})
        by2 = {r["action"]["result"]: r for r in lab2["rows"]}
        self.assertEqual(by2[5]["regret"], 1)               # diversion to 5 wastes one write

    def test_complete_actions_have_minimiser_and_regret_binary(self):
        for starts, goals, L in T.tiny_parents(6):
            for A in T.reachable_sets(starts, L):
                lab = T.label_state(A, goals, L)
                if not lab["terminal"]:
                    self.assertTrue(lab["minimisers"])
                for r in lab["rows"]:
                    self.assertIn(r["regret"], (0, 1))
                    want = 1 + T.bfs_min_writes(A | {r["action"]["result"]}, goals, L)
                    self.assertEqual(r["q_upper"], want)

    def test_generator_miss_not_repaired(self):
        lab = T.label_state({1, 2}, {3, 4}, 8, offered={C.make_action("+", 2, 3, 8)["action_id"]})
        self.assertTrue(lab["generator_miss"])
        self.assertEqual(len(lab["rows"]), len(C.legal_actions({1, 2}, 8)))

    def test_incomplete_enumeration_withholds_nothing_false(self):
        acts = [C.make_action("+", 1, 2, 8)]                # restricted pool: preference is pool-relative only
        lab = T.label_state({1, 2}, {3, 4}, 8, actions=acts)
        self.assertEqual(len(lab["rows"]), 1)

    def test_content_key_is_path_independent(self):
        self.assertEqual(T.content_key([2, 1], [4, 3], 8, "relaxed_full"), T.content_key([1, 2], [3, 4], 8, "relaxed_full"))
        self.assertNotEqual(T.content_key([1, 2], [3], 8, "relaxed_full"), T.content_key([1, 2], [3], 9, "relaxed_full"))


class TestPhysical(unittest.TestCase):
    def test_overwrite_breaks_suffix_and_seen_target_lost(self):
        goals = frozenset({3, 4})
        s = ((1, None), frozenset())
        info, succ, V = T.phys_graph((1,), (3, 4), 8, 2)
        root = ((1, None), frozenset())
        self.assertEqual(V[root], 3)
        # r1:=2, r0:=4 loses the only 1; goal 4 seen but 3 is then unreachable without re-deriving
        s1 = T.phys_step((1, None), frozenset(), goals, 8, "+", 0, 0, 1)
        s2 = T.phys_step(s1[0], s1[1], goals, 8, "+", 1, 1, 0)
        self.assertEqual(s2[0], (4, 2))
        self.assertEqual(s2[1], frozenset({4}))
        self.assertGreater(V[s2], 1)                          # relaxed would say 1 more write

    def test_illegal_moves(self):
        g = frozenset({3})
        self.assertIsNone(T.phys_step((1, None), frozenset(), g, 8, "+", 0, 1, 0))      # undefined source
        self.assertIsNone(T.phys_step((3, 2), frozenset(), g, 8, "/", 0, 1, 0))         # inexact division
        self.assertIsNone(T.phys_step((1, 2), frozenset(), g, 8, "-", 0, 1, 0))         # non-positive
        self.assertIsNone(T.phys_step((5, 5), frozenset(), g, 8, "+", 0, 1, 0))         # above the limit
        self.assertEqual(T.phys_step((5, 2), frozenset(), g, 8, "-", 0, 1, 0)[0], (3, 2))  # noncommutative order


if __name__ == "__main__":
    unittest.main()
