"""Tests for santa.pulse_integrate (U6 integration of U1 families x U2 selection on U4 cuts).

Independent reference: tests/pulse_reference.relaxed_writes (BFS over value sets)."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pulse_reference import relaxed_writes  # noqa: E402
from test_pulse_overlap import Pz, program_from_values  # noqa: E402
from santa import pulse_integrate as pi  # noqa: E402
from santa import pulse_overlap as po  # noqa: E402
from santa.pulse_dag import DagState  # noqa: E402
from santa.verify import check_program  # noqa: E402

WASTEFUL = (Pz("pos", (1,), (3, 12, 13), 100),
            [(2, "+", 1, 1), (3, "+", 2, 1), (5, "+", 3, 2), (10, "+", 5, 5), (12, "+", 10, 2), (13, "+", 12, 1)])
OPTIMAL = (Pz("opt", (1,), (3, 12, 13), 100),
           [(2, "+", 1, 1), (3, "+", 2, 1), (6, "+", 3, 3), (12, "+", 6, 6), (13, "+", 12, 1)])


def cuts_of(case, status_of):
    """[(st, rec, meta, reference writes)] for every valid cut with k >= 0 of a tiny program."""
    pz, steps = case
    prog = program_from_values(pz.starting_values, steps)
    check_program(pz, prog)
    st = DagState(pz, prog)
    ov = po.Overlap(st)
    cuts = []
    for N, meta in po.generate(st, ov):
        c = po.describe(st, po.make_cut(ov, N, meta))
        if not c.reason and c.k >= 0:
            cuts.append(c)
    out = []
    for (rec, meta), c in zip(po.fixture_records(pz, st, cuts), cuts):
        ref = relaxed_writes(c.S, c.D, pz.value_limit, max_depth=len(c.N))
        meta.update(status_of(ref, len(c.N), c.k))
        out.append((st, rec, meta, ref))
    return out


def truthful(ref, n, k):
    feasible = ref is not None and ref <= n - 1
    return {"oracle_status": "feasible" if feasible else "infeasible",
            "oracle_exhausted": -1 if feasible else k}


class TestValidation(unittest.TestCase):
    def setUp(self):
        self.cases = cuts_of(WASTEFUL, truthful)

    def test_valid_records_rebuild(self):
        for st, rec, meta, _ in self.cases:
            pi.validate_pair(rec, meta)
            c = pi.rebuild_cut(st, rec, meta)
            self.assertEqual(sorted(c.S), rec["S"])

    def test_tampered_records_rejected(self):
        st, rec, meta, _ = self.cases[0]
        bad = []
        r = copy.deepcopy(rec)
        r["plans"][0]["steps"][-1][0] += 1                 # wrong arithmetic
        bad.append((r, meta))
        r = copy.deepcopy(rec)
        r["S"] = sorted(set(r["S"]) | {r["D"][0]})        # S meets D
        bad.append((r, meta))
        m = dict(meta, k=meta["k"] + 1)                    # k inconsistent with N and D
        bad.append((rec, m))
        m = dict(meta, N=meta["N"][:-1], baseline_writes=len(meta["N"]) - 1)   # N not what plans write
        bad.append((rec, m))
        r = copy.deepcopy(rec)
        r["plans"] = r["plans"][:-1]                       # goal without plan
        bad.append((r, meta))
        bad.append((rec, None))
        for r, m in bad:
            with self.assertRaises(pi.ValidationError):
                pi.validate_pair(r, m)

    def test_rebuild_detects_wrong_pool(self):
        st, rec, meta, _ = self.cases[-1]
        r = copy.deepcopy(rec)
        extra = max(set(range(1, 100)) - set(r["S"]) - set(r["D"]) - set(meta["N"]))
        r["S"] = sorted(r["S"] + [extra])
        with self.assertRaises(pi.ValidationError):
            pi.rebuild_cut(st, r, meta)


class TestArms(unittest.TestCase):
    def test_positive_union_beats_baseline(self):
        hits, seen = 0, False
        for st, rec, meta, ref in cuts_of(WASTEFUL, truthful):
            c = pi.rebuild_cut(st, rec, meta)
            row = pi.run_arm(st, c, rec, meta, hmax=3, node_cap=10_000, K=16)
            self.assertEqual(row["discrepancy"], [])
            for name, a in row["arms"].items():
                if a["cost"] is not None:
                    # never below the independent relaxed optimum
                    self.assertGreaterEqual(a["cost"], ref, (rec["id"], name))
                if a.get("stage") == "verified_shorter":
                    prog = [tuple(x) for x in a["program"]]
                    self.assertEqual(check_program(st.puzzle, prog), a["length"])
                    self.assertLess(a["length"], len(st.program))
                    hits += 1
            if meta["N"] == [5, 10, 12, 13]:
                seen = True
                # D = {12, 13} from S = {1, 2, 3}: 6, 12, 13 is 3 writes < 4
                self.assertEqual(row["arms"]["helper_div/exact"]["cost"], 3)
                self.assertEqual(row["arms"]["helper_div/exact"]["stage"], "verified_shorter")
                ctl = pi.run_control(st, c, 1.0)
                self.assertTrue(ctl["verified_shorter"])
        self.assertTrue(seen)
        self.assertGreater(hits, 0)

    def test_negative_controls_never_below_baseline(self):
        n = 0
        for st, rec, meta, ref in cuts_of(OPTIMAL, truthful):
            self.assertEqual(meta["oracle_status"], "infeasible")
            c = pi.rebuild_cut(st, rec, meta)
            row = pi.run_arm(st, c, rec, meta, hmax=3, node_cap=10_000, K=16)
            self.assertEqual(row["discrepancy"], [])
            for a in row["arms"].values():
                self.assertFalse(a.get("below_baseline", False))
            ctl = pi.run_control(st, c, 1.0)
            self.assertEqual(ctl["status"], "infeasible")
            n += 1
        self.assertGreater(n, 0)

    def test_discrepancy_check_is_live(self):
        """A union below baseline on a cut labelled infeasible must be flagged."""
        lie = lambda ref, n, k: {"oracle_status": "infeasible", "oracle_exhausted": k}  # noqa: E731
        flagged = 0
        for st, rec, meta, ref in cuts_of(WASTEFUL, lie):
            c = pi.rebuild_cut(st, rec, meta)
            row = pi.run_arm(st, c, rec, meta, hmax=3, node_cap=10_000, K=16)
            if any(a.get("below_baseline") for a in row["arms"].values()):
                self.assertTrue(row["discrepancy"])
                flagged += 1
        self.assertGreater(flagged, 0)

    def test_selectors_see_identical_inputs_and_exact_not_worse(self):
        for st, rec, meta, _ in cuts_of(WASTEFUL, truthful) + cuts_of(OPTIMAL, truthful):
            c = pi.rebuild_cut(st, rec, meta)
            row = pi.run_arm(st, c, rec, meta, hmax=2, node_cap=10_000, K=4)
            for fam in ("shortest", "helper_div", "shortest+b", "helper_div+b"):
                g, e = row["arms"][f"{fam}/greedy"], row["arms"][f"{fam}/exact"]
                self.assertEqual(g["plans"], e["plans"])
                if g["cost"] is not None:
                    self.assertLessEqual(e["cost"], g["cost"])
            # with the baseline plan added, a union never exceeds the baseline under exact
            for fam in ("shortest+b", "helper_div+b"):
                self.assertLessEqual(row["arms"][f"{fam}/exact"]["cost"], meta["baseline_writes"])

    def test_hmax_above_two_same_plans_at_small_cap(self):
        """Plans are recorded only at visited nodes: below |layer 1| + 1 nodes hmax 3 adds nothing."""
        S, limit = [1, 2, 3], 100
        for goal in (12, 13, 25):
            a = pi.generate(S, [goal], limit, 2, 5)[goal]
            b = pi.generate(S, [goal], limit, 3, 5)[goal]
            self.assertEqual(a["plans"], b["plans"])


@unittest.skipUnless(Path("/home/user/wt/exchange/u4_cuts_v1.jsonl").exists()
                     and (ROOT / "data/puzzles.csv").exists(), "exchange or data missing")
class TestExchange(unittest.TestCase):
    def test_exchange_validates(self):
        pairs = pi.load_exchange("/home/user/wt/exchange/u4_cuts_v1.jsonl",
                                 "/home/user/wt/exchange/u4_cuts_meta.jsonl")
        self.assertEqual(len(pairs), 569)
        st_unknown = [m for _, m in pairs if m["oracle_status"] == "unknown"]
        self.assertEqual(len(st_unknown), 193)
        self.assertTrue(all(m["oracle_exhausted"] == 1 and m["k"] == 2 for m in st_unknown))


if __name__ == "__main__":
    unittest.main()
