"""Lane H: longer shared plans. Does the six-write cap hide shared constructions?

Everything here sits on top of w5_contract (State, Plan, apply, check_plan, builder_step, finish) and
split_beam's own planning tools; the contract is not modified.

Pieces
- ``RecipeGraph``: value-level definition graph. Rejects illegal arithmetic, out-of-range values, undefined
  operands, incompatible definitions (same value, different definition) and cycles.
- ``recipes``: up to N_ALT executable recipes for one value from a state (the builder's own natural plan plus
  alternative first splits).
- ``pair_candidates`` / ``choose_pair``: frozen structural grouping rule (factor / exact quotient / residual).
- ``joint_candidates`` (J, S) and ``independent_candidates`` (I): complete commitments of up to CAP unique
  writes, selected by the same frozen key.
- ``run_arm``: builder control returns immediately after the commitment (W.Completion semantics), common
  allocator + check_program via W.finish, metrics on the replayed program.
"""
from __future__ import annotations

import csv
import dataclasses
import json
import math
import time
from pathlib import Path

from . import w5_contract as W
from .io import Puzzle
from .split_beam import expand, materialise, plan_target
from .verify import check_program

NAME = "w5h_share_v1"
CAP = 24                 # unique writes per commitment (joint / independent)
S_CAP = 6                # the truncated-prefix arm
N_ALT = 3                # recipes per value (natural + 2 alternative first splits)
MIN_SCORE = 8            # structural score (bits) below which a pair is "no group"
NEAR_FRAC = 0.75         # candidates within this fraction of the best score are eligible for the span preference
SPAN = 8                 # "distant": baseline target positions at least this far apart
CEILING = 40.0           # online CPU ceiling per arm per parent (generation + completion + allocation)
ROOT = Path(__file__).resolve().parents[2]


class ShareError(Exception):
    pass


class Incompatible(ShareError):
    pass


class CycleError(ShareError):
    pass


class IllegalArithmetic(ShareError):
    pass


class Timeout(ShareError):
    pass


# ------------------------------------------------------------------------------------------------ data
def load_fit_puzzles(ids) -> dict:
    """Only the requested rows are parsed (never the whole file into Puzzle objects)."""
    csv.field_size_limit(10 ** 8)
    want, out = set(ids), {}
    with open(ROOT / "data/practice_puzzles.csv", newline="") as f:
        for row in csv.DictReader(f):
            if row["id"] in want:
                out[row["id"]] = Puzzle(
                    id=row["id"], starting_values=tuple(json.loads(row["starting_values"])),
                    targets=tuple(json.loads(row["targets"])), value_limit=int(row["value_limit"]),
                    registers=int(row.get("registers") or 48), family=row.get("family"),
                    design_tier=row.get("design_tier"),
                    lower_bound=int(row["lower_bound"]) if row.get("lower_bound") else None)
    return out


def family_table(ids) -> dict:
    csv.field_size_limit(10 ** 8)
    want, out = set(ids), {}
    with open(ROOT / "data/practice_puzzles.csv", newline="") as f:
        for row in csv.DictReader(f):
            if row["id"] in want:
                out[row["id"]] = row["family"]
    return out


def make_splits(man: dict) -> dict:
    fit = list(man["parents"]["dev_split"]["fit"])
    debug = ["practice_0058", "practice_0106", "practice_0038"]
    fam = family_table(fit)
    order = {p: i for i, p in enumerate(man["parents"]["order"])}
    fit_sorted = sorted(fit, key=lambda p: order[p])
    dev, check = [], []
    for fm in sorted(set(fam.values())):
        members = [p for p in fit_sorted if fam[p] == fm and p not in debug]
        if members:
            check.append(members[-1])
            dev += members[:-1]
    dev.sort(key=lambda p: order[p])
    check.sort(key=lambda p: order[p])
    assert not (set(dev) & set(check)) and not ((set(dev) | set(check)) & set(debug))
    assert set(dev) | set(check) | set(debug) == set(fit)
    return {"debug": debug, "dev": dev, "check": check, "family": fam}


