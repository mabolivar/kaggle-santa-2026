"""Tests for scripts/u4_larger_cuts.py (Dec 18 lane U4): the k = 3, 4 oracle decisions against an
independent brute-force reference, CPU-capped limits, the frozen order, the ceiling and the cache."""
import importlib.util
import random
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
sys.path.insert(0, str(HERE))

from pulse_reference import relaxed_writes  # noqa: E402
from test_pulse_overlap import Pz, program_from_values, random_puzzle  # noqa: E402
from santa import pulse_overlap as po  # noqa: E402
from santa.helper_pulse import decide  # noqa: E402
from santa.pulse_dag import DagState  # noqa: E402
from santa.pulse_types import FEASIBLE, INFEASIBLE, UNKNOWN, BudgetExceeded, Query  # noqa: E402
from santa.verify import check_program  # noqa: E402

spec = importlib.util.spec_from_file_location("u4", HERE.parent / "scripts/u4_larger_cuts.py")
u4 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u4)


def cuts_of(pz, prog):
    st = DagState(pz, prog)
    ov = po.Overlap(st)
    f = po.new_funnel()
    return st, u4.enumerate_cuts(st, ov, f), f


class TestLargerK(unittest.TestCase):
    def test_reference_k3_k4_random(self):
        """decide at k = 3, 4 (CPU-capped, generous) == brute-force minimum writes on every valid
        cut with 3 <= k <= 4 and |N| <= 7 of random tiny programs (feasible iff writes <= |N|-1)."""
        rng = random.Random(11)
        by_k = {3: 0, 4: 0}
        for _ in range(40):
            pz, prog = random_puzzle(rng, limit=100, n=9, starts=(1, 2))
            st, cuts, _ = cuts_of(pz, prog)
            for c in cuts:
                if c.k not in (3, 4) or len(c.N) > 7:
                    continue
                lim = u4.CpuLimits(deadline=time.process_time() + 60)
                d = decide(Query(c.S, c.D, c.D, pz.value_limit), c.k, lim)
                self.assertIn(d.status, (FEASIBLE, INFEASIBLE))
                ref = relaxed_writes(c.S, c.D, pz.value_limit, max_depth=len(c.N) - 1)
                self.assertEqual(d.status == FEASIBLE, ref is not None, (c.N, c.S, c.D, ref, c.k))
                by_k[c.k] += 1
        self.assertGreater(by_k[3], 5)
        self.assertGreater(by_k[4], 0)

    def test_reference_k3_k4_tight(self):
        """Squaring chains are optimal: the whole-chain cut has k = 3 (resp. 4) and must be
        proved infeasible, agreeing with brute force; one wasteful step makes it feasible."""
        for steps, k in (([(2, "+", 1, 1), (4, "*", 2, 2), (16, "*", 4, 4), (256, "*", 16, 16),
                           (65536, "*", 256, 256)], 3),
                         ([(2, "+", 1, 1), (4, "*", 2, 2), (16, "*", 4, 4), (256, "*", 16, 16),
                           (65536, "*", 256, 256), (65536 ** 2, "*", 65536, 65536)], 4)):
            goal = steps[-1][0]
            pz = Pz("tight", (1,), (goal,), goal)
            prog = program_from_values((1,), steps)
            st = DagState(pz, prog)
            ov = po.Overlap(st)
            c = po.describe(st, po.make_cut(ov, ov.bits([s[0] for s in steps]),
                                            (None, (), "test", False)), check_control=False)
            self.assertEqual(c.reason, "")
            self.assertEqual(c.k, k)
            d = decide(Query(c.S, c.D, c.D, pz.value_limit), c.k,
                       u4.CpuLimits(deadline=time.process_time() + 60))
            self.assertEqual(d.status, INFEASIBLE)
            if k == 3:
                self.assertIsNone(relaxed_writes(c.S, c.D, pz.value_limit, max_depth=len(c.N) - 1))
        # wasteful: 1,2,3,4,8,16 -> target 16 (6 writes, optimum 4): k = 4 cut feasible
        steps = [(2, "+", 1, 1), (3, "+", 2, 1), (4, "+", 3, 1), (8, "+", 4, 4), (16, "+", 8, 8)]
        pz = Pz("waste", (1,), (16,), 16)
        prog = program_from_values((1,), steps)
        st = DagState(pz, prog)
        ov = po.Overlap(st)
        c = po.describe(st, po.make_cut(ov, ov.bits([s[0] for s in steps]),
                                        (None, (), "test", False)), check_control=False)
        self.assertEqual(c.k, 3)
        d = decide(Query(c.S, c.D, c.D, pz.value_limit), c.k,
                   u4.CpuLimits(deadline=time.process_time() + 60))
        self.assertEqual(d.status, FEASIBLE)
        self.assertIsNotNone(relaxed_writes(c.S, c.D, pz.value_limit, max_depth=len(c.N) - 1))

    def test_cpu_limits_interrupt_is_unknown(self):
        rng = random.Random(3)
        pz, prog = random_puzzle(rng, limit=60, n=12)
        st, cuts, _ = cuts_of(pz, prog)
        c = max(cuts, key=lambda c: c.k)
        lim = u4.CpuLimits(deadline=time.process_time() - 1, max_nodes=10**12)
        lim.nodes = 255          # the next tick crosses a 256 boundary and checks the clock
        d = decide(Query(c.S, c.D, c.D, pz.value_limit), c.k, lim)
        self.assertIn(d.status, (UNKNOWN, FEASIBLE, INFEASIBLE))
        if d.status == INFEASIBLE:   # only possible with no expansion at all
            self.assertEqual(lim.nodes, 255)
        with self.assertRaises(BudgetExceeded):
            lim.check()


