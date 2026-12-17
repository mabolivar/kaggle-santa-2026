"""Tests for santa.pulse_overlap (parallel plan U4): cut semantics, edge cases, fixture v1 and an
independent brute-force reference for the repair decision on tiny programs."""
import random
import sys
import unittest
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pulse_reference import calc, relaxed_writes  # noqa: E402
from santa import pulse_overlap as po  # noqa: E402
from santa.pulse_dag import DagState  # noqa: E402
from santa.pulse_types import Limits  # noqa: E402
from santa.verify import check_program  # noqa: E402


@dataclass(frozen=True)
class Pz:
    id: str
    starting_values: tuple
    targets: tuple
    value_limit: int
    registers: int = 48


def program_from_values(starts, steps, nreg=48):
    """steps: [(result, op, a, b)] value-level; naive allocation, every value kept."""
    where = {v: i for i, v in enumerate(starts)}
    nxt = len(starts)
    prog = []
    for z, op, a, b in steps:
        assert calc(op, a, b) == z, (z, op, a, b)
        prog.append((op, where[a], where[b], nxt))
        where[z] = nxt
        nxt += 1
    assert nxt <= nreg
    return prog


def cut_of(st, vals, meta=(None, (), "test", False)):
    ov = po.Overlap(st)
    return po.describe(st, po.make_cut(ov, ov.bits(vals), meta))


# A DAG with a shared helper (4) that has an external consumer (5 = 4 + 1, target).
#   2 = 1+1, 4 = 2+2, 8 = 4+4 (T), 12 = 8+4 (T), 5 = 4+1 (T)
SHARED = dict(starts=(1,), targets=(8, 12, 5), limit=100,
              steps=[(2, "+", 1, 1), (4, "+", 2, 2), (8, "+", 4, 4), (12, "+", 8, 4), (5, "+", 4, 1)])


def shared_state():
    pz = Pz("shared", SHARED["starts"], SHARED["targets"], SHARED["limit"])
    prog = program_from_values(SHARED["starts"], SHARED["steps"])
    check_program(pz, prog)
    return pz, prog, DagState(pz, prog)


