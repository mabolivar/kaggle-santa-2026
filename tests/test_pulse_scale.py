"""Night lane P regression tests: tiny exhaustive fixtures only (no development parents)."""
import importlib.util
import random
import sys
import unittest
from collections import deque
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
spec = importlib.util.spec_from_file_location("pulse_scale", ROOT / "scripts/pulse_scale.py")
ps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ps)

from pulse_reference import calc, physical_min_writes, relaxed_helpers  # noqa: E402
from santa.helper_pulse import decide  # noqa: E402
from santa.io import Puzzle  # noqa: E402
from santa.pulse_types import Limits, Query, replay_recipes  # noqa: E402
from santa.verify import check_program  # noqa: E402


def physical_opt_program(p, max_len=6):
    """Brute-force BFS over register files; returns a shortest program (list of instructions) or None."""
    R = p.registers
    regs = tuple(list(p.starting_values) + [None] * (R - len(p.starting_values)))
    need = frozenset(p.targets) - frozenset(p.starting_values)
    start = (regs, frozenset())
    if not need:
        return []
    q = deque([(start, ())])
    seen = {start}
    while q:
        (r, h), prog = q.popleft()
        if len(prog) >= max_len:
            continue
        for i, j, k in product(range(R), repeat=3):
            if r[i] is None or r[j] is None:
                continue
            for op in "+-*/":
                v = calc(op, r[i], r[j])
                if v is None or v > p.value_limit:
                    continue
                nr = list(r)
                nr[k] = v
                st = (tuple(nr), (h | {v}) & need)
                if st in seen:
                    continue
                np_ = prog + ((op, i, j, k),)
                if st[1] == need:
                    return list(np_)
                seen.add(st)
                q.append((st, np_))
    return None


def fixtures(count=40, seed=7):
    rng = random.Random(seed)
    out = []
    while len(out) < count:
        limit = rng.choice([12, 20, 30, 50])
        S = tuple(sorted(rng.sample(range(1, 8), rng.choice([1, 2]))))
        T = tuple(sorted(set(rng.sample(range(2, limit + 1), rng.choice([1, 2, 3]))) - set(S)))
        if not T:
            continue
        p = Puzzle(f"tiny{len(out)}", S, T, limit, 3)
        prog = physical_opt_program(p, max_len=5)
        if prog is None:
            continue
        out.append((p, prog))
    return out


class TestEquivalence(unittest.TestCase):
    def test_same_as_decide(self):
        """Replicated loop == helper_pulse.decide: status, exhausted, node count, witness helpers."""
        for p, _ in fixtures(30, seed=3):
            q = Query(frozenset(p.starting_values), frozenset(p.targets), frozenset(p.targets), p.value_limit)
            for k in (0, 1, 2, 3, 4):
                d = decide(q, k, Limits())
                lim = ps.CpuLimits(cpu_cap=60, checkpoints=(), rss_cap=1 << 40)
                r = ps.search(q, k, lim)
                st = {"feasible": "found", "infeasible": "infeasible"}[d.status]
                self.assertEqual(r["status"], st, (p, k))
                self.assertEqual(r["exhausted"], d.exhausted, (p, k))
                self.assertEqual(r["stats"]["nodes"], d.stats["nodes"], (p, k))
                if st == "found":
                    self.assertEqual(tuple(r["recipes"]), tuple(d.recipes))
                    have = replay_recipes(q.starts, r["recipes"], q.limit)
                    self.assertTrue(q.goals <= have)


