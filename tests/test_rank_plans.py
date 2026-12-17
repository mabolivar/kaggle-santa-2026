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


class Online(unittest.TestCase):
    def test_candidates_matches_rows_and_base_argmin_is_anchor(self):
        import importlib.util, copy
        from pathlib import Path
        from santa import rank_manifest as rm
        from santa.io import load_puzzles
        root = Path(__file__).resolve().parents[1]
        data = root / "data" / "practice_puzzles.csv"
        if not data.exists():
            self.skipTest("no data")
        spec = importlib.util.spec_from_file_location("rank_plans_script", root / "scripts" / "rank_plans.py")
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        p = next(x for x in load_puzzles(data) if x.family == "shared")
        store, online = {}, {}

        def hook(dec):
            if dec.index == 1:
                store[1] = mod.capture(p.id, {1}, {})  # noqa (unused)
                online["c"] = rp.candidates(dec)
                online["state"] = rm.state_hash(dec.pool, dec.rem)
                online["anchor"] = rp.defs_of_anchor(dec) if hasattr(rp, "defs_of_anchor") else None
        snaps = {}
        pool, _, _ = rm.run_loop(p, K=128, nalt=1, hook=lambda d: (mod.capture(p.id, {1}, snaps)(d), hook(d))[1])
        acts, phi, base = online["c"]
        snap = snaps[1]
        self.assertEqual(snap["state"], online["state"])
        summ, rows = mod.label_state(p, snap, rp.lengths(p, pool), {"split": "train", "manifest": "t"}, 1)
        self.assertEqual(summ["phi"], phi)
        row_feats = {r["action"]: (r["features"], r["base"]) for r in rows if r["scope"] == "fixed_lists"}
        for a, f, b in zip(acts, phi, base):
            self.assertEqual(row_feats[rm.chash(a["defs"])], (f, b))
        # argmin(base) is the anchor plan: committing it reproduces the anchor program definition for definition
        i = min(range(len(base)), key=lambda k: base[k])
        full = lambda pl: [(v, *d) for v, d in sorted(pl.defs.items(), key=lambda kv: pl.pos[kv[0]])]
        forked = rm.continue_from(p, snap, forced=acts[i])
        self.assertEqual(full(forked), full(pool))
        self.assertTrue(all(len(f) == len(rp.FEATURE_NAMES) for f in phi))


if __name__ == "__main__":
    unittest.main()
