import itertools
import random
import unittest

from santa import pulse_union as U
from santa import rank_plans as rp


def brute(fx_obj, t, keep):
    """Independent reference: Cartesian product of raw plans, goal t pinned to fixture plan `keep`."""
    lists = {}
    for j, p in enumerate(fx_obj["plans"]):
        if p["goal"] == t and j != keep and keep is not None:
            continue
        lists.setdefault(p["goal"], []).append(frozenset(s[0] for s in p["steps"]))
    gs = fx_obj["D"]
    return min(len(frozenset().union(*c)) for c in itertools.product(*[lists[g] for g in gs]))


def fixtures(n=14):
    rng = random.Random(7)
    out = []
    for i in range(n):
        S = sorted(rng.sample(range(2, 9), rng.choice([2, 3])))
        goals = sorted(rng.sample(range(9, 40), 3))
        obj, _ = U.make_fixture(f"r{i}", S, 60, goals, rng.choice([2, 4, 6]), rng.choice(["shortest", "random"]),
                                rng, 6, 3000)
        if all(any(p["goal"] == g for p in obj["plans"]) for g in goals):
            out.append(obj)
    return out


class Teacher(unittest.TestCase):
    def test_forced_equals_cartesian_and_min_equals_free(self):
        seen = 0
        for obj in fixtures():
            t = obj["D"][0]
            idxs = [j for j, p in enumerate(obj["plans"]) if p["goal"] == t]
            free = rp.solve_fixture(obj, obj["D"])
            self.assertEqual(free["status"], "optimal")
            self.assertEqual(free["cost"], brute(obj, t, None))
            costs = []
            for j in idxs:
                f = rp.pinned_solve(obj, obj["D"], t, j)
                self.assertEqual(f["status"], "optimal")
                self.assertEqual(f["cost"], brute(obj, t, j))
                self.assertEqual(len(f["witness"]), f["cost"])        # replayed inside solve_fixture too
                costs.append(f["cost"])
            self.assertEqual(min(costs), free["cost"])
            seen += 1
        self.assertGreaterEqual(seen, 8)

    def test_expensive_first_plan_enabling_sharing(self):
        # A=36: cheap plan {6,36} (2 writes) vs {9,4,36} (3 writes); B=13 only {9,4,13}.
        obj = {"version": 1, "id": "share", "limit": 100, "S": [2, 3], "D": [13, 36], "T": [13, 36], "plans": [
            {"goal": 13, "steps": [[9, "*", 3, 3], [4, "*", 2, 2], [13, "+", 9, 4]]},
            {"goal": 36, "steps": [[6, "*", 2, 3], [36, "*", 6, 6]]},
            {"goal": 36, "steps": [[9, "*", 3, 3], [4, "*", 2, 2], [36, "*", 9, 4]]}]}
        c0 = rp.pinned_solve(obj, obj["D"], 36, 1)
        c1 = rp.pinned_solve(obj, obj["D"], 36, 2)
        self.assertEqual((c0["cost"], c1["cost"]), (5, 4))              # immediate writes 2 < 3 but joint 5 > 4
        self.assertEqual(rp.solve_fixture(obj, obj["D"])["cost"], 4)

    def test_equal_value_recipes_and_ties(self):
        # same value set {4, 16} via different recipes for 16, plus equal-cost alternative
        obj = {"version": 1, "id": "eq", "limit": 100, "S": [2], "D": [16], "T": [16], "plans": [
            {"goal": 16, "steps": [[4, "*", 2, 2], [16, "*", 4, 4]]},
            {"goal": 16, "steps": [[4, "+", 2, 2], [16, "*", 4, 4]]},
            {"goal": 16, "steps": [[4, "*", 2, 2], [8, "*", 2, 4], [16, "+", 8, 8]]}]}
        a, b, c = (rp.pinned_solve(obj, obj["D"], 16, j) for j in range(3))
        self.assertEqual((a["cost"], b["cost"], c["cost"]), (2, 2, 3))
        self.assertTrue(all(x["status"] == "optimal" for x in (a, b, c)))

    def test_node_cap_gives_bounded_upper_bound_with_valid_lb(self):
        hit = 0
        for obj in fixtures(30):
            opt = rp.solve_fixture(obj, obj["D"])["cost"]
            capped = rp.solve_fixture(obj, obj["D"], node_cap=1)
            self.assertGreaterEqual(capped["cost"], opt)
            if capped["status"] == "bounded":
                hit += 1
                self.assertLessEqual(capped["lb"], opt)
                self.assertGreaterEqual(capped["cost"], capped["lb"])
                self.assertNotEqual(capped["status"], "optimal")
            else:
                self.assertEqual(capped["cost"], opt)
        self.assertGreater(hit, 0)

    def test_pin_before_pruning_keeps_dominated_plan(self):
        obj = {"version": 1, "id": "dom", "limit": 100, "S": [2], "D": [16], "T": [16], "plans": [
            {"goal": 16, "steps": [[4, "*", 2, 2], [16, "*", 4, 4]]},
            {"goal": 16, "steps": [[4, "*", 2, 2], [8, "*", 2, 4], [16, "+", 8, 8]]}]}
        self.assertEqual(rp.solve_fixture(obj, [16])["cost"], 2)
        self.assertEqual(rp.pinned_solve(obj, [16], 16, 1)["cost"], 3)       # dominated option survives pinning


if __name__ == "__main__":
    unittest.main()
