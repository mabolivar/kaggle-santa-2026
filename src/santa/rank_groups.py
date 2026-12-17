"""R4 group teacher (stem rank_groups): which partners should the first target be optimised with? Opt-in.

At a decision state U7 (pulse_sbalt, nalt=8, exact, window=3) prices targets with split_beam, keeps the first
target ``i`` and the next two eligible targets in price order as its window partners, selects plans for the
three jointly (pulse_union exact selection over fixed alternative lists) and commits only ``i``'s plan.

This module keeps ``i`` fixed and asks whether *other* partners would change, and improve, that commitment:

* ``partner_lists``: mirror U7's partner loop (same width-8 re-plan, same eligibility filter), but collect up to
  ``npartners`` (5) eligible partners.  Each target's alternative list is generated ONCE and reused for every
  subset, so all costs below come from identical frozen lists.  The first two partners are U7's.
* ``group_eval``: exact union costs on those lists via ``fixture_for`` + ``select_window`` (the selector U7
  uses, same 200k node cap): singles C(g), pairs C(g,h), triples C(i,j,k) for up to ten partner pairs.
  Pair affinity A(g,h) = C(g)+C(h)-C(g,h).  Local savings of a triple = C(i)+C(j)+C(k)-C(i,j,k) (never raw
  union costs of different goals).  Diagnostic: pin = C(i,j,k | i pinned to its anchor plan) - C(i,j,k).
* Rules (predeclared, ties -> U7 price order, i.e. lexicographically smallest partner ranks):
    ``u7``       partners 1 and 2 in price order (the U7 control);
    ``random``   two partners drawn by random.Random(f"0:{state}") (seed 0);
    ``pairaff``  PRIMARY deployable rule: max A(i,j)+A(i,k)+A(j,k);
    ``pairaff_i`` secondary diagnostic: max A(i,j)+A(i,k);
    ``teacher``  exhaustive sampled-triple teacher: max local savings (hindsight-free but uses exact triples).
  With fewer than two eligible partners every rule falls back to the original control (U7's own window).
* Each triple's *first action* is the plan selected for ``i``; ``distinct_actions`` deduplicates them by the
  hash of their canonical definition list, so continuations are paid once per distinct action.

No core solver code is changed.
"""
from __future__ import annotations

import copy
import itertools
import random
import time
from types import SimpleNamespace

from .pulse_sbalt import alternatives, fixture_for, select_window
from .pulse_union import OPTIMUM
from .rank_manifest import chash
from .split_beam import plan_target

RULES = ("u7", "random", "pairaff", "pairaff_i", "teacher")
PRIMARY = "pairaff"


def partner_lists(pool, puzzle, t, steps, prices, nalt=8, npartners=5, width=8, pwidth=2, depth=10, beta=7.0,
                  awidth=8, slack=2):
    """U7's window construction (pulse_sbalt.construct_alt) extended to `npartners` eligible partners.
    Returns (order, lists): order = [t, p1, ..., pn] in price order; lists[g] = alternatives(...) for g."""
    targets = frozenset(puzzle.targets)
    order = [t]
    lists = {t: alternatives(pool, t, steps, nalt, targets, awidth, depth, beta, slack)}
    for cu, u, su in sorted(prices, key=lambda x: (x[0], x[1])):
        if len(order) >= npartners + 1:
            break
        if u == t or su is None:
            continue
        if cu > 1 and width > pwidth:
            c2, s2 = plan_target(pool, u, width=width, depth=depth, beta=beta)
            if s2 is not None and c2 < cu:
                su = s2
        lu = alternatives(pool, u, su, nalt, targets, awidth, depth, beta, slack)
        if lu[0][1] and lu[0][1][-1][0] == u:
            order.append(u)
            lists[u] = lu
    return order, lists


def _select(pool, puzzle, lists, goals, node_cap):
    """Exact union selection on the sub-family `goals` (in price order). Returns a dict."""
    sub = {g: lists[g] for g in goals}
    opt, info = select_window(fixture_for(pool, puzzle, sub), list(goals), "exact", node_cap)
    i = goals[0]
    anchor_src = sum(len(sub[g]) for g in sorted(sub) if g < i)
    return {"cost": info["chosen"], "optimal": info["status"] == OPTIMUM, "nodes": info["nodes"],
            "first": [list(s) for s in opt.steps], "first_is_anchor": opt.src == anchor_src}