# ------------------------------------------------------------------------------------------------ graph
class RecipeGraph:
    """Value-level definitions. ``add`` validates arithmetic and range; a value may be defined once.
    Re-adding an identical definition is a reuse; a different definition of the same value is incompatible
    (raised when strict, otherwise kept-first and counted)."""

    def __init__(self, starts, limit, strict: bool = False):
        self.starts, self.limit, self.strict = frozenset(starts), int(limit), strict
        self.defs: dict = {}
        self.order: list = []
        self.reused = 0
        self.dropped = 0

    def add(self, v, op, a, b):
        r = W._ap(op, a, b)
        if r is None or r != v:
            raise IllegalArithmetic(f"{a}{op}{b} != {v}")
        if not 0 < v <= self.limit:
            raise IllegalArithmetic(f"{v} out of range")
        if v in self.starts:
            raise IllegalArithmetic(f"{v} is a start value")
        key = W.write_key((op, a, b, v))
        if v in self.defs:
            if W.write_key(self.defs[v] + (v,)) == key:
                self.reused += 1
                return False
            if self.strict:
                raise Incompatible(f"{v} defined twice differently")
            self.dropped += 1
            return False
        self.defs[v] = (op, a, b)
        self.order.append(v)
        return True

    def add_writes(self, writes):
        for (op, a, b, v) in writes:
            self.add(v, op, a, b)

    def linearize(self, roots=None) -> list:
        """Topological order (stable on insertion). Raises CycleError on a cycle, ShareError on an undefined
        operand. With ``roots`` only their dependency closure is emitted."""
        state: dict = {}
        out: list = []

        def visit(v):
            if v in self.starts:
                return
            if v not in self.defs:
                raise ShareError(f"undefined operand {v}")
            s = state.get(v)
            if s == 2:
                return
            if s == 1:
                raise CycleError(f"cycle through {v}")
            state[v] = 1
            op, a, b = self.defs[v]
            visit(a)
            visit(b)
            state[v] = 2
            out.append((op, a, b, v))

        for v in (self.order if roots is None else roots):
            visit(v)
        return out


# ------------------------------------------------------------------------------------------------ recipes
def _writes_of(pool, steps):
    d0, p0 = dict(pool.defs), dict(pool.pos)
    try:
        new = materialise(pool, steps)
        return [(pool.defs[v][0], pool.defs[v][1], pool.defs[v][2], v) for v in new]
    except (AssertionError, KeyError, ValueError):
        return None
    finally:
        pool.defs, pool.pos = d0, p0


def _first_key(steps):
    r, rr, st = steps[0]
    return (rr, st[0], tuple(x for x in st[1:3] if isinstance(x, int)))


class Recipes:
    """Per-state recipe source with a pool built once."""

    def __init__(self, state: W.State, n_alt: int = N_ALT):
        self.state, self.n_alt = state, n_alt
        self.pool = W.builder_pool(state)
        if self.pool.dirty:
            self.pool.build()
        self.cache: dict = {}
        self.cpu = 0.0

    def get(self, t: int) -> list:
        """Distinct executable write lists for t, natural first, then shortest alternatives."""
        if t in self.cache:
            return self.cache[t]
        t0 = time.process_time()
        pool = self.pool
        if t in self.state.values:
            self.cache[t] = [[]]
            return self.cache[t]
        out, seen = [], set()

        def keep(w):
            if w and tuple(w) not in seen:
                seen.add(tuple(w))
                out.append(w)
                return True
            return False
        c, steps = plan_target(pool, t, width=2, depth=10, beta=7.0, nprod=3)
        if c > 1:
            c2, s2 = plan_target(pool, t, width=8, depth=10, beta=7.0)
            if s2 is not None and c2 < c:
                c, steps = c2, s2
        first = None
        if steps is not None:
            first = _first_key(steps)
            w = _writes_of(pool, steps)
            if w is not None:
                keep(w)
        alts, kf = [], {first}
        for dc, rr, st in expand(pool, t, 2, 6, 7.0)[:12]:
            if rr == 0 or rr >= t or st[0] not in "sp":
                continue
            c3, rs = plan_target(pool, rr, width=2, depth=10, nprod=3)
            if rs is None:
                continue
            stp = [(t, rr, st)] + list(rs)
            k = _first_key(stp)
            if k in kf:
                continue
            kf.add(k)
            w = _writes_of(pool, stp)
            if w:
                alts.append(w)
        alts.sort(key=lambda w: (len(w), w))
        for w in alts:
            if len(out) >= self.n_alt:
                break
            keep(w)
        self.cache[t] = out
        self.cpu += time.process_time() - t0
        return out


