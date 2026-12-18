"""Forward Pulse U5 (allocation/record) and U7 (gate harness) tests. A tiny fake engine stands in for fwd_pulse."""
import json
import sys
import types
import unittest
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

from santa.io import Puzzle  # noqa: E402
from santa.verify import check_program  # noqa: E402
from santa import fwd_pulse_alloc as fa  # noqa: E402
import fwd_pulse_gate as gate  # noqa: E402


@dataclass
class FakeResult:
    program: list
    U: int | None
    L: int
    tag: str = "best within T"
    stats: dict = field(default_factory=lambda: {"expansions": 7, "prune_bound": 3})
    trace: list = field(default_factory=list)


def chain_program():
    """Relaxed program with 50 intermediates all consumed late: needs > 48 live values."""
    prog = [("+", v - 1, 1, v) for v in range(2, 52)]
    t = 51
    for v in range(50, 1, -1):
        prog.append(("+", t, v, t + v))
        t += v
    return prog, t


def fake_search_for(program, L):
    def search(starts, targets, limit, *, cap_s=None, on_incumbent=None, **kw):
        if on_incumbent:
            on_incumbent(program, len(program))
        return FakeResult(program=program, U=len(program), L=L)
    return search


class U5Alloc(unittest.TestCase):
    def test_u5_allocate_replays(self):
        p = Puzzle("t", (1,), (2, 3, 6), 100)
        prog, info = fa.allocate(p, [("+", 1, 1, 2), ("+", 2, 1, 3), ("*", 2, 3, 6)])
        self.assertEqual(check_program(p, prog), info["U"])
        self.assertEqual(info["U"], 3)

    def test_u5_over_48_live_values(self):
        prog, target = chain_program()
        p = Puzzle("big", (1,), (target,), 10**6)
        phys, info = fa.allocate(p, prog)
        self.assertIsNotNone(phys)
        self.assertEqual(check_program(p, phys), info["U"])
        self.assertGreater(info["U"], len(prog))
        rec = fa.run(p, 5.0, search=fake_search_for(prog, len(prog)))
        self.assertEqual(rec["tag"], "best within T")
        self.assertGreater(rec["U"], rec["relaxed_U"])
        self.assertEqual(check_program(p, [tuple(i) for i in rec["program"]]), rec["U"])

    def test_u5_record_fields_and_proved(self):
        p = Puzzle("t@3", (1,), (2, 3, 6), 100)
        prog = [("+", 1, 1, 2), ("+", 2, 1, 3), ("*", 2, 3, 6)]
        rec = fa.run(p, 5.0, search=fake_search_for(prog, 3))
        self.assertEqual((rec["scope"], rec["tag"], rec["U"], rec["L"]), ("suffix", "proved", 3, 3))
        self.assertEqual(rec["replay_sha256"], fa.program_sha([tuple(i) for i in rec["program"]]))
        self.assertEqual(rec["expansions"], 7)
        self.assertEqual(rec["prunes"], {"prune_bound": 3})
        for k in ("id", "cpu_s", "trace", "checkpoints", "relaxed_U"):
            self.assertIn(k, rec)
        self.assertLess(rec["cpu_s"], 5.0)
        rec2 = fa.run(p, 5.0, search=fake_search_for(prog, 2))
        self.assertEqual(rec2["tag"], "best within T")


