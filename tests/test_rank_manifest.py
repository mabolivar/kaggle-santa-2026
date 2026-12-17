import copy
import unittest
from pathlib import Path

from santa import rank_manifest as rm
from santa.io import load_puzzles
from santa.pulse_sbalt import construct_alt
from santa.split_beam import construct

DATA = Path(__file__).resolve().parents[1] / "data" / "practice_puzzles.csv"


def _defs(pool):
    return [(v, *d) for v, d in sorted(pool.defs.items(), key=lambda kv: pool.pos[kv[0]])]


@unittest.skipUnless(DATA.exists(), "practice data not present")
class LoopMirror(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        prac = load_puzzles(DATA)
        cls.small = [p for p in prac if p.family == "tiny"][:3] + [p for p in prac if p.family == "shared"][:1]

    def test_anchor_equals_split_beam_construct(self):
        for p in self.small:
            a, _, _ = rm.run_loop(p, K=128, nalt=1)
            self.assertEqual(_defs(a), _defs(construct(p, 128)), p.id)

    def test_exact_equals_construct_alt(self):
        for p in self.small[:3]:
            a, _, _ = rm.run_loop(p, K=128, nalt=8, mode="exact", window=3)
            self.assertEqual(_defs(a), _defs(construct_alt(p, 128, nalt=8, mode="exact", window=3)), p.id)

    def test_snapshot_replay_and_zero_intervention_fork(self):
        p = self.small[-1]
        full, _, _ = rm.run_loop(p, K=128, nalt=1)
        seen = []
        rm.run_loop(p, K=128, nalt=1, hook=lambda d: seen.append(rm.state_hash(d.pool, d.rem)))
        self.assertGreater(len(seen), 0)
        for d in rm.pilot_state_indices(len(seen)):
            snap = rm.snapshot_at(p, d)
            self.assertEqual(snap["state"], seen[d])
            self.assertEqual(rm.snapshot_at(p, d)["state"], snap["state"])          # deterministic
            fork = rm.continue_from(p, snap)                                          # no forced action
            self.assertEqual(_defs(fork), _defs(full))
            forced = rm.continue_from(p, snap, forced={"steps": snap["dec"].steps})   # force the anchor itself
            self.assertEqual(_defs(forced), _defs(full))
            self.assertEqual(snap["state"], rm.state_hash(snap["pool"], snap["rem"]))  # fork did not mutate


class Schema(unittest.TestCase):
    def base(self, **kw):
        r = dict(manifest="m", puzzle="p", split="train", policy="u7", iteration=0, state="s", task="plan",
                 action="a", candidates="c", witness=None, features=[1, 2], teacher="R3", scope="fixed_lists",
                 units="window_writes", lb=5, ub=5, status="optimal", continuation="window3", cpu_s=0.1,
                 seed=0, verified=True)
        r.update(kw)
        return r

    def test_valid_and_invalid(self):
        rm.make_row(**self.base())
        with self.assertRaises(ValueError):
            rm.make_row(**self.base(lb=6))
        with self.assertRaises(ValueError):
            rm.make_row(**self.base(status="optimal", lb=4))
        with self.assertRaises(ValueError):
            rm.make_row(**self.base(status="observed", lb=4, ub=9))
        with self.assertRaises(ValueError):
            rm.make_row(**self.base(status="unknown", lb=4, ub=None))
        rm.make_row(**self.base(status="unknown", lb=4, ub=None, lb_source="cardinality"))
        with self.assertRaises(ValueError):
            rm.make_row(**{k: v for k, v in self.base().items() if k != "scope"})

    def test_preferences(self):
        a = rm.make_row(**self.base(action="a", status="bounded", lb=35, ub=39))
        b = rm.make_row(**self.base(action="b", status="bounded", lb=42, ub=45))
        c = rm.make_row(**self.base(action="c", status="bounded", lb=37, ub=41))
        self.assertEqual(rm.strict_preference(a, b), -1)
        self.assertEqual(rm.strict_preference(b, a), 1)
        self.assertIsNone(rm.strict_preference(a, c))                   # overlapping -> abstain
        o = rm.make_row(**self.base(action="o", status="observed", lb=None, ub=30))
        self.assertIsNone(rm.strict_preference(o, b))                   # observed never certifies
        t1 = rm.make_row(**self.base(action="t1"))
        t2 = rm.make_row(**self.base(action="t2"))
        self.assertEqual(rm.strict_preference(t1, t2), 0)
        with self.assertRaises(ValueError):
            rm.strict_preference(a, rm.make_row(**self.base(action="z", teacher="R2", status="bounded", lb=1, ub=2)))

    def test_hash_canonical(self):
        self.assertEqual(rm.chash({"b": [1, 2], "a": {3, 1}}), rm.chash({"a": [1, 3], "b": (1, 2)}))
        self.assertEqual(rm.pilot_state_indices(8), [1, 3, 5, 7])
        self.assertEqual(rm.pilot_state_indices(2), [0, 1])
        self.assertEqual(rm.pilot_state_indices(0), [])


if __name__ == "__main__":
    unittest.main()