# ------------------------------------------------------------------------------------------------ grouping
def pair_relation(a: int, b: int) -> tuple | None:
    """Frozen structural relation of a < b: (relation, score_bits, parameter) or None.
    factor    g = gcd(a, b), a != g != b, score = bits(g)
    quotient  a | b, q = b / a >= 2, score = bits(b) - bits(q)
    residual  d = b - a, score = bits(b) - bits(d)
    The best score wins; ties prefer factor, then quotient, then residual."""
    cands = []
    g = math.gcd(a, b)
    if g > 1 and g != a and g != b:
        cands.append((g.bit_length(), 0, "factor", g))
    if b % a == 0 and b // a >= 2:
        q = b // a
        cands.append((b.bit_length() - q.bit_length(), 1, "quotient", q))
    d = b - a
    if d > 0:
        cands.append((b.bit_length() - d.bit_length(), 2, "residual", d))
    if not cands:
        return None
    s, _, rel, par = max(cands, key=lambda c: (c[0], -c[1]))
    return (rel, s, par) if s >= MIN_SCORE else None


def pair_candidates(targets, positions: dict) -> list:
    rows = []
    T = sorted(targets)
    for i, a in enumerate(T):
        for b in T[i + 1:]:
            r = pair_relation(a, b)
            if r is None:
                continue
            span = abs(positions.get(a, 0) - positions.get(b, 0))
            rows.append({"a": a, "b": b, "relation": r[0], "score": r[1], "param": r[2], "span": span})
    return rows


def choose_pair(rows: list) -> dict | None:
    """Exactly one pair. Eligible = score >= NEAR_FRAC * best; among eligible prefer a distant pair
    (span >= SPAN), then the highest score, then the smallest (a, b). Decided from structure and baseline
    order positions only; no completion length is consulted."""
    if not rows:
        return None
    best = max(r["score"] for r in rows)
    elig = [r for r in rows if r["score"] >= NEAR_FRAC * best]
    dist = [r for r in elig if r["span"] >= SPAN]
    pool = dist or elig
    r = min(pool, key=lambda r: (-r["score"], r["a"], r["b"]))
    return dict(r, distant=bool(dist))


# ------------------------------------------------------------------------------------------------ commitments
def _unique_prefix(writes) -> list:
    seen, out = set(), []
    for w in writes:
        if w[3] not in seen:
            seen.add(w[3])
            out.append(w)
    return out


def _after(state: W.State, writes) -> W.State:
    return W.apply(state, W.make_plan(writes, "joint", NAME)) if writes else state


def _finalise(state, writes, demands, kind, meta) -> dict | None:
    """Truncate to CAP (dependency-closed prefix), validate with check_plan and return a candidate record."""
    writes = _unique_prefix(writes)
    full = len(writes)
    kept = writes[:CAP]
    if not kept:
        return None
    produced = {w[3] for w in kept}
    cov = [t for t in demands if t in produced or t in state.values]
    plan = W.make_plan(kept, kind, NAME, meta=dict(meta, total_unique=full, truncated=full > CAP))
    W.check_plan(state, plan)
    return {"plan": plan, "total_unique": full, "truncated": full > CAP, "uncovered": len(demands) - len(cov),
            "covered": cov, "key": (len(demands) - len(cov), full, plan.plan_id)}


