import copy
import json
import random
import unittest
from pathlib import Path

from santa import rank_manifest as rm
from santa import rank_physical as rp
from santa.io import Puzzle, load_puzzles
from santa.path_relinking import closure, emit
from santa.verify import InvalidProgram, check_program

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "practice_puzzles.csv"
MAN = ROOT / "docs" / "plans" / "rank_manifest.json"


def chain_defs(k):
    """values 2..k+1, v = (v-1) + 1: a chain that only ever needs the start and one running value."""
    defs, order = {}, []
    for v in range(2, k + 2):
        defs[v] = ("+", v - 1, 1)
        order.append(v)
    return defs, order


class PeakLive(unittest.TestCase):
    def test_peak_matches_emit_random(self):
        rng = random.Random(0)
        n_checked = 0
        for trial in range(300):
            starts = (1, 2)
            vals = [1, 2]
            defs, order = {}, []
            for _ in range(rng.randint(3, 25)):
                a, b = rng.choice(vals), rng.choice(vals)
                v = a + b
                if v in defs or v in starts:
                    continue
                defs[v] = ("+", a, b)
                order.append(v)
                vals.append(v)
            if not order:
                continue
            targets = tuple(rng.sample(order, min(len(order), rng.randint(1, 5))))
            needed = closure(defs, list(targets), set(starts))
            nd = {v: defs[v] for v in needed}
            for n in range(2, 12):
                p = Puzzle(id="r", starting_values=starts, targets=targets, value_limit=10**9, registers=n)
                prog = emit(p, nd, needed)
                self.assertEqual(rp.peak_live(p, nd, needed) <= n, prog is not None, (trial, n))
                if prog is not None:
                    check_program(p, prog)
                n_checked += 1
        self.assertGreater(n_checked, 1000)

    def test_below_cap_and_forced_pressure(self):
        starts = (1, 1000)
        defs = {2000: ("+", 1000, 1000), 3000: ("+", 2000, 1000), 4000: ("+", 3000, 1000),
                1001: ("+", 1000, 1), 2001: ("+", 2000, 1), 3001: ("+", 3000, 1), 4001: ("+", 4000, 1),
                3002: ("+", 1001, 2001), 7003: ("+", 3002, 4001), 10004: ("+", 7003, 3001)}
        order = [2000, 3000, 4000, 1001, 2001, 3001, 4001, 3002, 7003, 10004]
        pos = {v: i for i, v in enumerate(order)}
        p = Puzzle(id="t", starting_values=starts, targets=(10004,), value_limit=10**9, registers=48)
        pk = rp.peak_live(p, defs, order)
        self.assertLess(pk, 48)                                      # below cap: exact fit, no overhead
        rep = rp.squeeze_report(p, defs, pos)
        self.assertTrue(rep["valid"] and rep["exact_fit"])
        self.assertEqual((rep["physical"], rep["extra"], rep["rebuilds"]), (rep["closure"], 0, 0))
        tight = rp.with_registers(p, pk - 1)                         # forced pressure
        self.assertIsNone(emit(tight, defs, order))
        rep2 = rp.squeeze_report(tight, defs, pos)
        self.assertGreaterEqual(rep2["peak_min"], 1)
        if rep2["valid"]:
            check_program(tight, rep2["prog"])
            self.assertEqual(rep2["extra"], rep2["physical"] - rep2["closure"])
            if not rep2["exact_fit"]:
                self.assertGreater(rep2["physical"], rep2["closure"])
                self.assertGreater(rep2["rebuilds"], 0)

    def test_overwrite_last_use_operand(self):
        defs, order = chain_defs(10)
        p = Puzzle(id="c", starting_values=(1,), targets=(11,), value_limit=10**6, registers=2)
        self.assertEqual(rp.peak_live(p, defs, order), 2)
        prog = emit(p, defs, order)
        self.assertIsNotNone(prog)
        check_program(p, prog)
        self.assertTrue(any(ins[3] == ins[1] for ins in prog[1:]))  # dest reuses the dying operand's register

    def test_invalid_schedules(self):
        p = Puzzle(id="i", starting_values=(1,), targets=(5,), value_limit=100, registers=2)
        rep = rp.squeeze_report(p, {5: ("+", 4, 1)}, {5: 0})         # 4 undefined: no closure, invalid
        self.assertFalse(rep["valid"])
        self.assertIsNone(rep["physical"])
        with self.assertRaises(InvalidProgram):                       # overwrote an operand still needed
            check_program(Puzzle(id="i", starting_values=(1, 2), targets=(3, 4), value_limit=100, registers=2),
                          [("+", 0, 1, 0), ("+", 0, 1, 1)])

    def test_rebuild_count(self):
        p = Puzzle(id="b", starting_values=(1,), targets=(3,), value_limit=100, registers=2)
        self.assertEqual(rp.rebuilds(p, [("+", 0, 0, 1), ("+", 0, 0, 1), ("+", 0, 1, 1)]), 1)

    def test_rules(self):
        c = [("anchor", {"new_writes": 3, "prefix_peak_after": 30}), ("u7", {"new_writes": 2, "prefix_peak_after": 31})]
        self.assertEqual(rp.virtual_choice(c), "u7")
        self.assertEqual(rp.pressure_choice(c), "anchor")
        c = [("anchor", {"new_writes": 3, "prefix_peak_after": 45}), ("u7", {"new_writes": 4, "prefix_peak_after": 44})]
        self.assertEqual(rp.pressure_choice(c), "u7")