class TestBounds(unittest.TestCase):
    def test_L_true_U_and_excluded_budgets(self):
        """Incumbent = optimal + 1 redundant write. L <= true <= U; excluded budgets truly infeasible."""
        for p, opt in fixtures(40):
            true = len(opt)
            self.assertEqual(true, physical_min_writes(
                tuple(list(p.starting_values) + [None] * (p.registers - len(p.starting_values))), {},
                set(p.targets) - set(p.starting_values), p.value_limit, max_len=5))
            inc = opt + [_any_valid_write(p, opt)]
            check_program(p, inc)
            rows, final, wits = ps.run_one(p, inc, None, cpu_cap=60, checkpoints=(5,))
            self.assertLessEqual(final["L"], true, p)
            self.assertGreaterEqual(final["U"], true, p)
            self.assertLessEqual(final["U"], len(inc))
            ref = relaxed_helpers(p.starting_values, p.targets, p.value_limit, max_depth=10)
            self.assertIsNotNone(ref)
            self.assertLess(final["exhausted"], ref, p)          # every excluded budget is truly infeasible
            self.assertLessEqual(final["L"], final["n"] + ref)
            for w in wits.values():
                self.assertEqual(check_program(p, [tuple(i) for i in w["program"]]), w["len"])
                self.assertLess(w["len"], len(inc))
            if final["stop"] == "exhausted_search":
                self.assertEqual(final["L"], len(inc))
                self.assertEqual(true, len(inc))

    def test_optimal_incumbent_proved(self):
        p = Puzzle("t", (2,), (3, 8), 10, 4)       # F3: 4 writes optimal
        inc = [("/", 0, 0, 1), ("+", 0, 1, 2), ("+", 0, 0, 3), ("+", 3, 3, 3)]
        rows, final, wits = ps.run_one(p, inc, None, cpu_cap=60)
        self.assertEqual((final["L"], final["U"], final["proved"], final["stop"]), (4, 4, True, "exhausted_search"))

    def test_improvement_replayed(self):
        p = Puzzle("t", (2,), (8,), 10, 4)
        inc = [("+", 0, 0, 1), ("+", 1, 0, 2), ("+", 2, 0, 3)]
        rows, final, wits = ps.run_one(p, inc, None, cpu_cap=60)
        self.assertEqual((final["L"], final["U"], final["score_gain"]), (2, 2, 1))
        self.assertEqual(final["stop"], "relaxed_optimum_physical_match")
        self.assertTrue(wits)

    def test_trivial(self):
        p = Puzzle("t", (2,), (4,), 10, 4)
        rows, final, _ = ps.run_one(p, [("+", 0, 0, 1)], None)
        self.assertEqual(final["stop"], "trivial")
        self.assertTrue(final["proved"])


class TestInterrupt(unittest.TestCase):
    def _hard(self):
        # needs several helpers; a zero CPU cap interrupts at the first poll
        return Puzzle("t", (1,), (97, 89, 83), 200, 4)

    def test_timeout_keeps_valid_lb(self):
        p = self._hard()
        q = Query(frozenset(p.starting_values), frozenset(p.targets), frozenset(p.targets), p.value_limit)
        lim = ps.CpuLimits(cpu_cap=0.0, checkpoints=(), rss_cap=1 << 40, poll_every=1)
        r = ps.search(q, 8, lim)
        self.assertEqual(r["status"], "interrupted")
        self.assertEqual(r["stop"], "cpu_timeout")
        ref = relaxed_helpers(p.starting_values, p.targets, p.value_limit, max_depth=8)
        if ref is not None:
            self.assertLess(r["exhausted"], ref)

    def test_memory_guard(self):
        p = self._hard()
        q = Query(frozenset(p.starting_values), frozenset(p.targets), frozenset(p.targets), p.value_limit)
        lim = ps.CpuLimits(cpu_cap=60, checkpoints=(), rss_cap=1, poll_every=1)
        r = ps.search(q, 8, lim)
        self.assertEqual((r["status"], r["stop"]), ("interrupted", "memory"))

    def test_checkpoints_recorded_and_no_false_proof(self):
        p = self._hard()
        rows, final, _ = ps.run_one(p, _binary_program(p), None, cpu_cap=0.3, checkpoints=(0.05, 0.1, 0.3))
        self.assertEqual(sorted(r["checkpoint_s"] for r in rows), [0.05, 0.1, 0.3])
        ex = [r["exhausted"] for r in sorted(rows, key=lambda r: r["checkpoint_s"])]
        self.assertEqual(ex, sorted(ex))
        ref = relaxed_helpers(p.starting_values, p.targets, p.value_limit, max_depth=6)
        if ref is not None:
            self.assertLess(final["exhausted"], ref)
        if final["status"] == "interrupted":
            self.assertFalse(final["proved"])
            self.assertEqual(final["L"], final["n"] + final["exhausted"] + 1)


def _any_valid_write(p, prog):
    """One extra legal instruction after prog (targets are already produced, so any write is valid)."""
    regs = list(p.starting_values) + [None] * (p.registers - len(p.starting_values))
    for op, i, j, d in prog:
        regs[d] = calc(op, regs[i], regs[j])
    for i, j in product(range(p.registers), repeat=2):
        if regs[i] is None or regs[j] is None:
            continue
        for op in "+-*/":
            v = calc(op, regs[i], regs[j])
            if v is not None and v <= p.value_limit:
                return (op, i, j, p.registers - 1)
    raise AssertionError("no legal write")


def _binary_program(p):
    """A valid long program for starts (1,): each target by doubling/add-one in register 2."""
    prog = []
    for t in p.targets:
        prog.append(("*", 0, 0, 2))       # r2 = 1
        cur = 1
        for b in bin(t)[3:]:
            prog.append(("+", 2, 2, 2))
            cur *= 2
            if b == "1":
                prog.append(("+", 2, 0, 2))
                cur += 1
        assert cur == t
    check_program(p, prog)
    return prog


if __name__ == "__main__":
    unittest.main()