class TestCutSemantics(unittest.TestCase):
    def test_external_consumer_keeps_obligation(self):
        _, _, st = shared_state()
        c = cut_of(st, {4, 8, 12})
        self.assertEqual(c.reason, "")
        self.assertIn(4, c.D)                      # 5 = 4 + 1 stays outside
        self.assertNotIn(5, c.S)                   # descendant of N never in the pool
        self.assertEqual(c.S, frozenset({1, 2}))
        self.assertEqual(c.k, 3 - 1 - 3)           # D = {4, 8, 12}

    def test_targets_used_as_helpers(self):
        _, _, st = shared_state()
        c = cut_of(st, {8, 12})
        self.assertEqual(c.D, frozenset({8, 12}))  # 8 is a target and a helper of 12
        self.assertEqual(c.k, -1)

    def test_descendant_leak_is_rejected_and_convexified(self):
        # chain 2 -> 3 -> 6 with the middle value outside the cut
        pz = Pz("leak", (1,), (6,), 100)
        prog = program_from_values((1,), [(2, "+", 1, 1), (3, "+", 2, 1), (6, "+", 3, 3)])
        st = DagState(pz, prog)
        c = cut_of(st, {2, 6})                     # 3 is a descendant of 2 and an ancestor of 6
        self.assertNotIn(3, c.S)
        self.assertEqual(c.reason, "plan_not_self_contained")
        ov = po.Overlap(st)
        self.assertEqual(set(ov.vals(ov.convex(ov.bits({2, 6}), 12))), {2, 3, 6})

    def test_S_executable_and_plans_self_contained(self):
        _, _, st = shared_state()
        ov = po.Overlap(st)
        n = 0
        for N, meta in po.generate(st, ov):
            c = po.describe(st, po.make_cut(ov, N, meta))
            self.assertEqual(c.reason, "", c.N)
            self.assertFalse(c.D & c.S)
            for p in c.plans:
                po.replay_steps(c.S, p["steps"], st.puzzle.value_limit)
                self.assertEqual(p["steps"][-1][0], p["goal"])
            n += 1
        self.assertGreater(n, 0)

    def test_shared_anchor_cut_generated(self):
        _, _, st = shared_state()
        ov = po.Overlap(st)
        cuts = [po.describe(st, po.make_cut(ov, N, m)) for N, m in po.generate(st, ov)]
        # some cut removes the shared helper 4 while its consumer stays outside
        self.assertTrue(any(4 in c.N and 4 in c.D and not ({5} <= c.N) for c in cuts))

    def test_k_from_bitmask_matches_sets(self):
        rng = random.Random(3)
        for _ in range(30):
            pz, prog = random_puzzle(rng)
            st = DagState(pz, prog)
            ov = po.Overlap(st)
            for N, meta in po.generate(st, ov):
                c = po.describe(st, po.make_cut(ov, N, meta), check_control=False)
                k, Dm = ov.k_of(N)
                self.assertEqual(k, c.k)
                self.assertEqual(set(ov.vals(Dm)), set(c.D))

    def test_private_cone_shape(self):
        _, _, st = shared_state()
        self.assertTrue(po.private_cone_shaped(st, frozenset(st.neighbourhood({12}, 12)), 12))
        # the control may seed a shared node: {4, 8, 12} as seeds reach {2, 4, 8, 12}
        self.assertTrue(po.private_cone_shaped(st, frozenset({2, 4, 8, 12}), 12))
        # four targets in a chain need four seeds: outside the control's family
        pz = Pz("chain", (1,), (2, 3, 4, 5), 100)
        prog = program_from_values((1,), [(2, "+", 1, 1), (3, "+", 2, 1), (4, "+", 3, 1),
                                          (5, "+", 4, 1)])
        st2 = DagState(pz, prog)
        self.assertFalse(po.private_cone_shaped(st2, frozenset({2, 3, 4, 5}), 12))


class TestControlShapeAgainstSampler(unittest.TestCase):
    def test_every_sampled_control_neighbourhood_is_control_shaped(self):
        """Record the N sets pulse_dag.improve passes to try_neighbourhood; each must classify
        as control-shaped (no false 'differs from control')."""
        from santa import pulse_dag
        orig = pulse_dag.try_neighbourhood
        seen = []

        def wrap(st, N, lim, *a, **k):
            seen.append((st, frozenset(N)))
            return orig(st, N, lim, *a, **k)

        pulse_dag.try_neighbourhood = wrap
        try:
            rng = random.Random(11)
            total = 0
            for _ in range(15):
                pz, prog = random_puzzle(rng, limit=200, n=14, starts=(1, 2, 3))
                for cap in (4, 12):
                    seen.clear()
                    pulse_dag.improve(pz, prog, 0.05, seed=0, cap=cap, stats={})
                    for st, N in seen:
                        self.assertTrue(po.private_cone_shaped(st, N, cap), sorted(N))
                    total += len(seen)
            self.assertGreater(total, 50)
        finally:
            pulse_dag.try_neighbourhood = orig


