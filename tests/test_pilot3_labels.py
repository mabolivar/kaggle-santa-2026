"""D3 tests (isolated venv): repricing the teacher.  Cheap puzzle practice_0038 with early decision rounds."""
import numpy as np
import pytest

from santa import pilot3_labels as pl
from santa import santa_dagger_pilot as sd
from santa.io import load_puzzles

P = {p.id: p for p in load_puzzles("data/practice_puzzles.csv")}
PUZ = P["practice_0038"]
CTRL = (1, 2, 3)


def sim():
    return sd.Sim(ctrl=CTRL)


def test_decide_strict_and_tie_to_anchor():
    assert pl.decide([10, 10]) == 0
    assert pl.decide([10, 9]) == 1
    assert pl.decide([9, 10]) == 0
    assert pl.decide([10, None]) == 0 and pl.decide([None, 10]) == 1     # missing witness loses, never ties
    with pytest.raises(pl.MissingWitness):
        pl.decide([None, None])


def test_old_replay_equals_old_expert_and_both_alternatives_replayed():
    s = sim()
    node = s.root(PUZ)
    old = sd.Expert(sd.Sim(ctrl=CTRL)).label(sd.Sim(ctrl=CTRL).root(PUZ))
    out = pl.Repricer(s).label(node)
    assert out["squeeze"]["v"] == old["v"] and out["squeeze"]["a"] == old["a"]
    assert len(out["end_keys"]) == 2 and out["end_keys"][0][0] == 0 and out["end_keys"][1][0] == 1   # both alternatives
    for v in out["r8"]["v"]:
        assert v is not None
    assert all(r8 <= sq for r8, sq in zip(out["r8"]["v"], out["squeeze"]["v"]))      # schedule_squeeze never longer


def test_equal_virtual_different_physical_uses_physical(monkeypatch):
    s = sim()
    node = s.root(PUZ)
    vals = {"squeeze": [20, 20], "r8": [20, 19]}

    def fake(puzzle, pool, which):
        # same virtual cost for the alternative leaves is irrelevant: only the allocator's physical length counts
        fake.n = {"squeeze": 0, "r8": 0} if not hasattr(fake, "n") else fake.n
        i = fake.n[which]
        fake.n[which] += 1
        return {"len": vals[which][i % 2], "error": None, "cpu": 0.0}

    monkeypatch.setattr(pl, "allocate", fake)
    out = pl.Repricer(s).label(node)
    assert out["squeeze"]["a"] == 0 and out["r8"]["a"] == 1       # a strict reversal driven by physical length only


def test_missing_witness_in_one_or_both_alternatives(monkeypatch):
    s = sim()
    node = s.root(PUZ)
    seq = {"squeeze": iter([10, 10]), "r8": iter([None, 12])}
    monkeypatch.setattr(pl, "allocate", lambda p, pool, w: {"len": next(seq[w]), "error": None, "cpu": 0.0})
    out = pl.Repricer(s).label(node)
    assert out["squeeze"]["a"] == 0 and out["r8"]["a"] == 1       # anchor lacks a witness -> the verified action wins
    s2 = sim()
    monkeypatch.setattr(pl, "allocate", lambda p, pool, w: {"len": None if w == "r8" else 7, "error": "x", "cpu": 0.0})
    out = pl.Repricer(s2).label(s2.root(PUZ))
    assert out["r8"]["a"] is None and "error" in out["r8"] and out["squeeze"]["a"] == 0


def test_deterministic_and_allocator_in_cache_keys():
    r1, r2 = pl.Repricer(sim()), pl.Repricer(sim())
    a = r1.label(r1.sim.root(PUZ))
    b = r2.label(r2.sim.root(PUZ))
    for w in pl.ALLOCATORS:
        assert a[w]["v"] == b[w]["v"] and a[w]["a"] == b[w]["a"]
    again = r1.label(r1.sim.root(PUZ))
    assert again["hit"] is True
    assert all(any(pl.ALLOCATOR_ID[w] in k for k in r1.leaf_cache) for w in pl.ALLOCATORS)
    assert pl.ALLOCATOR_ID["squeeze"] != pl.ALLOCATOR_ID["r8"]
    assert all(isinstance(k[3], tuple) and set(k[3]) == {pl.ALLOCATOR_ID[w] for w in pl.ALLOCATORS} for k in r1.cache)


def test_reconstruct_matches_and_reports_mismatch():
    s = sim()
    root = s.root(PUZ)
    n = pl.reconstruct(s, PUZ, (), root.shash, root.obs)
    assert n is root
    ch = pl.reconstruct(s, PUZ, (0,), s.child(root, 0).shash, s.child(root, 0).obs) if not s.child(root, 0).terminal else None
    with pytest.raises(pl.Unreconstructible):
        pl.reconstruct(s, PUZ, (), "deadbeefdeadbeef", root.obs)
    with pytest.raises(pl.Unreconstructible):
        pl.reconstruct(s, PUZ, (), root.shash, np.asarray(root.obs) + 0.5)
    with pytest.raises(pl.Unreconstructible):
        pl.reconstruct(s, PUZ, (0, 0, 0, 0, 0, 0), "x", None)      # walks past the last decision
