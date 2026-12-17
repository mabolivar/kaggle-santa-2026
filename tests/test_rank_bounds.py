import random
import unittest

from santa import rank_bounds as rb
from santa import rank_manifest as rm


def row(lb, ub, status=None, **kw):
    status = status or ("optimal" if lb == ub else "bounded")
    base = dict(manifest="m", puzzle="p", split="train", policy="anchor", iteration=0, state="s", task="proof",
                action="a", candidates="c", witness=None, features=[], teacher="R2", scope=rb.SCOPE, units=rb.UNITS,
                lb=lb, ub=ub, status=status, continuation="x", cpu_s=0.0, seed=0, verified=True)
    base.update(kw)
    return rm.make_row(**base)


class Intervals(unittest.TestCase):
    def test_separated_prefers(self):
        a, b = row(35, 39, action="a"), row(42, 45, action="b")
        self.assertEqual(rm.strict_preference(a, b), -1)
        self.assertEqual(rm.strict_preference(b, a), 1)

    def test_overlap_abstains(self):
        self.assertIsNone(rm.strict_preference(row(35, 39), row(37, 41)))

    def test_touching_abstains(self):          # UB == LB is not strict
        self.assertIsNone(rm.strict_preference(row(35, 39), row(39, 41)))

    def test_tie_and_unknown(self):
        self.assertEqual(rm.strict_preference(row(5, 5), row(5, 5)), 0)
        u = row(30, None, status="unknown", lb_source="decide_exhausted_budget")
        self.assertIsNone(rm.strict_preference(u, row(50, 60)))     # an interrupted row has no UB: no preference
        with self.assertRaises(ValueError):
            row(30, None, status="unknown")                         # lb without independent source is refused


class Handwritten(unittest.TestCase):
    def check(self, S, D, L, acts, **kw):
        return rb.verify_fixture(S, D, L, acts, **kw)

    def test_multi_goal_action_counts_writes_once(self):
        S, D, L = {1, 2}, {4, 8}, 64
        A = [[4, "+", 2, 2], [8, "+", 4, 4]]          # satisfies both goals
        B = [[3, "+", 1, 2]]
        a = rb.ActionBound("a", frozenset(S), frozenset(D), L, A)
        self.assertEqual((a.c, a.lb_card, len(a.Dp)), (2, 2, 0))
        self.assertTrue(a.optimal)
        r = self.check(S, D, L, [A, B])
        self.assertEqual(r["strict"], 1)

    def test_tie(self):
        S, D, L = {1, 2}, {4, 8}, 64
        r = self.check(S, D, L, [[[4, "+", 2, 2]], [[3, "+", 1, 2]]])
        self.assertEqual(r["strict"] + r["ties"] + r["open"], 1)

    def test_changed_starts_and_limits(self):
        for S, L in (({2, 3}, 9), ({2, 5}, 9), ({2, 5}, 30), ({4, 5}, 20), ({4, 5}, 24)):
            D = {9} if max(S) < 6 else {20}
            if max(D) > L:
                continue
            acts = [[[v, "+", a, b]] for v, a, b in ((s + t, s, t) for s in sorted(S) for t in sorted(S) if s <= t)
                    if v <= L]
            self.check(S, D, L, acts)

    def test_timeout_is_never_negative(self):
        S, D, L = {1, 2, 3}, {17, 29}, 64
        acts = [[[5, "+", 2, 3]], [[4, "+", 1, 3]], [[6, "+", 3, 3]]]
        acts_b = [rb.ActionBound(str(i), frozenset(S), frozenset(D), L, d) for i, d in enumerate(acts)]
        rb.refine_state(acts_b, (0, 1, 2), nodes=1)
        for a in acts_b:
            self.assertTrue(a.lb >= a.lb_card)
        r = self.check(S, D, L, acts, nodes=1)       # node cap 1: whatever is emitted must still be true
        self.assertEqual(r["strict"] + r["ties"] + r["open"], 3)

    def test_ub_is_verified_by_replay(self):
        a = rb.ActionBound("a", frozenset({1, 2}), frozenset({7}), 64, [[3, "+", 1, 2]])
        a.refine(2, 3000)
        self.assertTrue(a.optimal)
        self.assertEqual(a.ub, 3)          # 3; helper 4 = 2+2; 7 = 3+4
        self.assertEqual(a.ub, rb.forced_action_opt({1, 2}, {7}, 64, a.defs))


class Random(unittest.TestCase):
    def test_zero_false_certificates(self):
        tot = rb.run_smoke(n=40, seed=1)
        self.assertGreater(tot["pairs"], 0)

    def test_rows_roundtrip(self):
        rng = random.Random(3)
        S, D, L, acts = rb.random_instance(rng)
        A = [rb.ActionBound(rm.chash(d), frozenset(S), frozenset(D), L, d) for d in acts]
        rb.refine_state(A, (0, 1, 2), 3000, stop_when_resolved=False)
        rows = rb.make_rows("m", "p", "train", "s", A)
        full, _ = rb.pair_counts(A)
        self.assertEqual(set(rb.certified_pairs(rows)), full)


if __name__ == "__main__":
    unittest.main()
