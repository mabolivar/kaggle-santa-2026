import random
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from santa import pilot3_retry as pr
from santa import rank_alloc2x2 as ra
from santa.io import Puzzle
from santa.path_relinking import closure
from santa.verify import check_program

ROOT = Path(__file__).resolve().parents[1]


def puzzle(starts, targets, regs):
    return Puzzle(id="t", starting_values=tuple(starts), targets=tuple(targets), value_limit=10**12, registers=regs)


def random_pool(seed, regs):
    rng = random.Random(seed)
    vals, defs = [1, 2, 3], {}
    for _ in range(rng.randint(10, 40)):
        a, b = rng.choice(vals), rng.choice(vals)
        v = a + b
        if v in defs or v in (1, 2, 3):
            continue
        defs[v] = ("+", a, b)
        vals.append(v)
    targets = tuple(rng.sample(sorted(defs), min(len(defs), 5)))
    p = puzzle((1, 2, 3), targets, regs)
    need = closure(defs, list(targets), {1, 2, 3})
    return p, SimpleNamespace(defs={v: defs[v] for v in need}, pos={v: i for i, v in enumerate(need)})


def fake_arms(pre, shas=("a", "n", "r")):
    return {a: dict(prog=[("+", 0, 1, 2)], sha=s, pre=pre[a], alloc_ok=True) for a, s in zip("ANR", shas)}


