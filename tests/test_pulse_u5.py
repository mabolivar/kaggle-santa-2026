import csv
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
spec = importlib.util.spec_from_file_location("bench_pulse", ROOT / "scripts/bench_pulse.py")
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)

from santa.io import load_puzzles, write_submission  # noqa: E402


def synth(tmp, bad_prog=False, dup=False, weight="1.0"):
    pz = tmp / "puzzles.csv"
    with open(pz, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "starting_values", "targets", "value_limit", "registers"])
        w.writerow(["a", "[2]", "[8, 12]", "100", "4"])
        w.writerow(["b", "[3]", "[9]", "100", "4"])
    st = tmp / "set.csv"
    with open(st, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "cls", "bits", "weight"])
        w.writerow(["a", "x", "0-20", weight])
        w.writerow(["b", "x", "0-20", "2.0"])
        if dup:
            w.writerow(["b", "x", "0-20", "2.0"])
    base = tmp / "base.csv"
    progs = {"a": [("+", 0, 0, 1), ("+", 1, 0, 2), ("+", 2, 0, 3), ("+", 2, 2, 1)],
             "b": [("*", 0, 0, 1)] if not bad_prog else [("+", 0, 0, 1)]}
    write_submission(base, progs)
    return st, pz, base


class TestPreflight(unittest.TestCase):
    def test_ok(self):
        with tempfile.TemporaryDirectory() as d:
            st, pz, base = synth(Path(d))
            ids, W, P, B = bench.preflight(st, pz, base)
            self.assertEqual(ids, ["a", "b"])
            self.assertEqual(W["b"], 2.0)

    def test_failures(self):
        for kw in ({"bad_prog": True}, {"dup": True}, {"weight": "0"}):
            with tempfile.TemporaryDirectory() as d:
                st, pz, base = synth(Path(d), **kw)
                with self.assertRaises((SystemExit, Exception)):
                    bench.preflight(st, pz, base)

    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as d:
            st, pz, base = synth(Path(d))
            with self.assertRaises(SystemExit):
                bench.preflight(st, pz, Path(d) / "nope.csv")


class TestJob(unittest.TestCase):
    def test_arms_verified(self):
        with tempfile.TemporaryDirectory() as d:
            st, pz, base = synth(Path(d))
            ids, W, P, B = bench.preflight(st, pz, base)
            for arm in ("baseline", "pulse", "dag"):
                a, pid, prog, err, cpu, wall, peak, stats = bench._job((arm, P["a"], B["a"], 1.0, 1))
                self.assertIsNone(err)
                self.assertLessEqual(len(prog), len(B["a"]))
                json.dumps(bench._jsonable(stats))
            # an arm that raises is reported, never accepted
            bench.ARMS["boom"] = lambda *a: 1 / 0
            a, pid, prog, err, *_ = bench._job(("boom", P["a"], B["a"], 1.0, 1))
            self.assertIsNone(prog)
            self.assertIn("ZeroDivisionError", err)


if __name__ == "__main__":
    unittest.main()
