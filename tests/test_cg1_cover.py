"""CG-1 fixtures: 98/102 overwrite cases against exhaustive search, LP signs, DP."""
import itertools
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from santa import cg1_cover as cg  # noqa: E402
from santa.io import Puzzle  # noqa: E402

OPS = cg.OPS


def _window(p, prog, s, e):
    states = cg._states(p, prog)
    live = cg._live(prog, p.registers)
    prod = {}
    for k in range(len(prog)):
        prod.setdefault(states[k + 1][prog[k][3]], []).append(k)
    return cg.analyse(p, prog, states, live, prod, s, e), states


def _stats():
    return {k: 0 for k in ("oracle_calls", "alloc_or_sim_fail", "feasible_cone", "feasible_oracle",
                           "proposals", "lp_solves", "priced_out", "masks_evaluated",
                           "feasible_masks")}


def _brute_min(nreg, init, keep, need, limit, max_len):
    """Shortest straight-line program from register state `init` that produces every value of
    `need` and ends with regs[r] == v for (r, v) in keep. Exhaustive with a counting prune."""
    memo = {}

    def rec(regs, seen, left):
        key = (tuple(regs), seen & frozenset(need), left)
        if key in memo:
            return memo[key]
        memo[key] = res = _rec(regs, seen, left)
        return res

    def _rec(regs, seen, left):
        miss = sum(1 for v in need if v not in seen) + sum(1 for r, v in keep if regs[r] != v)
        if miss == 0:
            return True
        if miss > left:
            return False
        for op in "+-*/":
            for i, j in itertools.product(range(nreg), repeat=2):
                a, b = regs[i], regs[j]
                if a is None or b is None or (op == "/" and a % b):
                    continue
                v = OPS[op](a, b)
                if v <= 0 or v > limit:
                    continue
                for d in range(nreg):
                    r2 = list(regs)
                    r2[d] = v
                    if rec(r2, seen | {v}, left - 1):
                        return True
        return False
    for L in range(max_len + 1):
        if rec(list(init), frozenset(), L):
            return L
    return None


def test_one_scratch_rejects_three_write_witness():
    # r0=10, r1=2 are read again by the suffix; r2 is the only scratch.
    p = Puzzle("fx_a", (10, 2), (98, 102, 12), 1000, registers=3)
    prog = [("*", 0, 0, 2), ("-", 2, 1, 2), ("*", 0, 0, 2), ("+", 2, 1, 2), ("+", 0, 1, 2)]
    w, states = _window(p, prog, 0, 4)
    assert w.P == [0, 1] and w.X == [2] and w.n == 2 and not w.slots
    assert cg.solve_window(p, prog, states, w, "adaptive", 1e18, _stats()) is None
    assert cg.solve_window(p, prog, states, w, "fixed", 1e18, _stats()) is None
    # ground truth: with 10 and 2 preserved, 3 writes are impossible and 4 suffice
    assert _brute_min(3, [10, 2, None], [(0, 10), (1, 2)], {98, 102}, 1000, 4) == 4


def test_live_slot_keeps_100_and_reuses_scratch():
    # 100 must stay in r2 for the suffix; r3 is scratch; the window recomputes 100 (4 writes).
    p = Puzzle("fx_b", (10, 2), (98, 102, 110), 1000, registers=4)
    prog = [("*", 0, 0, 3), ("-", 3, 1, 3), ("*", 0, 0, 2), ("+", 2, 1, 3), ("+", 2, 0, 3)]
    w, states = _window(p, prog, 0, 4)
    assert w.slots == [(2, 100)] and w.X == [3] and w.n == 3
    ins = cg.solve_window(p, prog, states, w, "adaptive", 1e18, _stats())
    assert ins is not None and len(ins) == 3
    assert _brute_min(4, [10, 2, None, None], [(0, 10), (2, 100)], {98, 102}, 1000, 3) == 3
    from santa.verify import check_program
    assert check_program(p, ins + prog[4:]) == 4


def test_lp_signs_owner_witness():
    # two separate two-write blocks, H = 4: prices (2, 2); a joint 3-write block prices at -1
    pi, val = cg.duals({0b01: (2, []), 0b10: (2, [])}, 4, 2)
    assert abs(val - 4) < 1e-7 and all(x >= -1e-9 for x in pi)
    assert abs(sum(pi) - 4) < 1e-7 and all(x <= 2 + 1e-7 for x in pi)
    assert abs((3 - sum(pi)) - (-1)) < 1e-7


def test_lp_dual_feasibility_and_strong_duality():
    wit = {0b001: (2, []), 0b011: (3, []), 0b110: (2, []), 0b111: (5, [])}
    H, n = 6, 3
    pi, val = cg.duals(wit, H, n)
    assert all(x >= -1e-9 for x in pi) and sum(pi) <= H + 1e-7
    for m, (c, _) in wit.items():
        assert sum(pi[b] for b in range(n) if m >> b & 1) <= c + 1e-7
    assert abs(sum(pi) - val) < 1e-7


def test_cover_dp_exhaustive():
    import random
    rng = random.Random(1)
    for _ in range(200):
        n = rng.randint(1, 4)
        k = rng.randint(1, min(8, (1 << n) - 1))
        wit = {m: (rng.randint(1, 6), []) for m in rng.sample(range(1, 1 << n), k)}
        cost, pieces = cg.cover_dp(wit, n)
        best = 10 ** 9
        ms = list(wit)
        for r in range(1, len(ms) + 1):
            for comb in itertools.combinations(ms, r):
                u = 0
                for m in comb:
                    u |= m
                if u == (1 << n) - 1:
                    best = min(best, sum(wit[m][0] for m in comb))
        assert cost == best
        if cost < 10 ** 9:
            u = 0
            for m in pieces:
                u |= m
            assert u == (1 << n) - 1 and sum(wit[m][0] for m in pieces) == cost
