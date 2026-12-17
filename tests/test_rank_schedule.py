import itertools
import random
import unittest
from unittest import mock

from santa import rank_schedule as rs
from santa.io import Puzzle
from santa.path_relinking import closure, emit
from santa.rank_physical import peak_live
from santa.verify import check_program
from santa.virtual_registers import squeeze


def puzzle(starts, targets, regs=48):
    return Puzzle(id="t", starting_values=tuple(starts), targets=tuple(targets), value_limit=10**12, registers=regs)


def lifted(p, defs):
    starts = set(p.starting_values)
    need = closure(defs, [t for t in p.targets if t not in starts], starts)
    return {v: defs[v] for v in need}, {v: i for i, v in enumerate(need)}


class Scheduling(unittest.TestCase):
    def test_repeated_operand_and_last_use_overwrite(self):
        # 2 = 1+1 ; 4 = 2*2 (repeated operand); 16 = 4*4 ; 17 = 16+1. Needs only 2 registers when
        # the destination reuses a just-freed operand register.
        defs = {2: ("+", 1, 1), 4: ("*", 2, 2), 16: ("*", 4, 4), 17: ("+", 16, 1)}
        p = puzzle((1,), (17,), regs=2)
        nd, pos = lifted(p, defs)
        order = rs.list_schedule(p, nd, pos)
        self.assertEqual(order, [2, 4, 16, 17])
        self.assertEqual(peak_live(p, nd, order), 2)
        prog = emit(p, nd, order)
        check_program(p, prog)
        self.assertEqual(len(prog), 4)
        self.assertEqual(rs.dfs_schedule(p, nd, pos), order)

    def test_target_consumed_later(self):
        # 2 and 4 are targets and also operands of later values
        defs = {2: ("+", 1, 1), 4: ("+", 2, 2), 6: ("+", 4, 2), 10: ("+", 6, 4)}
        p = puzzle((1,), (2, 4, 10), regs=3)
        nd, pos = lifted(p, defs)
        for o in (rs.list_schedule(p, nd, pos), rs.dfs_schedule(p, nd, pos)):
            self.assertEqual(sorted(o), sorted(nd))
            self.assertLessEqual(peak_live(p, nd, o), 3)
            check_program(p, emit(p, nd, o))

    def test_orders_are_topological_and_complete(self):
        rng = random.Random(1)
        for trial in range(60):
            vals = [1, 2]
            defs = {}
            for _ in range(rng.randint(5, 40)):
                a, b = rng.choice(vals), rng.choice(vals)
                v = a + b
                if v in defs or v in (1, 2):
                    continue
                defs[v] = ("+", a, b)
                vals.append(v)
            # a+b values may collide with values already present; keep only consistent defs
            defs = {v: d for v, d in defs.items() if v == d[1] + d[2]}
            if not defs:
                continue
            targets = tuple(rng.sample(sorted(defs), min(len(defs), 3)))
            p = puzzle((1, 2), targets, regs=48)
            starts = {1, 2}
            need = closure(defs, [t for t in targets if t not in starts], starts)
            if need is None:
                continue
            nd = {v: defs[v] for v in need}
            pos = {v: i for i, v in enumerate(need)}
            for name, o, pk in rs.pressure_orders(p, nd, pos, restarts=5):
                seen = set(starts)
                for v in o:
                    self.assertIn(nd[v][1], seen, name)
                    self.assertIn(nd[v][2], seen, name)
                    seen.add(v)
                self.assertEqual(sorted(o), sorted(nd))
                self.assertEqual(pk, peak_live(p, nd, o))

    def test_never_longer_than_squeeze_and_identical_when_exact(self):
        rng = random.Random(7)
        n_exact = n_fit_better = n_fallback = 0
        for trial in range(120):
            vals = [1, 2, 3]
            defs = {}
            for _ in range(rng.randint(8, 40)):
                a, b = rng.choice(vals), rng.choice(vals)
                v = a + b
                if v in defs or v in (1, 2, 3):
                    continue
                defs[v] = ("+", a, b)
                vals.append(v)
            if len(defs) < 4:
                continue
            targets = tuple(rng.sample(sorted(defs), min(len(defs), rng.randint(1, 6))))
            for regs in (4, 5, 6, 8):
                p = puzzle((1, 2, 3), targets, regs=regs)
                starts = {1, 2, 3}
                need = closure(defs, [t for t in targets if t not in starts], starts)
                nd = {v: defs[v] for v in need}
                pos = {v: i for i, v in enumerate(need)}
                a = squeeze(p, nd, pos)
                info = {}
                b = rs.schedule_squeeze(p, nd, pos, info)
                if a is None:
                    continue
                check_program(p, b)
                self.assertLessEqual(len(b), len(a))
                if info["base_exact"]:
                    self.assertEqual(b, a)          # zero intervention
                    n_exact += 1
                elif info["new_exact"]:
                    self.assertEqual(len(b), len(nd))
                    n_fit_better += 1
                else:
                    n_fallback += 1
        self.assertGreater(n_exact, 20)
        self.assertGreater(n_fit_better, 0, "the pressure-order path was never exercised")
        self.assertGreater(n_fallback, 0, "the fallback path was never exercised")

    def fan_dag(self, m):
        """m chain values each consumed twice (a forward and a reverse reducer chain): about m live at once."""
        defs, hs, prev = {}, [], 1
        for i in range(m):
            h = 10 + i
            defs[h] = ("+", prev, 1)
            hs.append(h)
            prev = h
        acc = hs[0]
        for i, h in enumerate(hs[1:], 1):
            defs[1000 + i] = ("+", acc, h)
            acc = 1000 + i
        acc2 = hs[-1]
        for i, h in enumerate(reversed(hs[:-1]), 1):
            defs[5000 + i] = ("+", acc2, h)
            acc2 = 5000 + i
        return defs, (acc, acc2)

    def test_occupancy_47_48_49(self):
        """DAGs whose best order needs exactly 47, 48 and 49 slots: fit iff 48 >= need (symbolic DAG)."""
        seen = {}
        for m in range(40, 52):
            defs, targets = self.fan_dag(m)
            p = puzzle((1,), targets, regs=48)
            pos = {v: i for i, v in enumerate(defs)}
            best = rs.pressure_orders(p, defs, pos, restarts=10)[0]
            seen.setdefault(best[2], (m, best))
        self.assertTrue({47, 48, 49} <= set(seen), sorted(seen))
        for need in (47, 48, 49):
            m, (name, order, pk) = seen[need]
            defs, targets = self.fan_dag(m)
            for regs in (47, 48, 49):
                p = puzzle((1,), targets, regs=regs)
                self.assertEqual(emit(p, defs, order) is not None, regs >= need, (need, regs))
            self.assertLessEqual(rs.peak_lower_bound(puzzle((1,), targets), defs), need)

    def test_lower_bound_is_sound(self):
        """No topological order beats the bound (exhaustive on small DAGs)."""
        rng = random.Random(3)
        checked = 0
        for trial in range(80):
            vals = [1, 2]
            defs = {}
            for _ in range(rng.randint(3, 7)):
                a, b = rng.choice(vals), rng.choice(vals)
                v = a + b
                if v in defs or v in (1, 2):
                    continue
                defs[v] = ("+", a, b)
                vals.append(v)
            if len(defs) < 3:
                continue
            targets = tuple(rng.sample(sorted(defs), min(len(defs), 2)))
            p = puzzle((1, 2), targets, regs=48)
            need = closure(defs, list(targets), {1, 2})
            nd = {v: defs[v] for v in need}
            lb = rs.peak_lower_bound(p, nd)
            best = 99
            for perm in itertools.permutations(nd):
                seen = {1, 2}
                ok = True
                for v in perm:
                    if nd[v][1] not in seen or nd[v][2] not in seen:
                        ok = False
                        break
                    seen.add(v)
                if ok:
                    best = min(best, peak_live(p, nd, list(perm)))
            self.assertLessEqual(lb, best)
            self.assertLessEqual(best, rs.pressure_orders(p, nd, {v: i for i, v in enumerate(need)}, 5)[0][2])
            checked += 1
        self.assertGreater(checked, 20)