def random_puzzle(rng, limit=40, n=8, starts=(1, 2)):
    """Random straight-line value program; targets = 2-3 written values."""
    have = list(starts)
    steps = []
    seen = set(starts)
    while len(steps) < n:
        a, b = rng.choice(have), rng.choice(have)
        op = rng.choice("+-*/")
        z = calc(op, a, b)
        if z is None or z > limit or z in seen:
            continue
        steps.append((z, op, a, b))
        have.append(z)
        seen.add(z)
    vals = [s[0] for s in steps]
    targets = tuple(rng.sample(vals[len(vals) // 2:], min(3, len(vals) - len(vals) // 2)))
    pz = Pz("rnd", starts, targets, limit)
    prog = program_from_values(starts, steps)
    check_program(pz, prog)
    return pz, prog


class TestRepair(unittest.TestCase):
    def test_no_op_on_optimal(self):
        pz = Pz("opt", (1,), (2,), 10)
        prog = [("+", 0, 0, 1)]
        f = po.new_funnel()
        out = po.improve(pz, prog, 0.5, funnel=f)
        self.assertEqual(out, prog)
        self.assertEqual(f["accepted"], 0)

    def test_positive_repair_verified(self):
        # wasteful: 2,3,5,10,12,13 (6 writes); 2,3,6,12,13 suffices (5). The repairing cut
        # {3,5,10,12,13} (anchor 2 excluded, D = {3,12,13}, k = 1) is a shared-boundary cut.
        pz = Pz("pos", (1,), (3, 12, 13), 100)
        prog = program_from_values((1,), [(2, "+", 1, 1), (3, "+", 2, 1), (5, "+", 3, 2),
                                          (10, "+", 5, 5), (12, "+", 10, 2), (13, "+", 12, 1)])
        f = po.new_funnel()
        out = po.improve(pz, prog, 2.0, funnel=f)
        check_program(pz, out)
        self.assertLess(len(out), len(prog))
        self.assertGreater(f["accepted"], 0)

    def test_forced_timeout_never_proves(self):
        """With a zero node allowance a search that needs expansions is unknown; any infeasible
        answer must come from a complete zero-expansion decision and agree with brute force."""
        pz = Pz("pos", (1,), (3, 12, 13), 100)
        prog = program_from_values((1,), [(2, "+", 1, 1), (3, "+", 2, 1), (5, "+", 3, 2),
                                          (10, "+", 5, 5), (12, "+", 10, 2), (13, "+", 12, 1)])
        st = DagState(pz, prog)
        ov = po.Overlap(st)
        unknown = 0
        for N, meta in po.generate(st, ov):
            c = po.describe(st, po.make_cut(ov, N, meta))
            if c.reason or not 0 <= c.k <= 2:
                continue
            f = po.new_funnel()
            ev = []
            try:
                out = po.try_cut(st, c, Limits(max_nodes=0), f, events=ev)
            except po.BudgetExceeded:
                out = None
            self.assertIsNone(out)
            unknown += f["unknown"]
            if f["infeasible"]:
                ref = relaxed_writes(c.S, c.D, pz.value_limit, max_depth=len(c.N))
                self.assertTrue(ref is None or ref > len(c.N) - 1)
        self.assertGreater(unknown, 0)
        f = po.new_funnel()
        out = po.improve(pz, prog, 2.0, funnel=f, max_nodes=0)
        self.assertEqual(out, [tuple(x) for x in prog])
        self.assertEqual(f["accepted"], 0)

    def test_register_pressure_keeps_incumbent(self):
        # allocation failure is simulated (squeeze -> None) and a real tight register file
        pz = Pz("pos", (1,), (3, 12, 13), 100)
        prog = program_from_values((1,), [(2, "+", 1, 1), (3, "+", 2, 1), (5, "+", 3, 2),
                                          (10, "+", 5, 5), (12, "+", 10, 2), (13, "+", 12, 1)])
        orig = po.squeeze
        po.squeeze = lambda *a, **k: None
        try:
            f = po.new_funnel()
            out = po.improve(pz, prog, 1.0, funnel=f)
        finally:
            po.squeeze = orig
        self.assertEqual(out, [tuple(x) for x in prog])
        self.assertGreater(f["alloc_fail"], 0)
        self.assertEqual(f["accepted"], 0)
        # 3 registers: whatever happens, the output is valid and never longer
        tight = Pz("tight", (1,), (12, 13), 100, registers=3)
        tprog = [("+", 0, 0, 1), ("+", 1, 0, 2), ("+", 2, 1, 2), ("+", 2, 2, 2),
                 ("+", 2, 1, 2), ("+", 2, 0, 0)]   # 2,3,5,10,12,13
        check_program(tight, tprog)
        out = po.improve(tight, tprog, 1.0)
        check_program(tight, out)
        self.assertLessEqual(len(out), len(tprog))

    def test_independent_reference_on_tiny_cuts(self):
        """decide-based repair decision == brute-force minimum writes (pulse_reference) on every
        valid cut with 0 <= k <= 2 of random tiny programs."""
        rng = random.Random(7)
        checked = feas = 0
        for _ in range(25):
            pz, prog = random_puzzle(rng, limit=30, n=7)
            st = DagState(pz, prog)
            ov = po.Overlap(st)
            for N, meta in po.generate(st, ov):
                c = po.describe(st, po.make_cut(ov, N, meta), check_control=False)
                if c.reason or not 0 <= c.k <= 2:
                    continue
                f = po.new_funnel()
                ev = []
                po.try_cut(st, c, Limits(), f, k2_seconds=30, events=ev)
                ref = relaxed_writes(c.S, c.D, pz.value_limit, max_depth=len(c.N))
                ref_feasible = ref is not None and ref <= len(c.N) - 1
                self.assertEqual(ev[0]["status"] == "feasible", ref_feasible, (c.N, c.S, c.D, ref))
                self.assertIn(ev[0]["status"], ("feasible", "infeasible"))
                checked += 1
                feas += ref_feasible
        self.assertGreater(checked, 20)
        self.assertGreater(feas, 0)
        self.assertGreater(checked - feas, 0)


class TestFixture(unittest.TestCase):
    EX = {"version": 1, "id": "share-7", "limit": 20, "S": [7], "D": [11, 15], "T": [11, 15],
          "plans": [{"goal": 11, "steps": [[1, "/", 7, 7], [2, "+", 1, 1], [4, "+", 2, 2],
                                            [11, "+", 7, 4]]},
                    {"goal": 15, "steps": [[1, "/", 7, 7], [2, "+", 1, 1], [4, "+", 2, 2],
                                            [11, "+", 7, 4], [15, "+", 11, 4]]}]}

    def test_embedded_example_valid(self):
        po.validate_record(self.EX)

    def test_conversion_round_trip(self):
        s = [11, "+", 7, 4]
        r = po.step_to_recipe(s)
        self.assertEqual(tuple(r), ("+", 7, 4, 11))
        self.assertEqual(po.recipe_to_step(r), s)

    def test_rejections(self):
        import copy
        bad = copy.deepcopy(self.EX)
        bad["S"] = [7, 11]
        self.assertRaises(ValueError, po.validate_record, bad)          # D meets S
        bad = copy.deepcopy(self.EX)
        bad["plans"][0]["steps"].append([2, "+", 1, 1])
        self.assertRaises(ValueError, po.validate_record, bad)          # does not end w/ goal
        bad = copy.deepcopy(self.EX)
        bad["plans"][0]["steps"].insert(3, [2, "+", 1, 1])
        self.assertRaises(ValueError, po.validate_record, bad)          # duplicate write
        bad = copy.deepcopy(self.EX)
        bad["D"] = [15, 11]
        self.assertRaises(ValueError, po.validate_record, bad)          # unsorted
        bad = copy.deepcopy(self.EX)
        bad["plans"][0]["steps"][0] = [1, "/", 7, 2]
        self.assertRaises(ValueError, po.validate_record, bad)          # inexact

    def test_export_records_validate(self):
        pz, prog, st = shared_state()
        ov = po.Overlap(st)
        cuts = [po.describe(st, po.make_cut(ov, N, m)) for N, m in po.generate(st, ov)]
        recs = po.fixture_records(pz, st, cuts)
        for rec, meta in recs:
            po.validate_record(rec)
            self.assertEqual(rec["id"], meta["id"])
            self.assertTrue(set(meta["removed_targets"]) <= set(rec["D"]))


if __name__ == "__main__":
    unittest.main()