def joint_candidates(state: W.State, pair: dict, rc: Recipes) -> tuple:
    """All J candidates for the pair: (candidates, rejected-reason counts). Order of writes: helper recipe,
    then the demand with the shorter use-recipe, then the other."""
    a, b, rel, par = pair["a"], pair["b"], pair["relation"], pair["param"]
    cands, rej = [], {}

    def reject(why):
        rej[why] = rej.get(why, 0) + 1

    variants = []                       # (helper, [(demand, op, x, y)]) where final write is demand = x op y
    if rel == "factor":
        g = par
        variants.append((g, [(a, "*", "g", a // g), (b, "*", "g", b // g)]))
    elif rel == "quotient":
        q = par
        variants.append((a, [(b, "*", "g", q)]))
        variants.append((b, [(a, "/", "g", q)]))
    else:
        d = par
        variants.append((a, [(b, "+", "g", d)]))
        variants.append((b, [(a, "-", "g", d)]))
    for helper, uses in variants:
        for rh in rc.get(helper):
            try:
                s1 = _after(state, rh)
                r1 = rc if not rh else Recipes(s1)
                blocks = []
                for (t, op, _, r) in uses:
                    rr = r1.get(r)[0]
                    blocks.append((rr, (op, helper, r, t)))
                blocks.sort(key=lambda x: len(x[0]))
                g = RecipeGraph(state.starts, state.limit)
                g.add_writes(rh)
                for rr, fin in blocks:
                    g.add_writes(rr)
                    g.add(fin[3], fin[0], fin[1], fin[2])
                lin = g.linearize()
                if len(lin) != len(g.order):
                    reject("order_mismatch")
                    continue
                c = _finalise(state, lin, [a, b], "joint", {"relation": rel, "helper": helper,
                                                           "pair": [a, b], "dropped_defs": g.dropped})
                if c is None:
                    reject("empty")
                    continue
                c["helper"] = helper
                cands.append(c)
            except IllegalArithmetic:
                reject("illegal_arithmetic")
            except CycleError:
                reject("cycle")
            except Incompatible:
                reject("incompatible")
            except (W.ContractError, ShareError, AssertionError, KeyError, ValueError, IndexError):
                reject("contract_or_other")
    return cands, rej


def independent_candidates(state: W.State, pair: dict, rc: Recipes) -> tuple:
    """I candidates: every combination of the pair's own recipes from the root, merged with reuse."""
    a, b = pair["a"], pair["b"]
    cands, rej = [], {}
    for ra in rc.get(a):
        for rb in rc.get(b):
            try:
                blocks = sorted([ra, rb], key=lambda w: (len(set(x[3] for x in w)), w))
                g = RecipeGraph(state.starts, state.limit)
                for w in blocks:
                    g.add_writes(w)
                lin = g.linearize()
                c = _finalise(state, lin, [a, b], "independent",
                              {"pair": [a, b], "dropped_defs": g.dropped, "shared_values": g.reused})
                if c is None:
                    rej["empty"] = rej.get("empty", 0) + 1
                    continue
                cands.append(c)
            except ShareError:
                rej["share_error"] = rej.get("share_error", 0) + 1
            except W.ContractError:
                rej["contract"] = rej.get("contract", 0) + 1
    return cands, rej


def select(cands: list) -> dict | None:
    """Frozen selector for S, I and J: fewest demands left uncovered within CAP, then fewest total unique
    writes, then plan_id. Never reads a completion length."""
    return min(cands, key=lambda c: c["key"]) if cands else None


def prefix_plan(plan: W.Plan, n: int) -> W.Plan:
    return W.make_plan(plan.writes[:n], "joint", NAME, meta=dict(json.loads(plan.meta), prefix=n))


# ------------------------------------------------------------------------------------------------ run
def complete(state: W.State, ceiling: float, K: int = W.BUILDER_K) -> tuple:
    """The unchanged builder from ``state`` with a CPU deadline. Returns (final state, cpu). The module-level
    builder_step memo is cleared first so that every arm pays for its own steps."""
    W._BSTEP.clear()
    t0 = time.process_time()
    s = state
    while not s.done:
        if time.process_time() - t0 > ceiling:
            raise Timeout()
        s = W.apply(s, W.builder_step(s, K))
    return s, time.process_time() - t0


def baseline_positions(final: W.State) -> dict:
    """Position of each target in the builder's coverage order (commit index, then ascending value)."""
    pos, order = {}, []
    seen = set(final.starts)
    for cov in final.covers:
        for t in sorted(cov):
            if t not in seen and t in final.targets:
                seen.add(t)
                order.append(t)
    for t in final.targets:
        if t not in seen:
            order.append(t)
    return {t: i for i, t in enumerate(order)}


def closure_of(defs: dict, starts, roots) -> set:
    out, stack = set(), list(roots)
    while stack:
        v = stack.pop()
        if v in out or v in starts:
            continue
        out.add(v)
        if v in defs:
            stack.extend(defs[v][1:])
    return out


def program_values(puzzle: Puzzle, prog) -> list:
    regs = [None] * puzzle.registers
    for k, v in enumerate(puzzle.starting_values):
        regs[k] = v
    out = []
    for op, i, j, d in prog:
        a, b = regs[i], regs[j]
        v = a + b if op == "+" else a - b if op == "-" else a * b if op == "*" else a // b
        regs[d] = v
        out.append(v)
    return out


def metrics(puzzle: Puzzle, final: W.State, prog, commit_writes, demands, helper) -> dict:
    defs, starts = final.defs(), set(final.starts)
    need = closure_of(defs, starts, final.targets)
    commit_vals = [w[3] for w in commit_writes]
    cset = set(commit_vals)
    vals = program_values(puzzle, prog)
    written = set(vals)
    m = {"commit_writes": len(commit_writes), "committed_total": len(final.prefix),
         "commit_values_in_closure": sum(v in need for v in commit_vals),
         "commit_values_written_in_replay": sum(v in written for v in commit_vals),
         "rebuilds": len(vals) - len(set(vals))}
    if helper is not None:
        m["helper_in_commit"] = helper in cset or helper in starts
        m["helper_in_closure"] = helper in need or helper in starts
        m["helper_written_in_replay"] = helper in written or helper in starts
        m["helper_deleted"] = bool(helper in cset and helper not in need)
        cons = []
        for t in demands:
            cl = closure_of(defs, starts, [t])
            cons.append(helper in cl)           # includes helper == t (chain relations)
        m["consumers"] = int(sum(cons))
        m["both_consume"] = bool(all(cons)) and len(demands) == 2
        m["helper_is_demand"] = helper in demands
    # downstream: other targets whose dependency closure touches a value the commitment produced
    others = [t for t in final.targets if t not in demands]
    m["downstream_reuse"] = int(sum(1 for t in others if closure_of(defs, starts, [t]) & (cset - set(demands))))
    return m


# ------------------------------------------------------------------------------------------------ parent runner
def _arm_record(puzzle, root, plan, helper, demands, ceiling_left, gen_cpu, base_len, name):
    """Apply the commitment, hand control to the unchanged builder, allocate and replay. Never raises:
    failures become a fallback record carrying the stage that failed."""
    rec = {"arm": name, "fallback": False, "stage": None, "commit_writes": len(plan.writes) if plan else 0,
           "gen_cpu": round(gen_cpu, 3)}
    t0 = time.process_time()
    try:
        succ = W.apply(root, plan)
    except W.ContractError as e:
        return dict(rec, fallback=True, stage="apply", error=str(e)[:120], len=base_len, cpu=round(gen_cpu, 3))
    rec["produced_demands"] = [t for t in demands if t in succ.values]
    try:
        final, ccpu = complete(succ, max(0.0, ceiling_left))
    except Timeout:
        return dict(rec, fallback=True, stage="timeout", len=base_len,
                    cpu=round(gen_cpu + time.process_time() - t0, 3))
    except Exception as e:      # noqa: BLE001  stage-counted failure, never a missing-plan verdict
        return dict(rec, fallback=True, stage="completion", error=repr(e)[:160], len=base_len,
                    cpu=round(gen_cpu + time.process_time() - t0, 3))
    info: dict = {}
    try:
        prog, fr = W.finish(puzzle, final, info)
        n = check_program(puzzle, prog)
    except Exception as e:      # noqa: BLE001
        return dict(rec, fallback=True, stage="finish", error=repr(e)[:160], len=base_len,
                    cpu=round(gen_cpu + time.process_time() - t0, 3))
    rec.update(len=n, cpu=round(gen_cpu + time.process_time() - t0, 3), complete_cpu=round(ccpu, 3),
               program_sha=fr["program_sha"], alloc_used=fr["alloc_used"], valid=True,
               plan_id=plan.plan_id, final_prefix_len=len(final.prefix))
    rec.update(metrics(puzzle, final, prog, plan.writes, demands, helper))
    rec["_prog"] = [list(i) for i in prog]
    rec["_commit"] = [list(w) for w in plan.writes]
    return rec


def run_parent(puzzle: Puzzle, ceiling: float = CEILING) -> dict:
    root = W.root_state(puzzle)
    out = {"parent": puzzle.id, "family": puzzle.family, "n_targets": len(root.targets), "ceiling": ceiling}
    c0 = time.process_time()
    W._BSTEP.clear()
    bfinal, bcpu = complete(root, 10 * ceiling)
    bprog, brec = W.finish(puzzle, bfinal, {})
    blen = check_program(puzzle, bprog)
    out["B"] = {"arm": "B", "len": blen, "cpu": round(time.process_time() - c0, 3), "program_sha": brec["program_sha"],
                "fallback": False}
    pos = baseline_positions(bfinal)
    rows = pair_candidates(root.targets, pos)
    out["group"] = {"n_pairs": len(root.targets) * (len(root.targets) - 1) // 2, "n_related": len(rows),
                    "by_relation": {r: sum(1 for x in rows if x["relation"] == r) for r in ("factor", "quotient", "residual")}}
    pair = choose_pair(rows)
    out["group"]["chosen"] = pair
    if pair is None:
        out["status"] = "no_group"
        for arm in ("S", "I", "J"):
            out[arm] = {"arm": arm, "len": blen, "fallback": True, "stage": "no_group", "cpu": 0.0}
        return out
    g0 = time.process_time()
    rc = Recipes(root)
    jc, rej_j = joint_candidates(root, pair, rc)
    ic, rej_i = independent_candidates(root, pair, rc)
    gen_cpu = time.process_time() - g0
    selj, seli = select(jc), select(ic)
    out["gen"] = {"cpu": round(gen_cpu, 3), "joint_candidates": len(jc), "indep_candidates": len(ic),
                  "joint_rejected": rej_j, "indep_rejected": rej_i,
                  "J_sel": None if selj is None else {k: selj[k] for k in ("total_unique", "truncated", "uncovered", "helper")},
                  "I_sel": None if seli is None else {k: seli[k] for k in ("total_unique", "truncated", "uncovered")},
                  "J_all": [(c["total_unique"], c["truncated"], c["uncovered"]) for c in jc],
                  "I_all": [(c["total_unique"], c["truncated"], c["uncovered"]) for c in ic]}
    demands = [pair["a"], pair["b"]]
    left = ceiling - gen_cpu
    arms = {}
    if selj is not None:
        pj = selj["plan"]
        helper = selj["helper"]
        arms["J"] = _arm_record(puzzle, root, pj, helper, demands, left, gen_cpu, blen, "J")
        if len(pj.writes) <= S_CAP:
            arms["S"] = dict(arms["J"], arm="S", coincide=True)
        else:
            ps = prefix_plan(pj, S_CAP)
            arms["S"] = _arm_record(puzzle, root, ps, helper, demands, left, gen_cpu, blen, "S")
            arms["S"]["coincide"] = False
    else:
        for a in ("S", "J"):
            arms[a] = {"arm": a, "len": blen, "fallback": True, "stage": "no_joint_plan", "cpu": round(gen_cpu, 3)}
    if seli is not None:
        arms["I"] = _arm_record(puzzle, root, seli["plan"], None, demands, left, gen_cpu, blen, "I")
        # helper-free metrics: do both targets' closures share any commitment value?
    else:
        arms["I"] = {"arm": "I", "len": blen, "fallback": True, "stage": "no_indep_plan", "cpu": round(gen_cpu, 3)}
    out.update(arms)
    out["status"] = "ok"
    out["same_plan_J_I"] = bool(selj and seli and selj["plan"].plan_id == seli["plan"].plan_id)
    out["cpu_total"] = round(time.process_time() - c0, 3)
    return out
