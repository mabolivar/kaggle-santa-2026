import itertools

from santa import w4_contract as C
from santa import w4_joint as J
from santa.io import Puzzle
from santa.verify import check_program


def rec(nodes, deps=()):
    return dict(nodes=tuple(nodes), deps=frozenset(deps), cost=len(nodes), helpers=tuple(n[0] for n in nodes[:-1]), orig=False)


def test_shared_helper_beats_independent():
    # starts {1,10}, goals {13,7}, limit 20: shared helper 3 (2=1+1, 3=2+1) gives 4 writes; independent cheapest picks
    # with different helper routes cost 5 in the union
    d13a = rec([(2, "+", 1, 1), (3, "+", 1, 2), (13, "+", 3, 10)])
    d13b = rec([(11, "+", 1, 10), (2, "+", 1, 1), (13, "+", 2, 11)])
    d7a = rec([(2, "+", 1, 1), (3, "+", 1, 2), (7, "-", 10, 3)])
    pools = {13: [d13b, d13a], 7: [d7a]}
    D = [13, 7]
    best, _, complete = J.branch_and_bound(pools, D, topk=2)
    assert complete and best[0] == (4, (1, 0))
    cp, ntu, nval = J.cartesian(pools, D, topk=2)
    assert cp == best
    assert dict(best)  # cost 4
    # independent per-demand cheapest (tie -> first) then merge: 13b + 7a share only value 2
    nd, ok, _ = J.merge([d13b, d7a])
    assert ok and len(nd) == 5


def test_incompatible_definitions_and_cycles_rejected():
    a = rec([(5, "+", 2, 3)])
    b = rec([(5, "+", 1, 4)])
    assert J.merge([a, b])[2] == "incompatible"
    x = rec([(6, "+", 7, 1)], deps=[7])
    y = rec([(7, "+", 6, 1)], deps=[6])
    nd, ok, why = J.merge([x, y])
    assert not ok and why == "cycle"


def test_partners_exact_division_and_limits():
    L = 100
    got = {d for d, y in J.partners(12, 4, L)}
    assert ("*", 3, 4) in {(d[0],) + tuple(sorted(d[1:])) if d[0] == "*" else d for d in got} or ("*", 4, 3) in got
    assert ("/", 4, 3) not in got                      # 4/3 inexact never offered
    assert all(d[0] != "/" or d[1] % d[2] == 0 for d, _ in J.partners(7, 3, L))
    assert all(1 <= y <= L for _, y in J.partners(50, 40, L))


def test_branch_and_bound_matches_cartesian_random():
    import random
    rnd = random.Random(1)
    for _ in range(20):
        D = [100, 200, 300]
        pools = {}
        for t in D:
            ps = []
            for k in range(4):
                helpers = [(rnd.choice([5, 6, 7, 8]), "+", 1, rnd.choice([1, 2]))
                           for _ in range(rnd.randint(0, 2))]
                nodes = helpers + [(t, "+", 1, rnd.choice([1, 2, 3]))]
                ps.append(rec(nodes))
            pools[t] = ps
        cp, _, _ = J.cartesian(pools, D, topk=3)
        bb, _, comp = J.branch_and_bound(pools, D, topk=3)
        assert comp and cp == bb


def test_interrupted_enumeration_reports_incomplete():
    D = [100, 200]
    pools = {t: [rec([(t, "+", 1, k)]) for k in range(1, 6)] for t in D}
    best, visits, complete = J.branch_and_bound(pools, D, topk=1, node_cap=3)
    assert not complete


def test_overwrite_fixture_and_identity_splice():
    p, good, bad = C.fixture_physical_overwrite()
    assert check_program(p, good) == 3
    try:
        check_program(p, bad)
        assert False
    except Exception:
        pass
    # versioned replay: repeated value / dependency / last use
    r = J.versioned_replay(p, good)
    assert [w["v"] for w in r["writes"]] == [2, 3, 4]
    assert r["writes"][0]["last_use"] == 1            # 2 read by the second write
    audit = J.audit_program(p, good)
    assert audit["repeats"] == 0 and audit["ceiling"] == 0
    rep = [("+", 0, 0, 1), ("+", 0, 0, 1), ("+", 1, 0, 1), ("+", 1, 0, 1)]
    a2 = J.audit_program(p, rep)
    assert a2["repeats"] == 1 and a2["ceiling"] == 1           # value 2 written twice


def test_identity_splice_unchanged_program():
    p = Puzzle(id="t", starting_values=(1, 10), targets=(13, 7), value_limit=20, registers=8)
    prog = [("+", 0, 0, 2), ("+", 0, 2, 3), ("+", 1, 3, 4), ("-", 1, 3, 5)]
    check_program(p, prog)
    defs, pos, order, exact = J.prog_dag(p, prog)
    assert exact
    wi = J.window_info(p, prog, 0, 4)
    assert set(wi["demands"]) == {13, 7}
    pools, log = J.build_pool(p, defs, wi)
    d2, p2 = J.splice_dag(defs, pos, wi, J.arm_B(pools, wi["demands"]))
    new = J.full_program(p, d2, p2)
    assert new is not None and len(new) == len(prog)
    # the allocator output is a fixed point: splicing its own window back reproduces the identical program
    defs, pos, order, exact = J.prog_dag(p, new)
    wi = J.window_info(p, new, 0, 4)
    pools, _ = J.build_pool(p, defs, wi)
    d2, p2 = J.splice_dag(defs, pos, wi, J.arm_B(pools, wi["demands"]))
    assert J.program_sha(J.full_program(p, d2, p2)) == J.program_sha(new)


def test_physical_trial_rejects_missing_demand_and_bad_write():
    p = Puzzle(id="t", starting_values=(1, 10), targets=(13, 7), value_limit=20, registers=8)
    prog = [("+", 0, 0, 2), ("+", 0, 2, 3), ("+", 1, 3, 4), ("-", 1, 3, 5)]
    r = J.physical_trial(p, prog, 0, 4, [(2, "+", 1, 1), (3, "+", 1, 2), (13, "+", 10, 3)])
    assert not r["ok"] and r["reason"] == "demand_missing"
    r = J.physical_trial(p, prog, 0, 4, [(2, "+", 1, 1), (7, "/", 10, 3)])
    assert not r["ok"]                                       # inexact division / wrong value


def test_ready_writes_need_both_operands():
    nodes = [(2, "+", 1, 1), (3, "+", 1, 2), (13, "+", 10, 3)]
    assert J.ready_writes(nodes, [1, 10]) == [(2, "+", 1, 1)]
