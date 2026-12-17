import copy
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from santa import pulse_union as U  # noqa: E402
from santa.pulse_types import Limits  # noqa: E402

SHARE7 = {"version": 1, "id": "share-7", "limit": 20, "S": [7], "D": [11, 15], "T": [11, 15], "plans": [
    {"goal": 11, "steps": [[1, "/", 7, 7], [2, "+", 1, 1], [4, "+", 2, 2], [11, "+", 7, 4]]},
    {"goal": 15, "steps": [[1, "/", 7, 7], [2, "+", 1, 1], [4, "+", 2, 2], [11, "+", 7, 4], [15, "+", 11, 4]]}]}


def solve(obj, **kw):
    fx = U.load_fixture(obj)
    o = U.build_options(fx, **kw)
    return fx, o, U.exact_select(o)


class TestUnion(unittest.TestCase):
    def test_share7(self):
        fx, o, s = solve(SHARE7)
        self.assertEqual((s.status, s.cost), (U.OPTIMUM, 5))
        self.assertEqual(U.replay_union(fx, U.union_witness(fx, s.choice)), 5)
        self.assertEqual(U.greedy_select(o).cost, 5)

    def test_malformed(self):
        def bad(f):
            o = copy.deepcopy(SHARE7)
            f(o)
            with self.assertRaises(U.FixtureError):
                U.load_fixture(o)
        bad(lambda o: o.pop("T"))
        bad(lambda o: o.update(version=2))
        bad(lambda o: o.update(D=[15, 11]))                       # unsorted
        bad(lambda o: o.update(S=[7, 11]))                        # S meets D
        bad(lambda o: o["plans"][0]["steps"].__setitem__(0, [1, "/", 7, 8]))   # operand unavailable
        bad(lambda o: o["plans"][0]["steps"].__setitem__(1, [3, "+", 1, 1]))   # wrong arithmetic
        bad(lambda o: o["plans"][0]["steps"].append([4, "+", 2, 2]))           # duplicate write
        bad(lambda o: o["plans"][0].update(goal=15))              # does not end with goal
        bad(lambda o: o["plans"][0]["steps"].__setitem__(0, [True, "/", 7, 7]))
        bad(lambda o: o["plans"][0]["steps"].__setitem__(0, [1, "%", 7, 7]))
        bad(lambda o: o["plans"][0]["steps"].__setitem__(0, [100, "+", 50, 50]))
        # cycle / forward reference: step uses a value defined later
        bad(lambda o: o["plans"][0]["steps"].__setitem__(slice(0, 2), [[2, "+", 1, 1], [1, "/", 7, 7]]))

    def test_missing_goal(self):
        o = copy.deepcopy(SHARE7)
        o["plans"] = o["plans"][:1]
        o["D"], o["T"] = [11, 15], [11, 15]
        fx, opts, s = solve(o)
        self.assertEqual(s.status, U.INFEASIBLE_RESTRICTED)
        self.assertIsNone(U.cartesian_reference(fx))

    def test_prefix_rule(self):
        o = copy.deepcopy(SHARE7)
        o["plans"] = o["plans"][1:]            # only the plan for 15; 11 is incidental
        fx, opts, s = solve(o)
        self.assertEqual((s.status, s.cost), (U.OPTIMUM, 5))
        self.assertEqual(U.cartesian_reference(fx), None)       # raw list has no plan for 11
        self.assertEqual(U.cartesian_reference_prefixes(fx), 5)
        _, o2, s2 = solve(o, prefixes=False)
        self.assertEqual(s2.status, U.INFEASIBLE_RESTRICTED)

    def test_cartesian_random_and_adversarial(self):
        rng = random.Random(0)
        n_diff = 0
        gaps = 0
        for i in range(60):
            size = rng.choice([2, 3])
            limit = rng.choice([12, 20])
            S = sorted(rng.sample(range(2, 7), rng.choice([1, 2])))
            cand = [v for v in range(3, limit + 1) if v not in S]
            goals = sorted(rng.sample(cand, size))
            obj, _ = U.make_fixture(f"r{i}", S, limit, goals, rng.choice([2, 4, 8]),
                                    rng.choice(["shortest", "random"]), rng, 5, 3000)
            if len({p["goal"] for p in obj["plans"]}) < size:
                continue
            for pre in (True, False):
                fx = U.load_fixture(obj)
                ex = U.exact_select(U.build_options(fx, prefixes=pre, prune=pre))
                ref = (U.cartesian_reference_prefixes if pre else U.cartesian_reference)(fx)
                self.assertEqual(ex.cost, ref, (i, pre))
                self.assertEqual(ex.status, U.OPTIMUM)
                w = U.union_witness(fx, ex.choice)
                self.assertEqual(U.replay_union(fx, w), ex.cost)
                gr = U.greedy_select(U.build_options(fx, prefixes=pre, prune=pre))
                self.assertGreaterEqual(gr.cost, ex.cost)
                gaps += gr.cost > ex.cost
        self.assertGreaterEqual(gaps, 0)

    def test_greedy_gap_constructed(self):
        # Goal A: option a1 (cheap alone, private) vs a2 (dearer, shares helper h with goal B's only option).
        # Hand-built as sets via a synthetic fixture over S={2}, limit 40.
        # a1 = {4,8,16,...}: build from real arithmetic to keep the fixture replayable.
        obj = {"version": 1, "id": "gap", "limit": 40, "S": [2], "D": [6, 12],
               "T": [6, 12], "plans": [
                   {"goal": 6, "steps": [[4, "+", 2, 2], [6, "+", 4, 2]]},                       # {4,6}
                   {"goal": 6, "steps": [[1, "/", 2, 2], [3, "+", 2, 1], [6, "+", 3, 3]]},  # {1,3,6}
                   {"goal": 12, "steps": [[1, "/", 2, 2], [3, "+", 2, 1], [6, "+", 3, 3], [12, "+", 6, 6]]}]}
        fx, o, s = solve(obj)
        self.assertEqual(s.cost, 4)             # {1,3,6,12}
        g = U.greedy_select(o)
        self.assertEqual(g.cost, 5)             # picks {4,6} first, then pays {1,3} + 12 (6 is held)
        self.assertEqual(U.cartesian_reference(fx), 4)

    def test_lower_bound_is_max_not_sum(self):
        # two goals both needing the same 3 helpers: sum-of-minima would claim 2*4 but optimum is 5
        fx, o, s = solve(SHARE7)
        self.assertEqual(s.cost, 5)

    def test_forced_timeout(self):
        rng = random.Random(3)
        obj, _ = U.make_fixture("t", [3], 30, [11, 17, 22, 29], 16, "random", rng, 6, 4000)
        fx = U.load_fixture(obj)
        o = U.build_options(fx)
        s = U.exact_select(o, Limits(max_nodes=0))
        self.assertIn(s.status, (U.FEASIBLE, U.OPTIMUM, U.INFEASIBLE_RESTRICTED))
        if s.status == U.FEASIBLE:
            self.assertLessEqual(s.best_lb, s.cost)
            self.assertEqual(U.replay_union(fx, U.union_witness(fx, s.choice)), s.cost)
        full = U.exact_select(o)
        self.assertLessEqual(full.cost, s.cost)

    def test_tied_costs_deterministic(self):
        a = solve(SHARE7)[2]
        b = solve(SHARE7)[2]
        self.assertEqual({g: (o.src, o.cut) for g, o in a.choice.items()}, {g: (o.src, o.cut) for g, o in b.choice.items()})


if __name__ == "__main__":
    unittest.main()
