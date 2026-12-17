import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa.pulse_sbalt import construct_alt, program_of, select_window  # noqa: E402
from santa.pulse_union import cartesian_reference, load_fixture  # noqa: E402
from santa.split_beam import construct  # noqa: E402
from santa.verify import check_program  # noqa: E402

DATA = ROOT / "data" / "puzzles.csv"
SMALL = ("scored_0134", "scored_0492", "scored_0021", "scored_0061", "scored_0461")


def puzzles():
    from santa.io import load_puzzles
    return {p.id: p for p in load_puzzles(DATA) if p.id in SMALL}


@unittest.skipUnless(DATA.exists(), "competition data not available")
class RealPuzzles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.P = puzzles()

    def test_nalt1_reproduces_control(self):
        for pid in SMALL:
            p = self.P[pid]
            c = construct(p, 128)
            for mode in ("greedy", "exact"):
                a = construct_alt(p, 128, nalt=1, mode=mode, window=3)
                self.assertEqual(a.defs, c.defs, pid)
                self.assertEqual(a.pos, c.pos, pid)
                self.assertEqual(program_of(p, a)[0], program_of(p, c)[0], pid)

    def test_outputs_verify(self):
        for pid in SMALL:
            p = self.P[pid]
            for mode in ("greedy", "exact"):
                for k in (4, 16):
                    st = {}
                    prog, info = program_of(p, construct_alt(p, 128, nalt=k, mode=mode, stats=st))
                    self.assertIsNotNone(prog)
                    self.assertEqual(check_program(p, prog), len(prog))
                    self.assertEqual(st["not_optimal"], 0)

    def test_deterministic(self):
        p = self.P["scored_0134"]
        s1, s2 = {}, {}
        a = construct_alt(p, 128, nalt=8, mode="exact", stats=s1)
        b = construct_alt(p, 128, nalt=8, mode="exact", stats=s2)
        self.assertEqual((a.defs, a.pos, s1), (b.defs, b.pos, s2))


class HandMadeWindow(unittest.TestCase):
    """t1 = 9 has a 2-write plan A (3, 9) and a 3-write plan B (4, 5, 9); t2 = 20 has plans that share
    B's helpers. Sequential greedy takes A (union 5); joint selection takes B with C (union 4)."""
    FX = {"version": 1, "id": "hand", "limit": 100, "S": [1, 2], "D": [9, 20], "T": [9, 20], "plans": [
        {"goal": 9, "steps": [[3, "+", 1, 2], [9, "*", 3, 3]]},                                  # A
        {"goal": 9, "steps": [[4, "+", 2, 2], [5, "+", 4, 1], [9, "+", 5, 4]]},                  # B
        {"goal": 20, "steps": [[4, "+", 2, 2], [5, "+", 4, 1], [20, "*", 5, 4]]},                # C
        {"goal": 20, "steps": [[3, "+", 1, 2], [6, "*", 3, 2], [18, "*", 6, 3], [20, "+", 18, 2]]},  # D
    ]}

    def test_joint_beats_greedy(self):
        og, ig = select_window(self.FX, [9, 20], "greedy")
        oe, ie = select_window(self.FX, [9, 20], "exact")
        self.assertEqual(og.src, 0)
        self.assertEqual(oe.src, 1)
        self.assertEqual((ig["chosen"], ie["chosen"]), (5, 4))
        self.assertEqual(ie["status"], "exhaustive_restricted_optimum")
        self.assertEqual(cartesian_reference(load_fixture(self.FX)), 4)   # independent brute force

    def test_single_option_returns_it(self):
        fx = dict(self.FX, plans=[self.FX["plans"][0], self.FX["plans"][2]])
        o, _ = select_window(fx, [9, 20], "exact")
        self.assertEqual(o.src, 0)


if __name__ == "__main__":
    unittest.main()