@unittest.skipUnless(DATA.exists() and MAN.exists(), "practice data not present")
class Candidates(unittest.TestCase):
    def test_alternate_definitions_and_u7_mirror(self):
        s = json.loads(MAN.read_text())["splits"]
        prac = {p.id: p for p in load_puzzles(DATA)}
        excl = set(s["pilot_train"]) | set(s["pilot_val"])
        pid = next(i for i in s["train_pool"] if i not in excl and prac[i].family == "shared")
        p = prac[pid]                                                   # development puzzle, never a pilot id
        seen = []
        rm.run_loop(p, K=128, nalt=1, hook=lambda d: seen.append(d.index))
        for d in rm.pilot_state_indices(len(seen))[:2]:
            snap = rm.snapshot_at(p, d)
            before = snap["state"]
            cands, info = rp.candidate_actions(snap["dec"])
            hashes = [rm.chash(c[2]) for c in cands]
            self.assertEqual(len(hashes), len(set(hashes)))
            self.assertEqual(cands[0][0], "anchor")
            u7 = {c[0]: c[1] for c in cands}[info["alias"]["u7"]]
            pa, ra, _ = rm.run_loop(p, pool=copy.deepcopy(snap["pool"]), rem=set(snap["rem"]), start_index=d,
                                    nalt=8, mode="exact", window=3, stop_at=d + 1)
            first = {"x": True}

            def h(dec):
                if first["x"]:
                    first["x"] = False
                    return u7
                return None
            pb, rb, _ = rm.run_loop(p, pool=copy.deepcopy(snap["pool"]), rem=set(snap["rem"]), start_index=d,
                                    nalt=1, hook=h, stop_at=d + 1)
            self.assertEqual(rm.state_hash(pa, ra), rm.state_hash(pb, rb))
            for _, _, adefs in cands:
                self.assertEqual(rp.features(p, snap["pool"], snap["rem"], adefs)["new_writes"], len(adefs))
            self.assertEqual(rm.state_hash(snap["pool"], snap["rem"]), before)


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(DATA.exists() and MAN.exists(), "practice data not present")
class OnlineContract(unittest.TestCase):
    def test_candidates_phi_and_base_reproduce_control(self):
        s = json.loads(MAN.read_text())["splits"]
        prac = {p.id: p for p in load_puzzles(DATA)}
        excl = set(s["pilot_train"]) | set(s["pilot_val"])
        pid = next(i for i in s["train_pool"] if i not in excl and prac[i].family == "shared")
        p = prac[pid]
        full, _, _ = rm.run_loop(p, K=128, nalt=1)
        seen = {}

        def hook(dec):
            if dec.index in (2, 5):
                acts, phi, base = rp.candidates(dec)
                cands, _ = rp.candidate_actions(dec)
                # phi equals the row features (same function, same state), fixed length
                self.assertEqual(phi, [[rp.features(p, dec.pool, dec.rem, ad)[n] for n in rp.FEATURE_NAMES]
                                       for _, _, ad in cands])
                self.assertTrue(all(len(f) == len(rp.FEATURE_NAMES) for f in phi))
                seen[dec.index] = (rm.state_hash(dec.pool, dec.rem), acts[min(range(len(base)), key=base.__getitem__)])
                return seen[dec.index][1]                       # follow argmin(base) = control
            return None
        ctl, _, _ = rm.run_loop(p, K=128, nalt=1, hook=hook)
        self.assertEqual(len(seen), 2)
        defs = lambda pool: [(v, *d) for v, d in sorted(pool.defs.items(), key=lambda kv: pool.pos[kv[0]])]
        self.assertEqual(defs(ctl), defs(full))


ROWS = ROOT / "docs" / "plans" / "rank_physical-data" / "rows.jsonl"


@unittest.skipUnless(DATA.exists() and ROWS.exists(), "practice data or committed rows not present")
class RowsReplay(unittest.TestCase):
    def test_candidates_phi_equals_committed_rows_by_state_hash(self):
        pid = "practice_0094"                      # a pilot puzzle with all four states forked (cheap: ~5 s)
        rows = [r for r in rm.read_rows(ROWS) if r["puzzle"] == pid]
        by = {}
        for r in rows:
            by.setdefault(r["state"], []).append(r)
        p = next(x for x in load_puzzles(DATA) if x.id == pid)
        hit = []

        def hook(dec):
            h = rm.state_hash(dec.pool, dec.rem)
            if h in by:
                acts, phi, base = rp.candidates(dec)
                rr = sorted(by[h], key=lambda r: r["base"])
                self.assertEqual([r["base"] for r in rr], base)
                self.assertEqual([r["features"] for r in rr], phi)
                self.assertEqual([r["action"] for r in rr],
                                 [rm.chash(rm.action_defs(dec.pool, **({"steps": a["steps"]} if "steps" in a
                                                                       else {"defs": a["defs"]}))) for a in acts])
                hit.append(h)
            return None
        rm.run_loop(p, K=128, nalt=1, hook=hook)
        self.assertEqual(sorted(hit), sorted(by))
