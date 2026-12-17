import copy
import unittest
from pathlib import Path

from santa import rank_groups as rg
from santa import rank_manifest as rm
from santa.io import load_puzzles

DATA = Path(__file__).resolve().parents[1] / "data" / "practice_puzzles.csv"


def ev(plans, order, starts=(1, 2, 5, 7), limit=10**6):
    pool, puzzle = rg.toy_pool(starts, limit, plans)
    return rg.group_eval(pool, puzzle, order, rg.toy_lists(plans), state="toy")


class Synthetic(unittest.TestCase):
    def test_shared_vs_independent(self):
        # i=17 and j=18 can share helpers 4 (=2*2) and 16 (=4*4); k=14 is independent (one write).
        plans = {17: [[(10, "*", 2, 5), (17, "+", 10, 7)], [(4, "*", 2, 2), (16, "*", 4, 4), (17, "+", 16, 1)]],
                 18: [[(4, "*", 2, 2), (16, "*", 4, 4), (18, "+", 16, 2)]],
                 14: [[(14, "*", 2, 7)]]}
        r = ev(plans, [17, 14, 18])
        self.assertEqual(r["single"][17]["cost"], 2)
        self.assertEqual(r["pair_cost"]["17,18"], 4)          # 4,16,17,18 vs 2+3
        self.assertEqual(r["pair_cost"]["17,14"], 3)          # independent: no affinity
        (t,) = r["triples"]
        self.assertEqual(t["aff"], [0, 1, 0])
        self.assertEqual(t["local_savings"], 1)
        self.assertFalse(t["first_is_anchor"])               # sharing changes i's committed plan
        self.assertEqual(t["pin_minus_free"], 1)

    def test_equal_cost_partners_tie_to_price_order(self):
        # partners 18 and 19 offer identical sharing with i; 14, 21 are independent: ties -> price order.
        sh = [(4, "*", 2, 2), (16, "*", 4, 4)]
        plans = {17: [[(10, "*", 2, 5), (17, "+", 10, 7)], sh + [(17, "+", 16, 1)]],
                 14: [[(14, "*", 2, 7)]], 21: [[(3, "+", 1, 2), (21, "*", 3, 7)]],
                 18: [sh + [(18, "+", 16, 2)]], 23: [sh + [(23, "+", 16, 7)]]}
        r = ev(plans, [17, 14, 21, 18, 23])
        best = r["triples"][r["choice"]["pairaff"]]
        self.assertEqual(best["partners"], [18, 23])          # the only pair sharing with i AND each other
        bi = r["triples"][r["choice"]["pairaff_i"]]
        self.assertEqual(sum(bi["aff"][:2]), 2)
        self.assertEqual(r["triples"][r["choice"]["u7"]]["partners"], [14, 21])
        # ties among equal-scoring triples resolve to the lexicographically smallest price ranks
        r2 = ev({17: plans[17], 18: plans[18], 23: plans[23], 14: plans[14]}, [17, 14, 18, 23])
        self.assertEqual(r2["triples"][r2["choice"]["pairaff_i"]]["partners"], [18, 23])
        self.assertEqual(r2["triples"][r2["choice"]["teacher"]]["partners"], [18, 23])

    def test_pairwise_affinity_misses_three_way_reuse(self):
        # each goal: private 2-write plan, or 3-write plan through shared helpers 4, 16.
        sh = [(4, "*", 2, 2), (16, "*", 4, 4)]
        plans = {17: [[(10, "*", 2, 5), (17, "+", 10, 7)], sh + [(17, "+", 16, 1)]],
                 14: [[(14, "*", 2, 7)]],
                 18: [[(9, "+", 2, 7), (18, "*", 9, 2)], sh + [(18, "+", 16, 2)]],
                 23: [[(25, "*", 5, 5), (23, "-", 25, 2)], sh + [(23, "+", 16, 7)]]}
        r = ev(plans, [17, 14, 18, 23])
        for g in (17, 18, 23):
            self.assertEqual(r["single"][g]["cost"], 2)
        self.assertEqual(r["pair_cost"]["17,18"], 4)          # pairwise: no gain
        tri = {tuple(t["partners"]): t for t in r["triples"]}
        self.assertEqual(tri[(18, 23)]["aff"], [0, 0, 0])
        self.assertEqual(tri[(18, 23)]["joint"], 5)           # 4,16 + three finals < 6
        self.assertEqual(tri[(18, 23)]["local_savings"], 1)
        # pair-affinity sees all-zero scores and falls back to price order (U7's pair); the teacher does not
        self.assertEqual(r["triples"][r["choice"]["pairaff"]]["partners"], [14, 18])
        self.assertEqual(r["triples"][r["choice"]["teacher"]]["partners"], [18, 23])
        self.assertTrue(r["triples"][r["choice"]["pairaff"]]["first_is_anchor"])
        self.assertFalse(r["triples"][r["choice"]["teacher"]]["first_is_anchor"])
        self.assertEqual(r["n_distinct"], 2)

    def test_random_rule_deterministic_and_fallback(self):
        plans = {17: [[(10, "*", 2, 5), (17, "+", 10, 7)]], 14: [[(14, "*", 2, 7)]],
                 18: [[(9, "+", 2, 7), (18, "*", 9, 2)]], 23: [[(25, "*", 5, 5), (23, "-", 25, 2)]]}
        a, b = ev(plans, [17, 14, 18, 23]), ev(plans, [17, 14, 18, 23])
        self.assertEqual(a["choice"]["random"], b["choice"]["random"])
        one = ev({17: plans[17], 14: plans[14]}, [17, 14])       # < 2 partners: no triples, original control
        self.assertEqual(one["triples"], [])
        self.assertEqual(one["choice"], {})


