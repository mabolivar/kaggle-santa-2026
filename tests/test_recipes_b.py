"""Arm B recipes and the three-arm runner (owner comment 7859550127 on PR #1)."""
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]

from santa.io import Puzzle  # noqa: E402
from santa.recipes_b import GenB, run_arm3  # noqa: E402
from santa.target_pulse import Gen  # noqa: E402
from santa.verify import check_program  # noqa: E402

OPS = {"+": lambda x, y: x + y, "-": lambda x, y: x - y, "*": lambda x, y: x * y}


def _rand(rng):
    lim = 10 ** rng.randint(4, 9)
    S = tuple(sorted(set(rng.sample(range(1, 30), 3))))
    T = tuple(sorted(set(rng.randint(30, lim // 3) for _ in range(rng.randint(3, 8)))))
    p = Puzzle("x", S, T, lim, registers=48)
    D = frozenset(rng.sample(T, rng.randint(1, len(T))))
    return p, D


def test_without_extras_genb_is_gen():
    rng = random.Random(1)
    for _ in range(1500):
        p, D = _rand(rng)
        v = max(D)
        gb = GenB(p, 4, 40)
        gb._extra = lambda v, D: []
        assert Gen(p, 4, 40).cands(v, D) == gb.cands(v, D)


def test_extra_steps_legal_and_charged():
    rng = random.Random(2)
    used = set()
    for _ in range(1500):
        p, D = _rand(rng)
        v = max(D)
        S = set(p.starting_values)
        for sc, cost, fresh, steps in GenB(p, 4, 40).cands(v, D):
            have = {x for x in D | S if x < v}
            assert not set(fresh) & have and len(steps) == cost
            vals = have | set(fresh)
            for w, op, x, y in steps:
                assert x in vals and y in vals and 1 <= w <= p.value_limit
                assert OPS[op](x, y) == w
                vals.add(w)
            assert steps[-1][0] == v
            if len(steps) == 2 and steps[0][1] == "*" and steps[0][2] == steps[0][3]:
                used.add("square")
            if len(steps) == 2 and steps[0][1] == "+" and steps[0][2] in p.targets:
                used.add("tsum")
    assert used == {"square", "tsum"}


def test_examples():
    p = Puzzle("e", (2, 3), (1000, 1600, 2700, 4400), 10**6, registers=48)
    sq = [s for k, c, n, s in GenB(p, 4, 40)._extra(4400, frozenset(p.targets)) if k == "square"]
    assert ((4356, "*", 66, 66), (4400, "+", 4356, 44)) in sq
    assert ((4489, "*", 67, 67), (4400, "-", 4489, 89)) in sq
    ts = [s for k, c, n, s in GenB(p, 4, 40)._extra(4400, frozenset(p.targets)) if k == "tsum"]
    assert ts == [((4300, "+", 2700, 1600), (4400, "+", 4300, 100))]
    sq2 = [s for k, c, n, s in GenB(p, 4, 40)._extra(4356, frozenset({4356})) if k == "square"]
    assert ((4356, "*", 66, 66),) in sq2


def test_three_arms_replay():
    p = Puzzle("t3", (3, 5, 7), (1234, 4321, 999, 2026), 10**6, registers=48)
    seeds = {}
    for arm in ("A", "B", "C"):
        prog, rec = run_arm3(p, arm, 1.5)
        assert check_program(p, prog) == rec["U"] <= rec["seed_U"]
        assert check_program(p, [tuple(i) for i in rec["seed_program"]]) == rec["seed_U"]
        seeds[arm] = rec["seed_program"]
        assert ("join" in rec) == (arm == "C") and ("recipes_b" in rec) == (arm != "A")
    assert seeds["B"] == seeds["C"]
