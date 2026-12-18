import random
import sys
import unittest
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pulse_reference import calc, physical_min_writes  # noqa: E402
from santa.helper_pulse import decide  # noqa: E402
from santa.pulse_repair import Window, improve, repair, trace  # noqa: E402
from santa.pulse_types import FEASIBLE, INFEASIBLE, Limits  # noqa: E402
from santa.verify import check_program  # noqa: E402


@dataclass(frozen=True)
class Pz:
    id: str
    starting_values: tuple
    targets: tuple
    value_limit: int
    registers: int


def random_program(rng, starts, nreg, limit, n):
    regs = list(starts) + [None] * (nreg - len(starts))
    prog = []
    while len(prog) < n:
        i, j, d = (rng.randrange(nreg) for _ in range(3))
        op = rng.choice("+-*/")
        if regs[i] is None or regs[j] is None:
            continue
        v = calc(op, regs[i], regs[j])
        if v is None or v > limit:
            continue
        prog.append((op, i, j, d))
        regs[d] = v
    return prog


class TestFixtures(unittest.TestCase):
    def test_f6(self):
        # two slots (2,3); exit requires both slots = 10 (suffix reads both) -> >= 3 writes
        pz = Pz("f6", (2, 3), (10,), 60, 2)
        prog = [("+", 0, 1, 1), ("+", 1, 1, 0), ("+", 1, 1, 1), ("+", 0, 1, 0)]  # 5,10,10 ; 20
        check_program(pz, prog)
        snaps, vals = trace(pz, prog)
        win = Window(pz, prog, snaps, vals, 0, 3)
        self.assertEqual(win.B, 2)
        self.assertEqual(physical_min_writes((2, 3), {}, set(), 60, 4, goal_values={10: 2}), 3)
        h = decide(win.query(60), 2).helper_lb
        self.assertEqual(win.B + h, 3)

    def test_f7(self):
        pz = Pz("f7", (2, 3), (5, 10), 60, 2)
        prog = [("+", 0, 1, 1), ("+", 1, 1, 1)]
        snaps, vals = trace(pz, prog)
        win = Window(pz, prog, snaps, vals, 0, 1)
        self.assertEqual(dict(win.E), {1: 5})
        self.assertEqual((win.B, win.w), (1, 1))
        cand, dec = repair(pz, prog, 0, 1, Limits.seconds(5))
        self.assertEqual(dec.status, INFEASIBLE)      # length 1 is optimal

    def test_improves_redundant(self):
        # 2 -> 4 -> 8 written via a wasteful detour: 2+2=4, 4+2=6, 6+2=8 vs 4+4=8
        pz = Pz("red", (2,), (8,), 100, 3)
        prog = [("+", 0, 0, 1), ("+", 1, 0, 2), ("+", 2, 0, 2), ("+", 2, 2, 1)]
        check_program(pz, prog)
        out = improve(pz, prog, time_limit=5)
        check_program(pz, out)
        self.assertLess(len(out), len(prog))


class TestDag(unittest.TestCase):
    def test_dag_improves_and_verifies(self):
        from santa import pulse_dag
        pz = Pz("red", (2,), (8, 12), 100, 4)
        # 4=2+2, 6=4+2, 8=6+2, 12=6+6 ; optimal is 4,8,12 (12=8+4)
        prog = [("+", 0, 0, 1), ("+", 1, 0, 2), ("+", 2, 0, 3), ("+", 2, 2, 1)]
        check_program(pz, prog)
        st = {}
        out = pulse_dag.improve(pz, prog, time_limit=5, stats=st)
        check_program(pz, out)
        self.assertEqual(len(out), 3, st)

    def test_dag_random_never_invalid(self):
        from santa import pulse_dag
        rng = random.Random(12)
        for trial in range(40):
            starts = tuple(rng.sample(range(2, 9), 2))
            prog = random_program(rng, starts, 4, 200, 8)
            vals = trace(Pz("x", starts, (), 200, 4), prog)[1]
            tg = tuple(sorted(set(vals[-3:]) - set(starts)))
            if not tg:
                continue
            pz = Pz("d%d" % trial, starts, tg, 200, 4)
            out = pulse_dag.improve(pz, prog, time_limit=0.5)
            check_program(pz, out)
            self.assertLessEqual(len(out), len(prog))


class TestBoundV2(unittest.TestCase):
    def test_bound_never_exceeds_physical_optimum(self):
        rng = random.Random(9)
        checked = proved = improved = 0
        for trial in range(400):
            nreg = rng.choice((2, 3))
            limit = rng.choice((12, 30))
            starts = tuple(rng.sample(range(1, 8), rng.randint(1, nreg)))
            prog = random_program(rng, starts, nreg, limit, rng.randint(3, 6))
            regs_hit = [v for _, v in zip(prog, trace(Pz("x", starts, (), limit, nreg), prog)[1])]
            tg = tuple(sorted(set(rng.sample(regs_hit, rng.randint(1, len(regs_hit)))) - set(starts)))
            if not tg:
                continue
            pz = Pz("r%d" % trial, starts, tg, limit, nreg)
            check_program(pz, prog)
            snaps, vals = trace(pz, prog)
            lo = rng.randrange(len(prog))
            hi = rng.randint(lo + 1, min(len(prog), lo + 4))
            win = Window(pz, prog, snaps, vals, lo, hi)
            phys = physical_min_writes(snaps[lo], {}, set(win.H), limit, hi - lo,
                                       goal_values=Counter(win.E.values()))
            self.assertIsNotNone(phys)                # the original window is a solution
            d = decide(win.query(limit), hi - lo, Limits.seconds(10))
            self.assertEqual(d.status, FEASIBLE)
            self.assertLessEqual(win.B + d.helper_lb, phys, (pz, prog, lo, hi))
            checked += 1
            cand, dec = repair(pz, prog, lo, hi, Limits.seconds(10))
            if dec.status == INFEASIBLE:
                self.assertEqual(phys, hi - lo, (pz, prog, lo, hi))
                proved += 1
            if cand.program is not None:
                check_program(pz, cand.program)
                self.assertLess(len(cand.program), len(prog))
                self.assertGreaterEqual(len(cand.program) - (len(prog) - (hi - lo)), phys)
                improved += 1
        print(f"V2: checked={checked} proved={proved} improved={improved}")
        self.assertGreater(checked, 60)
        self.assertGreater(proved, 5)


if __name__ == "__main__":
    unittest.main()
