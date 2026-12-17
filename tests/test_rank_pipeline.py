import unittest
from pathlib import Path

from santa import rank_pipeline as rp
from santa.io import load_puzzles

DATA = Path(__file__).resolve().parents[1] / "data" / "practice_puzzles.csv"


def row(phys, exact, ok=True, sha=None):
    r = dict(ok=ok, exact_fit=exact, cpu=1.0)
    if ok:
        r.update(physical=phys, prog=[["x", phys]], sha=sha or f"s{phys}")
    return r


class Select(unittest.TestCase):
    def test_exact_first_fit_no_retry(self):
        s = rp.select(row(50, True), None)
        self.assertFalse(s["triggered"]); self.assertEqual((s["chosen"], s["retry_outcome"]), ("128", "not-triggered"))
        # a (hypothetical) 96 row is ignored when not triggered
        s = rp.select(row(50, True), row(40, True))
        self.assertEqual(s["chosen"], "128")

    def test_triggered_retry_better(self):
        s = rp.select(row(60, False), row(55, True))
        self.assertTrue(s["triggered"]); self.assertEqual((s["chosen"], s["retry_outcome"], s["physical"]), ("96", "retry-better", 55))

    def test_failed_retry_keeps_128(self):
        s = rp.select(row(60, False), row(0, None, ok=False))
        self.assertEqual((s["chosen"], s["retry_outcome"]), ("128", "retry-failed"))

    def test_worse_retry_keeps_128(self):
        s = rp.select(row(60, False), row(65, True))
        self.assertEqual((s["chosen"], s["retry_outcome"]), ("128", "retry-worse"))

    def test_tie_keeps_128(self):
        s = rp.select(row(60, False, sha="a"), row(60, True, sha="b"))
        self.assertEqual((s["chosen"], s["retry_outcome"], s["sha"]), ("128", "retry-tie", "a"))

    def test_128_fail_rescued_and_none(self):
        s = rp.select(row(0, None, ok=False), row(70, True))
        self.assertEqual((s["chosen"], s["retry_outcome"]), ("96", "retry-rescued"))
        s = rp.select(row(0, None, ok=False), row(0, None, ok=False))
        self.assertIsNone(s["prog"]); self.assertEqual(s["retry_outcome"], "no-valid-program")

    def test_matched_secs(self):
        self.assertEqual(rp.matched_secs(10, 15), 15.0)
        self.assertEqual(rp.matched_secs(15, 10), 10.0)
        self.assertEqual(rp.matched_secs(1, 100), 10.0 + rp.MATCH_CAP)


@unittest.skipUnless(DATA.exists(), "practice data not present")
class Pipeline(unittest.TestCase):
    def test_hash_entering_lns_equals_selected(self):
        p = [q for q in load_puzzles(DATA) if q.family == "tiny"][0]
        for arm in ("anchor", "exact"):
            b = rp.build_arm(p, arm)
            self.assertEqual(b["sel"]["sha"], b["r128"]["sha"] if b["sel"]["chosen"] == "128" else b["r96"]["sha"])
            r = rp.run_lns(p, b["sel"]["prog"], b["sel"]["sha"], 1.0, 0)
            self.assertTrue(r["hash_ok"]); self.assertTrue(r["verified"]); self.assertLessEqual(r["after"], r["before"])
            r2 = rp.run_lns(p, b["sel"]["prog"], "wrong", 0.2, 0)
            self.assertFalse(r2["hash_ok"])

    def test_anchor_equals_control_construct(self):
        # independent reference: the raw solver loops, not run_control
        from santa.pulse_sbalt import construct_alt, program_of
        from santa.split_beam import construct
        p = [q for q in load_puzzles(DATA) if q.family == "shared"][0]
        a, _ = program_of(p, construct(p, 128))
        b, _ = program_of(p, construct_alt(p, 128, nalt=1, mode="exact", window=3))
        self.assertEqual(rp.psha(a), rp.psha(b))
        self.assertEqual(rp.build_arm(p, "anchor")["r128"]["sha"], rp.psha(a))


if __name__ == "__main__":
    unittest.main()