class Guards(unittest.TestCase):
    """pressure_orders / schedule_squeeze must not raise on incomplete or empty candidate lists or a failed
    emission/replay (spec guard); the verified squeeze baseline is kept and flagged."""

    def stressed(self):
        rng = random.Random(7)
        for trial in range(400):
            vals = [1, 2, 3]
            defs = {}
            for _ in range(rng.randint(8, 40)):
                a, b = rng.choice(vals), rng.choice(vals)
                v = a + b
                if v in defs or v in (1, 2, 3):
                    continue
                defs[v] = ("+", a, b)
                vals.append(v)
            if len(defs) < 4:
                continue
            targets = tuple(rng.sample(sorted(defs), min(len(defs), rng.randint(1, 6))))
            for regs in (4, 5, 6):
                p = puzzle((1, 2, 3), targets, regs=regs)
                need = closure(defs, [t for t in targets if t not in {1, 2, 3}], {1, 2, 3})
                nd = {v: defs[v] for v in need}
                pos = {v: i for i, v in enumerate(need)}
                info = {}
                base = squeeze(p, nd, pos)
                new = rs.schedule_squeeze(p, nd, pos, info)
                if base is not None and not info["base_exact"] and info["new_exact"]:
                    return p, nd, pos, base
        self.fail("no stressed DAG found")

    def test_empty_dag(self):
        p = puzzle((1,), (1,), regs=4)
        self.assertEqual(rs.pressure_orders(p, {}, {}, restarts=3, stop_peak=4) is not None, True)
        rs.pressure_orders(p, {}, {}, restarts=3)

    def test_incomplete_orders_dropped_and_empty_list(self):
        p, nd, pos, base = self.stressed()
        short = lambda *a, **k: list(nd)[:-1]
        with mock.patch.object(rs, "list_schedule", short), mock.patch.object(rs, "dfs_schedule", short):
            self.assertEqual(rs.pressure_orders(p, nd, pos, restarts=4), [])
            self.assertEqual(rs.pressure_orders(p, nd, pos, restarts=4, stop_peak=p.registers), [])
            info = {}
            out = rs.schedule_squeeze(p, nd, pos, info)
        self.assertTrue(info["failed"])
        self.assertEqual(out, base)
        self.assertEqual(info["new_len"], len(base))
        self.assertFalse(info["new_exact"])

    def test_empty_order_lists(self):
        p, nd, pos, base = self.stressed()
        with mock.patch.object(rs, "list_schedule", lambda *a, **k: []), \
                mock.patch.object(rs, "dfs_schedule", lambda *a, **k: []):
            self.assertEqual(rs.pressure_orders(p, nd, pos, restarts=2), [])
            info = {}
            self.assertEqual(rs.schedule_squeeze(p, nd, pos, info), base)
        self.assertTrue(info["failed"])

    def test_failed_emission_and_replay_keep_baseline(self):
        p, nd, pos, base = self.stressed()
        for patch in (mock.patch.object(rs, "emit", lambda *a, **k: None),
                      mock.patch.object(rs, "emit", mock.Mock(side_effect=RuntimeError("boom"))),
                      mock.patch.object(rs, "check_program", mock.Mock(side_effect=ValueError("replay")))):
            info = {}
            if patch.attribute == "check_program":
                # baseline was verified by squeeze (its own module), so only the new path is affected
                pass
            with patch:
                out = rs.schedule_squeeze(p, nd, pos, info)
            self.assertTrue(info["failed"], info)
            self.assertEqual(out, base)
            self.assertEqual(info["used"], "squeeze-after-failure")
            self.assertEqual(info["new_len"], len(base))
        info = {}
        rs.schedule_squeeze(p, nd, pos, info)
        self.assertFalse(info["failed"])
        self.assertTrue(info["new_exact"])

    def test_exact_baseline_never_flagged(self):
        p = puzzle((1,), (4,), regs=4)
        nd = {2: ("+", 1, 1), 4: ("+", 2, 2)}
        info = {}
        out = rs.schedule_squeeze(p, nd, {2: 0, 4: 1}, info)
        self.assertEqual(len(out), 2)
        self.assertNotIn("failed", info)


if __name__ == "__main__":
    unittest.main()