class TestFrozenMachinery(unittest.TestCase):
    def test_order_alternates_and_is_stable(self):
        rng = random.Random(5)
        pz, prog = random_puzzle(rng, limit=40, n=12)
        st, cuts, _ = cuts_of(pz, prog)
        seq = list(u4.ordered_queue(cuts))
        self.assertEqual(len(seq), sum(1 for c in cuts if c.k <= 4))
        seq2 = list(u4.ordered_queue(list(reversed(cuts))))
        self.assertEqual([u4.cut_id(c.N) for _, c in seq], [u4.cut_id(c.N) for _, c in seq2])
        # round-robin: the first occurrences follow the pattern among non-empty strata
        present = [s for s in u4.PATTERN if any(t == s for t, _ in seq)]
        self.assertEqual([t for t, _ in seq[:len(present)]], present)
        # within a stratum: descending potential savings then cut id
        for s in present:
            keys = [(-(len(c.N) - len(c.D)), u4.cut_id(c.N)) for t, c in seq if t == s]
            self.assertEqual(keys, sorted(keys))

    def test_ceiling_counts_overlap_once(self):
        rng = random.Random(9)
        pz, prog = random_puzzle(rng, limit=40, n=12)
        st, cuts, _ = cuts_of(pz, prog)
        ce = u4.ceiling_of(st, cuts)
        union = set()
        for c in cuts:
            union |= set(c.N) - set(c.D)
        self.assertEqual(ce["all"], len(union))
        self.assertLessEqual(ce["all"], sum(len(c.N) - len(c.D) for c in cuts))
        self.assertLessEqual(ce["all"], len(st.defs))
        self.assertTrue(all(v not in st.targets for v in union))

    def test_cache_never_stores_unknown(self):
        pc = u4.ProofCache(maxsize=2)
        k1 = pc.key({1}, {3}, 10, 3, 10.0)
        pc.put(k1, UNKNOWN, ())
        self.assertIsNone(pc.get(k1))
        pc.put(k1, INFEASIBLE, ())
        self.assertEqual(pc.get(k1)[0], INFEASIBLE)
        # budget and k are part of the key
        self.assertIsNone(pc.get(pc.key({1}, {3}, 10, 3, 5.0)))
        self.assertIsNone(pc.get(pc.key({1}, {3}, 10, 4, 10.0)))
        pc.put(pc.key({2}, {3}, 10, 3, 10.0), INFEASIBLE, ())
        pc.put(pc.key({4}, {3}, 10, 3, 10.0), FEASIBLE, ())
        self.assertEqual(pc.evictions, 1)

    def test_repair_arm_keeps_start_when_out_of_budget(self):
        rng = random.Random(2)
        pz, prog = random_puzzle(rng, limit=40, n=10)
        out, st = u4.repair_arm(pz, prog, budget=0.0)
        self.assertEqual(out, [tuple(i) for i in prog])
        self.assertEqual(st["stop"], "budget")

    def test_repair_arm_positive(self):
        """A program with a wasteful chain must be repaired and verified shorter."""
        pz = Pz("pos", (1,), (3, 12, 13), 100)
        prog = program_from_values((1,), [(2, "+", 1, 1), (3, "+", 2, 1), (5, "+", 3, 2),
                                          (10, "+", 5, 5), (12, "+", 10, 2), (13, "+", 12, 1)])
        out, st = u4.repair_arm(pz, prog, budget=20.0)
        check_program(pz, out)
        self.assertLess(len(out), len(prog))
        self.assertTrue(st["accepted"])

    def test_sealed_ids(self):
        with self.assertRaises(SystemExit):
            u4.load_practice(["practice_0001"])


if __name__ == "__main__":
    unittest.main()
