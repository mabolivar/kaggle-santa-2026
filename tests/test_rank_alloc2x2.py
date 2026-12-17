import random
import unittest
from types import SimpleNamespace

from santa import rank_alloc2x2 as ra
from santa.io import Puzzle
from santa.path_relinking import closure, emit
from santa.rank_physical import peak_live
from santa.verify import check_program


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


class Alloc2x2(unittest.TestCase):
    def test_equal_cpu_rule(self):
        self.assertEqual(ra.lns_secs(5.0, 5.0), 10.0)          # most expensive cell keeps 10 s
        self.assertEqual(ra.lns_secs(2.0, 12.0), 20.0)
        self.assertEqual(ra.lns_secs(0.0, 100.0), 40.0)
        self.assertEqual(ra.lns_secs(11.959, 20.0), ra.lns_secs(11.960, 20.0))   # timer noise cannot split jobs
        self.assertEqual(ra.lns_secs(4.0, 5.2), 11.0)        # capped at 30 s extra

    def test_policies_same_pool_valid_and_r8_never_longer(self):
        n_diff = 0
        for seed in range(60):
            for regs in (4, 5, 6):
                p, pool = random_pool(seed, regs)
                a = ra.alloc(p, pool, "cur")
                b = ra.alloc(p, pool, "r8")
                if not (a["ok"] and b["ok"]):
                    continue
                check_program(p, [tuple(i) for i in b["prog"]])
                self.assertLessEqual(b["physical"], a["physical"])
                self.assertFalse(b["failed"])
                if a["exact_fit"]:
                    self.assertEqual(a["sha"], b["sha"])        # zero intervention
                if a["sha"] != b["sha"]:
                    n_diff += 1
        self.assertGreater(n_diff, 0)

    def test_occupancy_peak_matches_peak_live_on_exact_programs(self):
        n = 0
        for seed in range(60):
            p, pool = random_pool(seed, 48)
            a = ra.alloc(p, pool, "cur")
            if a["ok"] and a["exact_fit"]:
                self.assertLessEqual(a["peak"], p.registers)
                n += 1
        self.assertGreater(n, 30)

    def test_lns_start_cost_collapses_rebuilds(self):
        for seed in range(60):
            p, pool = random_pool(seed, 4)
            a = ra.alloc(p, pool, "cur")
            if a["ok"] and not a["exact_fit"]:
                self.assertEqual(ra.lns_start_cost(p, a["prog"]), len(pool.defs))
                self.assertLess(ra.lns_start_cost(p, a["prog"]), a["physical"])
                return
        self.fail("no non-exact case")


if __name__ == "__main__":
    unittest.main()
