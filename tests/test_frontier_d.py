"""Lane D tiny cross-checks on seeded synthetic puzzles (no practice data). Seconds-scale."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from santa.frontier_d import (MLP, apply_ins, arith_menu, canonicalize, classify_ins, dest_classes,  # noqa: E402
                              initial_state, make_ins, physical_bfs, propose, residual, candidates, fit_mlp)
from santa.io import Puzzle  # noqa: E402
from santa.verify import check_program  # noqa: E402


def synth(seed, R):
    rng = random.Random(seed)
    lim = rng.choice([12, 16, 20, 24])
    starts = tuple(rng.sample(range(1, 8), rng.choice([1, 2])))
    pool = [v for v in range(1, lim + 1) if v not in starts]
    T = tuple(sorted(rng.sample(pool, rng.choice([2, 3]))))
    return Puzzle(f"syn{seed}", starts, T, lim, registers=R)


def random_walk(p, steps, seed):
    rng = random.Random(seed)
    s = initial_state(p)
    T = frozenset(p.targets)
    for _ in range(steps):
        if s.done:
            break
        m = arith_menu(s)
        if not m:
            break
        v = rng.choice(sorted(m))
        dc = rng.choice(dest_classes(s))
        s = apply_ins(s, make_ins(s, m[v], dc), T)
    return s


def test_menu_canonical_and_legal():
    p = synth(1, 48)
    s = initial_state(p)
    for v, (op, a, b) in arith_menu(s).items():
        if op in "+*":
            assert a <= b
        ins = make_ins(s, (op, a, b), ("E",))
        s2 = apply_ins(s, ins, frozenset(p.targets))
        assert s2.regs[ins[3]] == v and s2.cost == 1


def test_residual_matches_physical_bfs():
    checked = exact = 0
    for seed in range(24):
        R = [3, 4, 48][seed % 3]
        p = synth(seed, R)
        s = random_walk(p, seed % 3, seed)
        if s.done:
            continue
        b = physical_bfs([v for v in s.regs if v is not None], R, s.rem, p.value_limit, max_depth=5)
        r = residual(p, s, cap=5.0, kmax=6)
        if b is None:
            assert r.U is None or r.U > 5
            continue
        checked += 1
        assert r.L <= b, (seed, r, b)
        if r.U is not None:
            assert b <= r.U
        if r.exact:
            exact += 1
            assert r.L == b
    assert checked >= 12 and exact >= 6


def test_suffix_of_optimal_is_optimal():
    for seed in range(10):
        p = synth(seed, 48)
        s0 = initial_state(p)
        r0 = residual(p, s0, cap=5.0, kmax=6)
        if not r0.exact:
            continue
        T = frozenset(p.targets)
        s = s0
        for t, ins in enumerate(r0.suffix):
            rt = residual(p, s, cap=5.0, kmax=6)
            assert rt.exact and rt.L == len(r0.suffix) - t
            s = apply_ins(s, ins, T)
        assert s.done and check_program(p, list(s.prefix)) == r0.L


def test_canonicalize_keeps_length():
    p = synth(3, 48)
    r0 = residual(p, initial_state(p), cap=5.0, kmax=6)
    prog = [(op, i, j, 40 - k) for k, (op, i, j, d) in enumerate(r0.suffix)]
    try:
        n = check_program(p, prog)
    except Exception:
        return
    c, states = canonicalize(p, prog)
    assert check_program(p, c) == n
    for s, ins in zip(states, c):
        assert classify_ins(s, ins)[0] is not None


def test_propose_legal():
    p = synth(5, 4)
    s = initial_state(p)
    r = MLP()
    for _ in range(10):
        if s.done:
            break
        ins = propose(r, s)[0]
        s = apply_ins(s, ins, frozenset(p.targets))


def test_mlp_gradient_and_fit():
    import numpy as np
    p = synth(7, 48)
    s = initial_state(p)
    cands, X, n0 = candidates(s)
    net = MLP()
    sc, cache = net.forward(X, keep=True)
    g = np.random.default_rng(0).normal(size=len(sc))
    gr = net.backward(cache, g)
    eps = 1e-6
    for k in ("W1", "W3", "b2"):
        idx = tuple(0 for _ in net.p[k].shape)
        net.p[k][idx] += eps
        up = float(net.forward(X) @ g)
        net.p[k][idx] -= 2 * eps
        dn = float(net.forward(X) @ g)
        net.p[k][idx] += eps
        assert abs((up - dn) / (2 * eps) - gr[k][idx]) < 1e-4 * max(1, abs(gr[k][idx]))
    pos = [(cands[0][0], cands[0][2])]
    neg = [(c[0], c[2]) for c in cands[1:3]]
    net2, info = fit_mlp([dict(parent="a", state=s, pos=pos, neg=neg, extra=[])], epochs=10)
    assert info["updates"] == 10
    sc2 = net2.forward(X)
    assert sc2[0] >= sc2[1] and sc2[0] >= sc2[2]


def test_certificate_fields_do_not_reach_features():
    """Same physical observation + candidates: stripping prefix/history/certificate fields leaves features
    and scores bit-identical (owner 7839191077 item 4)."""
    import numpy as np
    from santa.frontier_d import State, observation
    p = synth(11, 48)
    s = random_walk(p, 2, 11)
    rich = State(s.regs, s.rem, s.seen, s.ever | {999999}, s.limit, s.prefix + (("+", 0, 0, 5),) * 3)
    stripped = observation(s)
    net = MLP()
    c1, X1, _ = candidates(rich)
    c2, X2, _ = candidates(stripped)
    assert c1 == c2 and np.array_equal(X1, X2)
    assert np.array_equal(net.forward(X1), net.forward(X2))
    assert propose(net, rich)[1:] == propose(net, stripped)[1:]