def group_eval(pool, puzzle, order, lists, state="", node_cap=200_000, seed=0, pin=True):
    """All costs and rule choices for one state. `pool` is only read (fixtures are built from it)."""
    t0 = time.process_time()
    i, parts = order[0], order[1:]
    rank = {g: r for r, g in enumerate(order)}
    single = {g: _select(pool, puzzle, lists, [g], node_cap) for g in order}
    pair = {}
    for g, h in itertools.combinations(order, 2):
        pair[(g, h)] = _select(pool, puzzle, lists, [g, h], node_cap)

    def aff(g, h):
        a, b = sorted((g, h), key=rank.get)
        return single[a]["cost"] + single[b]["cost"] - pair[(a, b)]["cost"]

    def aff_ok(g, h):
        a, b = sorted((g, h), key=rank.get)
        return single[a]["optimal"] and single[b]["optimal"] and pair[(a, b)]["optimal"]

    triples = []
    for j, k in itertools.combinations(parts, 2):           # combinations keep price order
        s = _select(pool, puzzle, lists, [i, j, k], node_cap)
        rec = {"partners": [j, k], "ranks": [rank[j], rank[k]], "joint": s["cost"],
               "optimal": s["optimal"] and all(single[g]["optimal"] for g in (i, j, k)), "nodes": s["nodes"],
               "local_savings": single[i]["cost"] + single[j]["cost"] + single[k]["cost"] - s["cost"],
               "aff": [aff(i, j), aff(i, k), aff(j, k)], "aff_ok": aff_ok(i, j) and aff_ok(i, k) and aff_ok(j, k),
               "first": s["first"], "first_is_anchor": s["first_is_anchor"], "action": chash(s["first"])}
        if pin and len(lists[i]) > 1:
            pl = dict(lists)
            pl[i] = lists[i][:1]
            p = _select(pool, puzzle, pl, [i, j, k], node_cap)
            rec["pin_minus_free"] = p["cost"] - s["cost"]
            rec["pin_optimal"] = p["optimal"] and s["optimal"]
        triples.append(rec)
    choice = {}
    if triples:
        def best(key):
            return min(range(len(triples)), key=lambda x: (-key(triples[x]), triples[x]["ranks"]))
        choice["u7"] = 0                                     # (p1, p2) is the first combination
        rng = random.Random(f"{seed}:{state}")
        pick = sorted(rng.sample(parts, 2), key=rank.get)
        choice["random"] = next(x for x, r in enumerate(triples) if r["partners"] == pick)
        choice["pairaff"] = best(lambda r: sum(r["aff"]))
        choice["pairaff_i"] = best(lambda r: r["aff"][0] + r["aff"][1])
        choice["teacher"] = best(lambda r: r["local_savings"])
    actions = {}
    for x, r in enumerate(triples):
        actions.setdefault(r["action"], {"first": r["first"], "first_is_anchor": r["first_is_anchor"],
                                         "triples": []})["triples"].append(x)
    return {"order": order, "ranks": rank, "nalt": {g: len(lists[g]) for g in order},
            "single": {g: {k: v for k, v in s.items() if k != "first"} for g, s in single.items()},
            "pair_cost": {f"{g},{h}": p["cost"] for (g, h), p in pair.items()},
            "pair_optimal": all(p["optimal"] for p in pair.values()),
            "triples": triples, "choice": choice, "actions": actions,
            "n_distinct": len(actions), "cpu_s": time.process_time() - t0}


def evaluate_state(pool, puzzle, dec_t, dec_steps, dec_prices, state, nalt=8, npartners=5, node_cap=200_000,
                   seed=0):
    """Lists (on a private copy of the pool, so warmed caches never reach a fork) + group_eval.
    Returns (result, lists_cpu_s, u7_lists_cpu_s_estimate)."""
    work = copy.deepcopy(pool)
    t0 = time.process_time()
    order, lists = partner_lists(work, puzzle, dec_t, dec_steps, dec_prices, nalt=nalt, npartners=npartners)
    cpu_lists = time.process_time() - t0
    res = group_eval(work, puzzle, order, lists, state=state, node_cap=node_cap, seed=seed)
    res["cpu_lists_s"] = cpu_lists
    res["lists_hash"] = chash({str(g): [N for _, N in lists[g]] for g in order})
    res["anchor_defs"] = [list(s) for s in lists[dec_t][0][1]]
    return res


def toy_pool(starts, limit, targets):
    """Minimal stand-ins for (pool, puzzle) so fixture_for/select_window run on synthetic families."""
    pool = SimpleNamespace(starts=set(starts), defs={}, L=limit)
    puzzle = SimpleNamespace(targets=tuple(sorted(targets)))
    return pool, puzzle


def toy_lists(plans: dict) -> dict:
    """{goal: [[(r, op, a, b), ...], ...]} -> lists in alternatives() shape (slot 0 = anchor)."""
    return {g: [(None, [tuple(s) for s in p]) for p in ps] for g, ps in plans.items()}


# ------------------------------------------------------------------------------ online contract (R6 reader)
FEATURES = ("aff_ij", "aff_ik", "aff_jk", "rank_j", "rank_k", "C_i", "C_j", "C_k", "nalt_i", "n_partners")


def triple_features(res: dict, x: int) -> list:
    """Fixed-length pre-decision feature vector of triple x of a group_eval/evaluate_state result. Uses only the
    live state's frozen lists and their exact union costs (online cost charged as the state's teacher CPU)."""
    t = res["triples"][x]
    i, (j, k) = res["order"][0], t["partners"]
    C = {int(g): s["cost"] for g, s in res["single"].items()}
    nalt = {int(g): n for g, n in res["nalt"].items()}
    return [*t["aff"], *t["ranks"], C[i], C[j], C[k], nalt[i], len(res["order"]) - 1]


def triple_base(x: int) -> int:
    """Control score: the triples are enumerated in price-order combinations, so index 0 is U7's next-two group
    and argmin(base) is the control. Lower wins."""
    return x


def forced_of(res: dict, x: int, dec_steps) -> dict:
    t = res["triples"][x]
    return {"steps": dec_steps} if t["first_is_anchor"] else {"defs": [tuple(s) for s in t["first"]]}


def candidates(dec, node_cap: int = 200_000, seed: int = 0):
    """Online candidate generator for a run_loop Decision: (actions, phi, base), one entry per partner triple.
    With fewer than two eligible partners there are no alternative groups: returns the anchor-forced action with
    an all-zero feature vector and base 0 (U7's own window then decides; callers should not force it)."""
    from .rank_manifest import state_hash
    res = evaluate_state(dec.pool, dec.puzzle, dec.t, dec.steps, dec.prices, state_hash(dec.pool, dec.rem),
                         node_cap=node_cap, seed=seed)
    if not res["triples"]:
        return [None], [[0] * len(FEATURES)], [0]
    n = len(res["triples"])
    return ([forced_of(res, x, dec.steps) for x in range(n)], [triple_features(res, x) for x in range(n)],
            [triple_base(x) for x in range(n)])