class Pilot3Retry(unittest.TestCase):
    def test_equal_secs_matched_total_cpu(self):
        e = pr.equal_secs({"A": 20.0, "N": 12.0, "R": 13.0})
        self.assertEqual(e, {"A": 10.0, "N": 18.0, "R": 17.0})              # budget = max pre + 10; arm = budget - own pre
        self.assertEqual(pr.equal_secs({"A": 5.0, "N": 5.0, "R": 5.0}), {"A": 10.0, "N": 10.0, "R": 10.0})
        self.assertEqual(pr.equal_secs({"A": 20.0, "N": 11.99, "R": 11.98}), pr.equal_secs({"A": 20.0, "N": 11.98, "R": 11.99}))

    def test_exact_fit_all_arms_identical_no_retry(self):
        # exact fit: squeeze == R8 program, A does not retry; one shared job per kind when budgets coincide
        for seed in range(40):
            p, pool = random_pool(seed, 8)
            a, b = ra.alloc(p, pool, "cur"), ra.alloc(p, pool, "r8")
            if a["ok"] and a["exact_fit"]:
                self.assertEqual(a["sha"], b["sha"])
                return
        self.fail("no exact-fit instance generated")

    def test_forced_rebuild_and_never_retry_arms_keep_128_program(self):
        n = 0
        for seed in range(80):
            p, pool = random_pool(seed, 4)
            a = ra.alloc(p, pool, "cur")
            if a["ok"] and a["exact_fit"] is not True:
                n += 1
                self.assertGreater(a["rebuilds"], 0)
                check_program(p, [tuple(i) for i in a["prog"]])             # a rebuild program is still legal
                b = ra.alloc(p, pool, "r8")
                self.assertLessEqual(b["physical"], a["physical"])
        self.assertGreater(n, 0)

    def test_rejected_retry_a_equals_n(self):
        # retry-worse (96 longer): select keeps the 128 program, so A and N enter LNS with the same hash
        from santa.rank_pipeline import select
        r128 = dict(ok=True, exact_fit=False, prog=[1], sha="s128", physical=10)
        r96 = dict(ok=True, exact_fit=True, prog=[2], sha="s96", physical=12)
        s = select(r128, r96)
        self.assertEqual((s["chosen"], s["retry_outcome"], s["sha"]), ("128", "retry-worse", "s128"))
        jobs = pr.derive_jobs(fake_arms({"A": 20.0, "N": 12.0, "R": 12.0}, ("s128", "s128", "rr")))
        ident = [k for k, j in jobs["jobs"].items() if ("A", "ident") in j["users"] and ("N", "ident") in j["users"]]
        self.assertEqual(len(ident), 2)                                      # one shared ident job per seed
        equal_A = [j for j in jobs["jobs"].values() if ("A", "equal") in j["users"]]
        self.assertTrue(all(("N", "equal") not in j["users"] for j in equal_A))   # different budgets: same input, separate runs

    def test_replacement_retry_changes_input(self):
        self.assertEqual(pr.input_class("x", "x", "d", "d"), "unchanged")
        self.assertEqual(pr.input_class("x", "y", "d", "d"), "reordering")
        self.assertEqual(pr.input_class("x", "y", "d", "e"), "replacement")

    def test_failed_allocation_arm_has_no_jobs(self):
        arms = fake_arms({"A": 5.0, "N": 5.0, "R": 5.0})
        arms["R"]["prog"] = None
        arms["R"]["alloc_ok"] = False
        d = pr.derive_jobs(arms)
        self.assertTrue(all(u[0] != "R" for j in d["jobs"].values() for u in j["users"]))
        self.assertNotIn("R", d["equal_secs"])

    def test_cache_key_covers_every_field(self):
        base = pr.cache_key("p", "sha", 10.0, 0, "bh")
        for variant in (pr.cache_key("q", "sha", 10.0, 0, "bh"), pr.cache_key("p", "shb", 10.0, 0, "bh"), pr.cache_key("p", "sha", 10.5, 0, "bh"),
                        pr.cache_key("p", "sha", 10.0, 1, "bh"), pr.cache_key("p", "sha", 10.0, 0, "other"),
                        pr.cache_key("p", "sha", 10.0, 0, "bh", "other-config")):
            self.assertNotEqual(base, variant)

    def test_stale_cache_and_different_budget_miss(self):
        row = dict(id="p", sha="s", secs=10.0, seed=0, verified=True, hash_ok=True, lns_errors=0, retained=5)
        cache = {pr.row_key(row, "old"): row}
        jobs = {("s", 10.0, 0): dict(sha="s", secs=10.0, seed=0, prog=[1], users=[]), ("s", 12.5, 0): dict(sha="s", secs=12.5, seed=0, prog=[1], users=[])}
        cached, todo = pr.split_jobs("p", jobs, cache, "old")
        self.assertEqual((len(cached), len(todo)), (1, 1))                    # same program, different seconds -> measured
        cached, todo = pr.split_jobs("p", jobs, cache, "new-behaviour")       # stale: solver behaviour changed
        self.assertEqual((len(cached), len(todo)), (0, 2))
        cached, todo = pr.split_jobs("other", jobs, cache, "old")
        self.assertEqual(len(cached), 0)

    def test_unclean_rows_are_not_reusable(self):
        base = dict(verified=True, hash_ok=True, lns_errors=0, retained=3)
        self.assertTrue(pr.reusable(base))
        for k, v in (("verified", False), ("hash_ok", False), ("lns_errors", 1)):
            self.assertFalse(pr.reusable({**base, k: v}))

    def test_behavior_id_matches_pilot2_base_and_detects_edits(self):
        self.assertEqual(pr.behavior_id(ROOT), pr.behavior_id(ROOT, "a80daa0"))
        with mock.patch.object(Path, "read_bytes", return_value=b"changed"):
            self.assertNotEqual(pr.behavior_id(ROOT), pr.behavior_id(ROOT, "a80daa0"))

    def test_advance_rule_literal(self):
        win = dict(n=14, sum=-5.0, W=3, T=9, L=2, drop_largest_win=-1.0)
        self.assertTrue(pr.advance(win, 0)["advance"])
        self.assertFalse(pr.advance(win, 1)["advance"])
        self.assertFalse(pr.advance({**win, "drop_largest_win": 0.5}, 0)["advance"])
        self.assertFalse(pr.advance({**win, "W": 2}, 0)["advance"])


if __name__ == "__main__":
    unittest.main()
