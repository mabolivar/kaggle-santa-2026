"""Fixed early join beside the matched beam (owner comments 7859039950 and 7859234326 on #1)."""
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]

from santa.a2_search import CpuConstructor, run_matched_beam  # noqa: E402
from santa.arithmetic import pair_results  # noqa: E402
from santa.early_join import (JoinState, _new_values, forward_probe,  # noqa: E402
                              run_arm, run_matched_beam_join)
from santa.io import Puzzle  # noqa: E402
from santa.target_pulse import Node  # noqa: E402
from santa.verify import check_program  # noqa: E402


def _legal(step, L, limit):
    v, op, a, b = step
    assert a in L and b in L, step
    assert any(r.result == v and r.op == op for r in pair_results(a, b, limit)), step


def _replay(starts, steps, limit):
    L = set(starts)
    for s in steps:
        _legal(s, L, limit)
        L.add(s[0])
    return L


def _closure(L, R, limit):
    L = set(L)
    while True:
        new = {r.result for x in L for y in L for r in pair_results(x, y, limit)}
        add = (R - L) & new
        if not add:
            return L
        L |= add


def test_new_values_match_pair_results():
    rng = random.Random(3)
    for _ in range(300):
        lim = rng.randint(20, 500)
        L = set(rng.sample(range(1, lim + 1), rng.randint(1, 6)))
        news = _new_values(L, lim)
        ref = {r.result for x in L for y in L for r in pair_results(x, y, lim)} - L
        assert set(news) == ref
        for v, s in news.items():
            assert s[0] == v
            _legal(s, L, lim)


def test_probe_witness_legal_and_exhaustive_to_one_helper():
    """Witnesses replay legally and cover R with |R| + h writes. Level 0 and level 1 are
    exhaustive, so a cover with at most one helper is never missed (brute force)."""
    rng = random.Random(7)
    seen = Counter()
    for _ in range(400):
        lim = rng.randint(50, 600)
        S = set(rng.sample(range(1, 12), rng.randint(2, 4)))
        R = set(rng.sample(range(1, min(lim, 200)), rng.randint(1, 4))) - S
        if not R:
            continue
        steps, h, status = forward_probe(S, R, lim)
        L0 = _closure(S, R, lim)
        if R <= L0:
            ref = 0
        elif any(R <= _closure(L0 | {v}, R, lim)
                 for v in {r.result for x in L0 for y in L0 for r in pair_results(x, y, lim)} - L0):
            ref = 1
        else:
            ref = None
        if ref is not None:
            assert status == "covered" and h == ref, (S, R, lim)
        else:
            assert status != "covered" or h == 2
        if status == "covered":
            L = _replay(S, steps, lim)
            assert R <= L and len(steps) == len(R) + h
        seen[status, h] += 1
    assert seen["covered", 0] and seen["covered", 1] and seen["covered", 2]


def test_probe_timeout():
    clock = iter(range(100)).__next__
    assert forward_probe({2, 3}, {997, 991}, 10**6, deadline=0, clock=lambda: clock())[2] \
        == "timeout"


def _puzzle():
    return Puzzle("ej_test", (3, 5, 7), (1234, 4321, 999, 2026), 10**6, registers=48)


class _Steps(CpuConstructor):
    """Deterministic clock for the control test: stop after a fixed number of checks."""

    def __init__(self, p, n, **kw):
        super().__init__(p, 1e9, **kw)
        self.left = n

    def out_of_time(self):
        self.left -= 1
        return self.left < 0


def test_control_is_the_matched_beam():
    p = _puzzle()
    out = []
    for fn in (run_matched_beam, run_matched_beam_join):
        c = _Steps(p, 400, theta=4, cap=40, look=2, K=3, join=0, stats=Counter())
        c.calibrate()
        fn(c)
        out.append((c.best, dict(c.stats)))
    assert out[0] == out[1]


def test_join_state_accounting_and_join_replays():
    p = Puzzle("ej_join", (3, 5, 7), (143, 24, 5000), 10**6, registers=48)
    c = CpuConstructor(p, 30.0, theta=4, cap=40, look=2, K=3, join=0, stats=Counter())
    c.calibrate()
    c.best = None                                           # any verified join improves
    big = Node(frozenset({5000, 50}), 3, None, 1)
    tiny = Node(frozenset({11, 13, 5000 // 8, 8}), 4,
                (None, ((143, "*", 13, 11), (24, "+", 13, 11), (5000, "*", 625, 8))), 1)
    js = JoinState()
    js.layer(c, [big], 1)                                   # no discard
    js.layer(c, [big, big], 1)                              # max(D) > 1,024
    assert js.st["no_discard"] == 1 and js.st["ineligible"] == 1
    js.layer(c, [big, tiny], 1)
    js.layer(c, [big, tiny], 1)                             # same D again
    assert js.st["eligible_layers"] == 2 and js.st["probes"] == 1 and js.st["dup_skips"] == 1
    assert js.st["probe_covered"] == 1 and js.st["completions"] == 1
    assert js.st["verified_improvements"] == 1 and js.events
    assert check_program(p, c.best) == len(c.best)
    js2 = JoinState(allowance=0.0)
    js2.layer(c, [big, Node(frozenset({11, 17}), 1, None, 1)], 1)
    assert js2.st["budget_skips"] == 1 and js2.st["probes"] == 0


def test_arms_replay_and_record():
    p = _puzzle()
    for arm in ("beam", "beam_join"):
        prog, rec = run_arm(p, arm, 2.0)
        assert check_program(p, prog) == rec["U"] <= rec["seed_U"]
        assert rec["cpu_s"] < 2.0 + 0.5
        if arm == "beam_join":
            j = rec["join"]
            assert j["join_cpu_s"] <= 3.0 + 0.05
            assert j["stats"]["layers"] > 0
