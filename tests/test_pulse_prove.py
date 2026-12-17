import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
spec = importlib.util.spec_from_file_location("pulse_prove", ROOT / "scripts/pulse_prove.py")
pp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pp)

from santa.io import Puzzle  # noqa: E402


class TestProve(unittest.TestCase):
    def test_improvement_closes_gap(self):
        """Review regression: incumbent 4,6,8 (3 writes); witness 4,8 closes L = U = 2."""
        p = Puzzle("t", (2,), (8,), 10, 4)
        inc = [("+", 0, 0, 1), ("+", 1, 0, 2), ("+", 2, 0, 3)]
        row, better = pp.prove(p, inc, 5, 12)
        self.assertEqual((row["L"], row["U"], row["U_in"], row["proved"]), (2, 2, 3, True))
        self.assertEqual(len(better), 2)

    def test_optimal_incumbent(self):
        p = Puzzle("t", (2,), (3, 8), 10, 4)       # F3: 4 writes optimal
        inc = [("/", 0, 0, 1), ("+", 0, 1, 2), ("+", 0, 0, 3), ("+", 3, 3, 3)]
        row, better = pp.prove(p, inc, 5, 12)
        self.assertEqual((row["L"], row["U"], row["proved"]), (4, 4, True))
        self.assertIsNone(better)

    def test_never_l_above_u(self):
        p = Puzzle("t", (2, 3), (10, 12), 60, 4)
        inc = [("+", 0, 1, 2), ("+", 2, 2, 3), ("+", 3, 0, 2)]  # 5, 10, 12
        row, _ = pp.prove(p, inc, 5, 12)
        self.assertLessEqual(row["L"], row["U"])
        self.assertTrue(row["proved"])


if __name__ == "__main__":
    unittest.main()