@unittest.skipUnless(DATA.exists(), "practice data not present")
class OnPuzzle(unittest.TestCase):
    def test_original_triple_equals_u7_commitment(self):
        prac = load_puzzles(DATA)
        p = [x for x in prac if x.family == "shared"][0]
        seen = []
        rm.run_loop(p, K=128, nalt=1, hook=lambda d: seen.append(d.index))
        checked = 0
        for d in rm.pilot_state_indices(len(seen))[:2]:
            snap = rm.snapshot_at(p, d)
            dec = snap["dec"]
            res = rg.evaluate_state(snap["pool"], p, dec.t, dec.steps, dec.prices, snap["state"])
            self.assertEqual(snap["state"], rm.state_hash(snap["pool"], snap["rem"]))   # untouched
            if not res["triples"]:
                continue
            u7 = res["triples"][res["choice"]["u7"]]
            base = len(snap["pool"].defs)
            pool = copy.deepcopy(snap["pool"])
            out, _, _ = rm.run_loop(p, K=128, nalt=8, mode="exact", window=3, pool=pool, rem=set(snap["rem"]),
                                    start_index=d, stop_at=d + 1)
            got = [[v, *out.defs[v]] for v in sorted(out.defs, key=out.pos.get)][base: base + len(u7["first"])]
            self.assertEqual(got, u7["first"])
            checked += 1
        self.assertGreater(checked, 0)

    def test_candidates_contract(self):
        """phi from candidates(dec) equals the published row features at the same state hash; argmin(base)
        forced reproduces U7's own first commitment definition for definition."""
        import json
        prac = {x.id: x for x in load_puzzles(DATA)}
        p = prac["practice_0038"]                       # pilot TRAIN puzzle, cheap
        rows_path = Path(__file__).resolve().parents[1] / "docs/plans/rank_groups-data/rank_groups_rows_v1.jsonl"
        rows = [json.loads(l) for l in open(rows_path)] if rows_path.exists() else []
        checked = 0
        for d in (1, 3):
            snap = rm.snapshot_at(p, d)
            dec = snap["dec"]
            actions, phi, base = rg.candidates(dec)
            self.assertEqual(len({len(f) for f in phi}), 1)
            self.assertEqual(len(phi[0]), len(rg.FEATURES))
            if actions == [None]:
                continue
            ctrl = min(range(len(base)), key=base.__getitem__)
            forced = rm.continue_from(p, snap, forced=actions[ctrl], stop_at=d + 1)
            pool = copy.deepcopy(snap["pool"])
            base_n = len(pool.defs)
            u7, _, _ = rm.run_loop(p, K=128, nalt=8, mode="exact", window=3, pool=pool, rem=set(snap["rem"]),
                                   start_index=d, stop_at=d + 1)
            n = len(rm.action_defs(snap["pool"], **({"steps": actions[ctrl]["steps"]} if "steps" in actions[ctrl]
                                                     else {"defs": actions[ctrl]["defs"]})))
            got = [[v, *u7.defs[v]] for v in sorted(u7.defs, key=u7.pos.get)][base_n: base_n + n]
            want = [[v, *forced.defs[v]] for v in sorted(forced.defs, key=forced.pos.get)][base_n: base_n + n]
            self.assertEqual(got, want)
            mine = [r for r in rows if r["state"] == snap["state"] and r["scope"] == "fixed_lists"]
            if mine:
                self.assertEqual(sorted((r["base"], r["features"]) for r in mine), sorted(zip(base, phi)))
                checked += 1
        if rows:
            self.assertGreater(checked, 0)

    def test_argmin_base_policy_reproduces_u7_program(self):
        """Forcing argmin(base) of candidates(dec) at EVERY decision round rebuilds construct_alt's program."""
        from santa.pulse_sbalt import construct_alt
        prac = load_puzzles(DATA)
        ps = [x for x in prac if x.family == "tiny"][:2] + [x for x in prac if x.id == "practice_0038"]

        def hook(dec):
            actions, _, base = rg.candidates(dec)
            a = actions[min(range(len(base)), key=base.__getitem__)]
            return a                                   # None (fewer than 2 partners): U7's own window decides

        for p in ps:
            a, _, _ = rm.run_loop(p, K=128, nalt=8, mode="exact", window=3, hook=hook)
            b = construct_alt(p, 128, nalt=8, mode="exact", window=3)
            da = [(v, *d) for v, d in sorted(a.defs.items(), key=lambda kv: a.pos[kv[0]])]
            db = [(v, *d) for v, d in sorted(b.defs.items(), key=lambda kv: b.pos[kv[0]])]
            self.assertEqual(da, db, p.id)


if __name__ == "__main__":
    unittest.main()