class U7Harness(unittest.TestCase):
    def setUp(self):
        mod = types.ModuleType("santa.fwd_pulse")

        def search(starts, targets, limit, *, cap_s=None, on_incumbent=None, **kw):
            # valid relaxed program for the first dry-run IDs (start 1; targets 2 or 3)
            from pulse_reference import relaxed_writes
            prog = [("+", 1, 1, 2)] + ([("+", 2, 1, 3)] if 3 in targets else [])
            w = relaxed_writes(set(starts), set(targets), limit)
            if on_incumbent:
                on_incumbent(prog, len(prog))
            return FakeResult(program=prog, U=len(prog), L=w)
        mod.search = search
        self._old = sys.modules.get("santa.fwd_pulse")
        sys.modules["santa.fwd_pulse"] = mod

    def tearDown(self):
        if self._old is not None:
            sys.modules["santa.fwd_pulse"] = self._old
        else:
            sys.modules.pop("santa.fwd_pulse", None)

    def test_u7_dry_run_complete_records(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            gate.main(["--gate", "1", "--dry-run", "--out", str(out)])
            rows = [json.loads(l) for l in open(out / "results.jsonl")]
            self.assertEqual(len(rows), 2)
            for r in rows:
                for k in ("id", "scope", "U", "relaxed_U", "L", "tag", "program", "cpu_s", "expansions", "prunes",
                          "checkpoints", "trace", "gate", "ref"):
                    self.assertIn(k, r)
                self.assertTrue(r["id"].startswith("tiny:"))
                self.assertLessEqual(r["cpu_s"], 3.0)
            self.assertEqual(len(open(out / "ledger.jsonl").readlines()), 2)
            self.assertTrue((out / "summary.json").exists())

    def test_u7_dry_run_gate2_arms(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            gate.main(["--gate", "2", "--dry-run", "--out", d])
            rows = [json.loads(l) for l in open(Path(d) / "results.jsonl")]
            self.assertEqual(sorted({r["arm"] for r in rows}), ["B", "B+L", "P"])
            self.assertEqual(len(rows), 6)
            for r in rows:
                self.assertIn("checkpoints", r)
                self.assertIsNotNone(r["U"])

    def test_u7_excluded_id_refused(self):
        import tempfile
        man = gate.load_manifest()
        allowed, sealed = set(man["allowed_ids"]), gate.sealed_ids()
        for bad in ("practice_0013", "practice_0029", "scored_0003", "practice_0001", "practice_0006@4"):
            with self.assertRaises(SystemExit):
                gate.check_id(bad, man, allowed, sealed)
        with tempfile.TemporaryDirectory() as d, self.assertRaises(SystemExit):
            gate.main(["--gate", "2", "--dry-run", "--ids", "practice_0013", "--out", d])
        for ok in man["gate2"]["parents"] + man["gate1"]["certs"]["ids"]:
            gate.check_id(ok, man, allowed, sealed)

    def test_u7_manifest_hash_checked(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            m = Path(d) / "manifest.json"
            m.write_bytes(gate.MANIFEST.read_bytes() + b" ")
            with self.assertRaises(SystemExit):
                gate.main(["--gate", "1", "--dry-run", "--out", d + "/o"], manifest_path=m)
        self.assertEqual(gate.sha_file(gate.CERTS), gate.E_CERTIFIED_SHA256)
        self.assertEqual(gate.sha_file(gate.MANIFEST), gate.MANIFEST_SHA256)

    @unittest.skipUnless(gate.PRACTICE.exists(), "data/practice_puzzles.csv not present")
    def test_u7_certificate_suffix_puzzles_reproduce(self):
        import e_frontier as E
        for l in open(gate.CERTS):
            c = json.loads(l)
            p, q, _, _, s2a = E.instance(c["id"])
            self.assertEqual(E.puzzle_hash(q), c["search_puzzle_hash"])
            full = [tuple(x) for x in c["program"]]
            suf = E.to_synth(full[c["prefix_len"]:], s2a) if s2a else full
            self.assertEqual(check_program(q, suf), c["U"])

    def test_u7_manifest_contents(self):
        man = gate.load_manifest()
        self.assertEqual(man["gate1"]["tiny"]["count"], 5430)
        self.assertEqual(len(man["gate1"]["certs"]["ids"]), 66)
        self.assertEqual(len(man["gate2"]["parents"]), 12)
        self.assertTrue(set(man["gate2"]["parents"]).isdisjoint(gate.sealed_ids()))


if __name__ == "__main__":
    unittest.main()
