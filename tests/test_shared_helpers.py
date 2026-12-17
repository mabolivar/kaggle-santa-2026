import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from santa.io import Puzzle  # noqa: E402
from santa.split_beam import Pool, plan_target  # noqa: E402
from santa.split_beam_la import construct_la  # noqa: E402
from santa.shared_helpers import allocate, construct_shared, propose  # noqa: E402
from santa.verify import check_program  # noqa: E402

# two targets built around one shared helper h = 1730 (451438 ~ 261*1730 - 92, 451610 ~ 261*1730 + 80)
P = Puzzle("u4", (3, 5, 7, 11), (451438, 451610, 495152, 517234, 563408, 1234567, 99991, 31337, 777, 4242),
           10**7)


class TestShared(unittest.TestCase):
    def test_off_equals_lookahead(self):
        a = construct_la(P, 128)
        b = construct_shared(P, 128, max_shortlists=0)
        self.assertEqual(a.defs, b.defs)
        self.assertEqual(a.pos, b.pos)

    def test_program_verified_and_caps(self):
        st, log = {}, []
        pool = construct_shared(P, 128, stats=st, log=log, max_shortlists=3, rollouts=2)
        prog = allocate(P, pool)
        self.assertIsNotNone(prog)
        check_program(P, prog)
        self.assertLessEqual(st.get("shortlists", 0), 3)
        self.assertLessEqual(st.get("rollouts", 0), 2 * st.get("shortlists", 0))
        self.assertEqual(sum(r["scheduled"] for r in log), st.get("scheduled", 0))
        for r in log:
            self.assertTrue(2 <= len(r["targets"]) <= 4)
            self.assertGreaterEqual(r["ch"], 2)

    def test_shortlisted_helpers_excluded(self):
        puzzle = P
        data = Path(__file__).resolve().parents[1] / "data" / "puzzles.csv"
        if data.exists():                       # scored_0021 proposes bundles in its first round
            from santa.io import load_puzzles
            puzzle = {q.id: q for q in load_puzzles(data)}["scored_0021"]
        pool = Pool(puzzle, 128)
        pool.build()
        prices = []
        for t in sorted(set(puzzle.targets) - pool.starts):
            c, steps = plan_target(pool, t, width=2, depth=10, nprod=3)
            prices.append((c, t, steps))
        free = propose(pool, prices, set())
        hs = {b[1] for b in free}
        if not hs:
            self.skipTest("no bundle proposed on the fixture")
        blocked = propose(pool, prices, set(hs))
        self.assertFalse({b[1] for b in blocked} & hs)


if __name__ == "__main__":
    unittest.main()
