import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_bidir_pulse import SYN, _Calls  # noqa: E402

from santa.bidir_pulse import bidir_construct  # noqa: E402
from santa.pulse_join_audit import (HOOK_EDITS, Trace, fwd_filter, online_filter, pair_lb,  # noqa: E402
                                    prefix_closure, replay, traced_construct)
from santa.target_pulse import Node  # noqa: E402
from santa.verify import check_program  # noqa: E402

S = frozenset(SYN.starting_values)          # {2, 3}


def pool(seq, steps, inc=None):
    A = S | {s[0] for s in steps}
    return (seq, 0.0, frozenset(A), tuple(steps), inc)


def label(seq, D, macro=(), g=1, inc=None):
    return (seq, 0.0, Node(frozenset(D), g, ((), tuple(macro)), 1), inc)


class TestHooks(unittest.TestCase):
    def test_anchors_unique(self):
        import inspect
        import textwrap
        from santa import bidir_pulse
        src = textwrap.dedent(inspect.getsource(bidir_pulse.bidir_construct))
        for old, _ in HOOK_EDITS:
            self.assertEqual(src.count(old), 1, old)

    def test_traced_equals_untraced_with_call_budget(self):
        for arm in ("start", "meet", "bridge"):
            with _Calls(1500):
                a = bidir_construct(SYN, arm=arm, seconds=1e9, bridge=2)
            tr = Trace()
            with _Calls(1500):
                b = traced_construct(SYN, arm, seconds=1e9, trace=tr, bridge=2)
            self.assertEqual(a, b, arm)
            check_program(SYN, b)

    def test_rank_cost_is_valid_and_cov_is_default(self):
        for arm in ("meet", "bridge"):
            with _Calls(1500):
                a = bidir_construct(SYN, arm=arm, seconds=1e9, bridge=2)
            with _Calls(1500):
                b = traced_construct(SYN, arm, seconds=1e9, bridge=2, rank="cov")
            self.assertEqual(a, b)
            st = Counter()
            with _Calls(3000):
                c = traced_construct(SYN, arm, seconds=1e9, bridge=2, rank="cost", stats=st)
            check_program(SYN, c)
            self.assertEqual(st["meet_verify_fail"], 0)

    def test_trace_counts_match_stats(self):
        tr, st = Trace(), Counter()
        with _Calls(3000):
            traced_construct(SYN, "bridge", seconds=1e9, trace=tr, stats=st, bridge=2)
        self.assertEqual(len(tr.f), st["forward_labels"])
        self.assertEqual(len(tr.r), st["reverse_labels"])
        built = sum(1 for m in tr.m if m["outcome"] == "built")
        pruned = sum(1 for m in tr.m if m["outcome"] == "pruned")
        self.assertEqual(pruned, st["meet_pruned"])
        self.assertEqual(built, st["verified_direct"] + st["verified_bridge"] + st["meet_verify_fail"])

    def test_truncated_trace_is_disclosed(self):
        tr = Trace(cap=3)
        with _Calls(3000):
            traced_construct(SYN, "bridge", seconds=1e9, trace=tr, bridge=2)
        self.assertLessEqual(len(tr.r), 3)
        self.assertGreater(tr.truncated["rev"], 0)
        res = replay(SYN, tr, "bridge", 10 ** 9, cpu_cap=1.0)
        self.assertEqual(res["counts"]["trunc_rev"], tr.truncated["rev"])


