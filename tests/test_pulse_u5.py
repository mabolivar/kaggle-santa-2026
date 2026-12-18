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


def _longer(puzzle, prog, seconds, seed, st):
    return list(prog) + [("+", 0, 0, 3)]          # valid but one instruction longer


def _swallow(puzzle, prog, seconds, seed, st):
    def improver(*a, stats=None, **kw):
        stats["errors"] = 1
        stats["last_error"] = "RuntimeError('engine failed')"
        return prog                                 # incumbent, replays fine
    return bench._stage(st, "fake", improver, prog)


def _sleepy(puzzle, prog, seconds, seed, st):
    if puzzle.id == "a":
        import time
        time.sleep(60)
    return prog


class TestMain(unittest.TestCase):
    def run_main(self, d, arms, **kw):
        st, pz, base = synth(Path(d))
        argv = ["--set", str(st), "--puzzles", str(pz), "--base", str(base), "--arms", *arms,
                "--seconds", "0.5", "--out-dir", str(Path(d) / "out")]
        for k, v in kw.items():
            argv += [f"--{k}", str(v)]
        summary = bench.main(argv)
        rows = [json.loads(line) for line in open(Path(d) / "out" / "runs.jsonl")]
        return summary, rows

    def test_raw_vs_retained_and_failures(self):
        bench.ARMS.update(longer=_longer, boom=lambda *a: 1 / 0, swallow=_swallow)
        with tempfile.TemporaryDirectory() as d:
            summary, rows = self.run_main(d, ["baseline", "longer", "boom", "swallow"])
        self.assertEqual(summary["longer"]["raw_losses"], 2)          # raw loss is visible
        self.assertEqual(summary["longer"]["longer"], 2)
        self.assertEqual(summary["longer"]["saved_weighted"], 0)       # retained falls back
        self.assertEqual((summary["boom"]["valid"], summary["boom"]["error"]), (0, 2))
        self.assertEqual(summary["swallow"]["stage_error"], 2)
        st = {r["arm"]: r["status"] for r in rows}
        self.assertEqual(st["swallow"], "stage_error")
        self.assertEqual(st["boom"], "error")
        self.assertEqual(st["baseline"], "ok")

    def test_watchdog_does_not_block(self):
        bench.ARMS["sleepy"] = _sleepy
        with tempfile.TemporaryDirectory() as d:
            import time
            t0 = time.monotonic()
            summary, rows = self.run_main(d, ["sleepy"], watchdog=2)
            self.assertLess(time.monotonic() - t0, 20)
        by = {r["id"]: r for r in rows}
        self.assertEqual(by["a"]["status"], "timeout")
        self.assertEqual(by["a"]["retained_length"], by["a"]["baseline_length"])
        self.assertEqual(by["b"]["status"], "ok")

    def test_no_numba_needed_for_baseline_and_pulse(self):
        import santa
        saved_mod = sys.modules.get("santa.value_lns")
        saved_attr = santa.__dict__.pop("value_lns", None)
        sys.modules["santa.value_lns"] = None          # simulate missing numba / value_lns
        try:
            with tempfile.TemporaryDirectory() as d:
                summary, rows = self.run_main(d, ["baseline", "pulse"])
            self.assertEqual(set(summary), {"baseline", "pulse"})
            self.assertTrue(all(r["status"] == "ok" for r in rows))
            with tempfile.TemporaryDirectory() as d:
                with self.assertRaises(SystemExit):        # only an unavailable arm requested
                    self.run_main(d, ["lns"])
        finally:
            if saved_mod is not None:
                sys.modules["santa.value_lns"] = saved_mod
            else:
                sys.modules.pop("santa.value_lns", None)
            if saved_attr is not None:
                santa.value_lns = saved_attr


if __name__ == "__main__":
    unittest.main()
