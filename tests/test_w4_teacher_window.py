import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa import rank_baseline as rb  # noqa: E402
from santa import w4_teacher as T  # noqa: E402
from santa import w4_teacher_window as W  # noqa: E402
from santa.io import load_puzzles  # noqa: E402
from santa.verify import check_program  # noqa: E402


class TestWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}["practice_0038"]
        r = rb.run_control(cls.p, "anchor", 128)
        cls.prog = [tuple(i) for i in r["prog"]]

    def test_identity_rebuild_is_valid_and_not_longer(self):
        out = W.rebuild(self.p, self.prog, 0, 0, None)
        self.assertTrue(out["ok"])
        self.assertLessEqual(out["physical"], len(self.prog))
        self.assertEqual(check_program(self.p, out["program"]), out["physical"])

    def test_suffix_window_certificate_and_forced_regret(self):
        n = len(self.prog)
        wi = W.window_info(self.p, self.prog, n - 3, n)
        self.assertEqual(wi["k"] - len(wi["goals"]), wi["h"])
        cert = W.query_window(self.p, wi)
        self.assertEqual(cert.status, T.EXACT)
        self.assertLessEqual(cert.upper, wi["k"])
        op, i, j, d = self.prog[n - 3]
        x = W._ap(op, wi["regs"][i], wi["regs"][j])
        fq = W.forced_window_q(self.p, wi, cert.upper, x)
        self.assertIn(fq["regret"], (0, 1))

    def test_h_gt_hmax_is_unresolved_not_certified(self):
        n = len(self.prog)
        wi = W.window_info(self.p, self.prog, n - 10, n)
        cert = W.query_window(self.p, wi, hmax=0)
        if wi["h"] > 0:
            self.assertEqual(cert.status, T.UNKNOWN)


if __name__ == "__main__":
    unittest.main()