class TestAlgebra(unittest.TestCase):
    def test_prefix_closure_keeps_dependencies_only(self):
        steps = [(5, "+", 2, 3), (7, "+", 5, 2), (6, "*", 2, 3), (9, "+", 7, 2)]
        self.assertEqual(prefix_closure(steps, {9}, S), [(5, "+", 2, 3), (7, "+", 5, 2), (9, "+", 7, 2)])
        self.assertEqual(prefix_closure(steps, {6}, S), [(6, "*", 2, 3)])
        self.assertEqual(prefix_closure(steps, set(), S), [])

    def test_missing_maximum(self):
        A = S | {5, 6}
        self.assertTrue(fwd_filter(A, frozenset({5, 6}), S))
        self.assertFalse(fwd_filter(A, frozenset({5, 12}), S))      # max(D)=12 not in A-S
        self.assertFalse(fwd_filter(A, frozenset({2}), S))          # max(D) is a start value

    def test_incompatible_pools_are_never_unioned(self):
        f1 = pool(1, [(5, "+", 2, 3)])
        f2 = pool(2, [(6, "*", 2, 3)])
        D = frozenset({5, 6})
        self.assertEqual(online_filter("meet", [f1, f2], D, 3, S), set())
        lab = label(3, D)
        lb, M, _ = pair_lb(f1[2], f1[3], lab[2], S, True)
        self.assertEqual(M, frozenset({6}))                 # missing set relative to ONE prefix
        lb2, M2, _ = pair_lb(f2[2], f2[3], lab[2], S, True)
        self.assertEqual(M2, frozenset({5}))

    def test_missing_set_larger_than_two_is_not_examined(self):
        f = pool(1, [(5, "+", 2, 3)])
        lab = label(2, {5, 20, 21, 22})
        self.assertIsNone(pair_lb(f[2], f[3], lab[2], S, False)[0])


class TestReplay(unittest.TestCase):
    def _tr(self, F, R):
        tr = Trace()
        tr.S, tr.f, tr.r = S, list(F), list(R)
        return tr

    def test_forward_arrival_last_uses_forward_incumbent(self):
        f = pool(5, [(5, "+", 2, 3)], inc=1000)          # arrives last
        r = label(2, {5}, inc=1)
        res = replay(SYN, self._tr([f], [r]), "meet", 10 ** 9, cpu_cap=2.0)
        c = res["counts"]
        self.assertEqual(c["direct_pairs"], 1)
        self.assertEqual(c["probed_online"], 1)           # forward arrival: max(D)=5 in A-S
        self.assertGreaterEqual(c.get("same_time_wins_vs_incumbent", 0), 1)
        self.assertEqual(res["wins"][0]["arrival"], "forward")
        self.assertEqual(res["wins"][0]["inc"], 1000)
        # the same pair with the reverse label last compares with the reverse incumbent (1)
        f2 = pool(1, [(5, "+", 2, 3)], inc=1000)
        r2 = label(2, {5}, inc=1)
        c2 = replay(SYN, self._tr([f2], [r2]), "meet", 10 ** 9, cpu_cap=2.0)["counts"]
        self.assertEqual(c2["dominated_untrimmed_lb"], 1)  # >= 1 write needed: dominated
        self.assertEqual(c2.get("same_time_wins_vs_incumbent", 0), 0)

    def test_dominated_expensive_meet(self):
        f = pool(1, [(5, "+", 2, 3)], inc=None)
        r = label(2, {5}, inc=1)
        c = replay(SYN, self._tr([f], [r]), "meet", 10 ** 9)["counts"]
        self.assertEqual(c["dominated_trimmed_lb"], 1)
        self.assertEqual(c.get("candidates", 0), 0)

    def test_trim_rescues_unused_definitions(self):
        # prefix defines 7 and 13 but D only needs 5; the trimmed bound is smaller by 2
        steps = [(5, "+", 2, 3), (7, "+", 5, 2), (13, "*", 2, 3)]
        A = S | {5, 7, 13}
        lab = label(2, {5})
        lf, _, _ = pair_lb(A, steps, lab[2], S, False)
        lt, _, pre = pair_lb(A, steps, lab[2], S, True)
        self.assertEqual(lf - lt, 2)
        self.assertEqual(pre, [(5, "+", 2, 3)])

    def test_cpu_cap_leaves_unknown(self):
        f = [pool(i, [(5, "+", 2, 3)]) for i in range(1, 4)]
        r = [label(10 + i, {5}) for i in range(3)]
        c = replay(SYN, self._tr(f, r), "meet", 10 ** 9, cpu_cap=0.0)["counts"]
        self.assertEqual(c["unknown_pairs"], c["pairs_total"])
        self.assertEqual(c.get("same_time_wins_vs_incumbent", 0), 0)


if __name__ == "__main__":
    unittest.main()
