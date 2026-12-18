"""Lane H tests: recipe graph, grouping, commitments, fallback and replay metrics (tiny synthetic puzzles)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from santa import w5_contract as W  # noqa: E402
from santa import w5h_share as H  # noqa: E402
from santa.io import Puzzle  # noqa: E402
from santa.verify import check_program  # noqa: E402

LIM = 10 ** 9


def tiny(targets=(10752, 16128, 777777), starts=(2, 3, 7)):
    return Puzzle(id="t_tiny", starting_values=tuple(starts), targets=tuple(targets), value_limit=LIM)


class Graph(unittest.TestCase):
    def test_illegal_arithmetic(self):
        g = H.RecipeGraph((2, 3), LIM)
        with self.assertRaises(H.IllegalArithmetic):
            g.add(7, "+", 2, 3)               # 2+3 != 7
        with self.assertRaises(H.IllegalArithmetic):
            g.add(1, "-", 2, 3)               # non-positive operand result mismatch
        with self.assertRaises(H.IllegalArithmetic):
            g.add(2 * LIM, "*", 2, LIM)       # out of range
        with self.assertRaises(H.IllegalArithmetic):
            g.add(5, "/", 5, 2)               # inexact division

    def test_overwrite_incompatible_and_reuse(self):
        g = H.RecipeGraph((2, 3), LIM, strict=True)
        self.assertTrue(g.add(6, "*", 2, 3))
        self.assertFalse(g.add(6, "*", 3, 2))    # same write up to operand order: reuse
        self.assertEqual(g.reused, 1)
        with self.assertRaises(H.Incompatible):
            g.add(6, "+", 3, 3)                   # same value, different definition
        g2 = H.RecipeGraph((2, 3), LIM)
        g2.add(6, "*", 2, 3)
        g2.add(6, "+", 3, 3)
        self.assertEqual((g2.dropped, g2.defs[6]), (1, ("*", 2, 3)))

    def test_cycle(self):
        g = H.RecipeGraph((2,), LIM)
        g.add(8, "*", 4, 2)                      # 4 not yet defined
        g.add(4, "/", 8, 2)                      # 4 = 8 / 2: numerically consistent, cyclic
        with self.assertRaises(H.CycleError):
            g.linearize()

    def test_undefined_operand(self):
        g = H.RecipeGraph((2,), LIM)
        g.add(12, "*", 6, 2)
        with self.assertRaises(H.ShareError):
            g.linearize()

    def test_topological_order(self):
        g = H.RecipeGraph((2, 3), LIM)
        g.add(36, "*", 6, 6)                     # inserted before its operand
        g.add(6, "*", 2, 3)
        self.assertEqual([w[3] for w in g.linearize()], [6, 36])


class Grouping(unittest.TestCase):
    def test_unsupported_inputs(self):
        self.assertIsNone(H.pair_relation(1009, 1013))           # coprime, residual too small a saving
        self.assertIsNone(H.choose_pair([]))
        self.assertEqual(H.pair_candidates([5], {}), [])

    def test_relations(self):
        self.assertEqual(H.pair_relation(10752, 16128)[0], "factor")
        r = H.pair_relation(1 << 20, (1 << 20) * 3 + 0)
        self.assertEqual(r[0], "quotient")
        self.assertEqual(H.pair_relation(10 ** 9 + 5, 10 ** 9 + 9)[0], "residual")

    def test_distant_preference_and_determinism(self):
        rows = [{"a": 1, "b": 2, "relation": "factor", "score": 40, "param": 1, "span": 1},
                {"a": 3, "b": 4, "relation": "factor", "score": 35, "param": 1, "span": 12},
                {"a": 5, "b": 6, "relation": "factor", "score": 20, "param": 1, "span": 30}]
        c = H.choose_pair(rows)
        self.assertEqual((c["a"], c["b"], c["distant"]), (3, 4, True))     # 35 >= 0.75*40; 20 is not eligible
        self.assertEqual(H.choose_pair(rows[:1])["distant"], False)
        self.assertEqual(H.choose_pair(list(reversed(rows))), c)


class Commitments(unittest.TestCase):
    def setUp(self):
        self.pz = tiny()
        self.root = W.root_state(self.pz)
        self.pair = {"a": 10752, "b": 16128, "relation": "factor", "param": 5376, "score": 13}

    def test_joint_uses_shared_helper_twice(self):
        rc = H.Recipes(self.root)
        cands, rej = H.joint_candidates(self.root, self.pair, rc)
        self.assertTrue(cands)
        c = H.select(cands)
        w = c["plan"].writes
        users = [x for x in w if x[3] in (10752, 16128)]
        self.assertEqual(len(users), 2)
        self.assertTrue(all(5376 in (x[1], x[2]) for x in users))
        self.assertEqual(c["uncovered"], 0)
        W.check_plan(self.root, c["plan"])

    def test_independent_merge_and_same_selector(self):
        rc = H.Recipes(self.root)
        ic, _ = H.independent_candidates(self.root, self.pair, rc)
        sel = H.select(ic)
        self.assertEqual(sel["uncovered"], 0)
        self.assertEqual(len({w[3] for w in sel["plan"].writes}), len(sel["plan"].writes))   # no duplicate writes
        W.check_plan(self.root, sel["plan"])

    def test_cap_truncation_is_prefix_and_recorded(self):
        w = []
        v = 2
        for k in range(30):
            w.append(("+", v, 2, v + 2) if False else ("*", 2, 2, 4) if k == 0 else ("+", 4 + 2 * (k - 1), 2, 4 + 2 * k))
        c = H._finalise(self.root, w, [10752], "joint", {})
        self.assertTrue(c["truncated"])
        self.assertEqual(len(c["plan"].writes), H.CAP)
        self.assertEqual(c["total_unique"], 30)
        self.assertEqual(c["uncovered"], 1)

    def test_identical_prefix_s_equals_j_when_short(self):
        p = W.make_plan([("*", 2, 3, 6), ("*", 6, 7, 42)], "joint", H.NAME)
        self.assertEqual(H.prefix_plan(p, 6).writes, p.writes)
        q = W.make_plan([("*", 2, 3, 6), ("*", 6, 7, 42), ("*", 42, 2, 84)], "joint", H.NAME)
        self.assertEqual(H.prefix_plan(q, 2).writes, q.writes[:2])
        W.check_plan(self.root, H.prefix_plan(q, 2))


class Runner(unittest.TestCase):
    def test_full_run_valid_and_metrics(self):
        pz = tiny()
        r = H.run_parent(pz, ceiling=30.0)
        self.assertEqual(r["status"], "ok")
        for a in "BSIJ":
            self.assertGreater(r[a]["len"], 0)
        j = r["J"]
        self.assertTrue(j["valid"])
        self.assertTrue(j["helper_in_closure"] and j["both_consume"])
        self.assertEqual(j["rebuilds"], 0)
        self.assertEqual(r["S"]["coincide"], len(j["_commit"]) <= H.S_CAP)
        prog = [tuple(i) for i in j["_prog"]]
        self.assertEqual(check_program(pz, prog), j["len"])

    def test_no_group_is_fallback_with_control_length(self):
        pz = tiny(targets=(1009, 1013, 2027), starts=(2, 3, 7))
        r = H.run_parent(pz, ceiling=30.0)
        self.assertEqual(r["status"], "no_group")
        self.assertTrue(all(r[a]["fallback"] and r[a]["len"] == r["B"]["len"] for a in "SIJ"))

    def test_timeout_falls_back(self):
        pz = tiny()
        root = W.root_state(pz)
        plan = W.make_plan([("*", 2, 3, 6)], "joint", H.NAME)
        rec = H._arm_record(pz, root, plan, 6, [10752, 16128], -1.0, 0.0, 99, "J")
        self.assertEqual((rec["fallback"], rec["stage"], rec["len"]), (True, "timeout", 99))

    def test_bad_commitment_is_stage_counted_fallback(self):
        pz = tiny()
        root = W.root_state(pz)
        bad = W.Plan((("*", 2, 5, 10),), "joint", "x")           # operand 5 unavailable
        rec = H._arm_record(pz, root, bad, None, [10752], 10.0, 0.0, 77, "I")
        self.assertEqual((rec["fallback"], rec["stage"], rec["len"]), (True, "apply", 77))

    def test_dead_write_deleted_by_allocator(self):
        pz = tiny()
        root = W.root_state(pz)
        dead = W.make_plan([("+", 2, 3, 5), ("*", 5, 5, 25)], "joint", H.NAME)       # 25 never needed
        rec = H._arm_record(pz, root, dead, 25, [10752, 16128], 20.0, 0.0, 99, "J")
        self.assertFalse(rec["fallback"])
        self.assertTrue(rec["helper_in_commit"])
        self.assertEqual(rec["helper_deleted"], not rec["helper_in_closure"])
        self.assertEqual(rec["helper_deleted"], not rec["helper_written_in_replay"])
        self.assertEqual(rec["committed_total"], rec["final_prefix_len"])
        self.assertLessEqual(rec["len"], rec["committed_total"])


if __name__ == "__main__":
    unittest.main()
