"""Overlapping (shared-boundary) repairs on large incumbents (parallel plan, unit U4).

Opt-in research adapter around existing code; nothing here is used by a default path.

The control (`santa.pulse_dag`) cuts private cones: seed nodes plus operands all of whose users
are inside the cut and that are not targets. This module cuts *shared-boundary* neighbourhoods:
a group of 2-4 output roots with a common ancestor (an anchor), the union of every dependency
path from the anchor to the roots, extended with private operand cones. A shared ancestor (or a
target used as a helper) may be removed; its value stays an obligation when a consumer remains
outside the cut.

For a cut N of the lifted value DAG (`path_relinking.lift`):

  D = removed targets and removed values used outside N          (obligations, D subset of N)
  S = starts plus every kept value that is not a descendant of N  (safe entry pool)
  k = |N| - 1 - |D|                                               (paid helpers for a strict gain)

N is made convex (no kept value is both a descendant and an ancestor of N), so every removed
definition has its operands in S or in N, and the baseline derivation of every goal is
self-contained from S. S is validated by replaying the kept definitions that provide it in
source order (no circular imports: S never contains a descendant of N).

The repair asks the existing exact helper oracle (`helper_pulse.decide`) for D from S with D as
free outputs and goals and at most k helpers. A witness is spliced into the definition table only
if the result is acyclic, allocated with `virtual_registers.squeeze`, and accepted only if
`verify.check_program` passes on the whole puzzle and the program is strictly shorter. Anything
else keeps the incumbent. A local "infeasible" covers only that pool, cut and budget.

Fixture v1 (plan, "Parallel contract"): one JSON object per cut with integer values, sorted unique
S, D (D disjoint from S), T (here T = D, which contains every removed original target) and one
baseline plan per goal; each step is [result, op, left, right] in execution order. Conversion to
the repository Recipe order (op, left, right, result) happens only in `step_to_recipe`.
"""
from __future__ import annotations

import itertools
import json
import os
import time
from collections import Counter

from .helper_pulse import decide
from .io import Program, Puzzle
from .path_relinking import closure
from .pulse_dag import DagState
from .pulse_types import (FEASIBLE, INFEASIBLE, UNKNOWN, BudgetExceeded, Limits, Query, Recipe,
                          replay_recipes)
from .verify import check_program
from .virtual_registers import squeeze

FIXTURE_VERSION = 1
FUNNEL_KEYS = (
    "generated", "distinct", "invalid", "too_big", "k_negative", "k_excluded", "k_eligible",
    "differs_from_control", "oracle_called", "infeasible", "unknown", "feasible",
    "witness_bad", "cyclic", "virtual_gain", "virtual_saved", "alloc_fail", "belady",
    "replay_fail", "no_strict_gain", "accepted", "saved")


def new_funnel() -> dict:
    return {k: 0 for k in FUNNEL_KEYS} | {"by_k": Counter(), "excluded_reasons": Counter()}


# --------------------------------------------------------------------------- fixture conversion
def recipe_to_step(r) -> list:
    """Repository Recipe (op, left, right, result) -> fixture step [result, op, left, right]."""
    op, a, b, z = r
    return [int(z), op, int(a), int(b)]


def step_to_recipe(s) -> Recipe:
    """Fixture step [result, op, left, right] -> repository Recipe (op, left, right, result)."""
    z, op, a, b = s
    return Recipe(op, int(a), int(b), int(z))


def replay_steps(S, steps, limit, *, forbid_dup=True) -> set:
    """Independent replay of a fixture witness: operands held, exact positive arithmetic within
    limit, no duplicate writes (and no write of a value already in S). Returns the held set."""
    have = set(S)
    seen = set()
    for s in steps:
        if not (isinstance(s, (list, tuple)) and len(s) == 4):
            raise ValueError(f"malformed step {s!r}")
        z, op, a, b = s
        if forbid_dup and (z in seen or z in S):
            raise ValueError(f"duplicate write {z}")
        seen.add(z)
        replay_recipes(have, [step_to_recipe(s)], limit)
        have.add(z)
    return have


# --------------------------------------------------------------------------- DAG view
class Overlap:
    """Bitmask view of a DagState: node i <-> bit i in source (topological) order."""

    def __init__(self, st: DagState):
        self.st = st
        self.nodes = st.nodes                       # sorted by first production -> topological
        self.idx = {v: i for i, v in enumerate(self.nodes)}
        n = len(self.nodes)
        self.anc = [0] * n                           # strict non-start ancestors
        for i, v in enumerate(self.nodes):
            _, a, b = st.defs[v]
            m = 0
            for x in (a, b):
                j = self.idx.get(x)
                if j is not None:
                    m |= (1 << j) | self.anc[j]
            self.anc[i] = m
        self.desc = [0] * n                          # strict descendants
        for i in range(n - 1, -1, -1):
            m = 0
            for u in st.users[self.nodes[i]]:
                j = self.idx[u]
                m |= (1 << j) | self.desc[j]
            self.desc[i] = m
        self.users_mask = [self.bits(st.users[v]) for v in self.nodes]
        self.target_mask = 0
        for t in st.targets:
            if t in self.idx:
                self.target_mask |= 1 << self.idx[t]

    def bits(self, vals) -> int:
        m = 0
        for v in vals:
            m |= 1 << self.idx[v]
        return m

    def k_of(self, N: int):
        """(k, D mask) for cut mask N without building sets."""
        D = 0
        i = 0
        m = N
        while m:
            if m & 1 and (((self.target_mask >> i) & 1) or (self.users_mask[i] & ~N)):
                D |= 1 << i
            m >>= 1
            i += 1
        return bin(N).count("1") - 1 - bin(D).count("1"), D

    def vals(self, mask) -> list:
        out = []
        i = 0
        while mask:
            if mask & 1:
                out.append(self.nodes[i])
            mask >>= 1
            i += 1
        return out

    def union(self, arr, mask) -> int:
        m = 0
        i = 0
        while mask:
            if mask & 1:
                m |= arr[i]
            mask >>= 1
            i += 1
        return m

    def convex(self, N: int, cap: int) -> int | None:
        """Smallest convex superset of N (adds kept values between N and N), None above cap."""
        while True:
            bad = self.union(self.desc, N) & self.union(self.anc, N) & ~N
            if not bad:
                return N
            N |= bad
            if bin(N).count("1") > cap:
                return None

    def private_extend(self, N: int, cap: int) -> int:
        """Add private non-target operands (all users inside N), like DagState.neighbourhood."""
        st = self.st
        changed = True
        while changed and bin(N).count("1") < cap:
            changed = False
            for v in self.vals(N):
                _, a, b = st.defs[v]
                for x in (a, b):
                    j = self.idx.get(x)
                    if j is None or (N >> j) & 1 or x in st.targets:
                        continue
                    if self.bits(st.users[x]) & ~N == 0 and bin(N).count("1") < cap:
                        N |= 1 << j
                        changed = True
        return N


def private_cone_shaped(st: DagState, N: frozenset, cap: int) -> bool:
    """True if N is reachable by the control's neighbourhood rule: DagState.neighbourhood(seeds,
    cap) == N for some seed set of size <= 3 (the control's sampler draws 1-3 seeds)."""
    must = [v for v in N if v in st.targets or not (st.users[v] <= N)
            or not any(v in st.defs[u][1:] for u in N)]
    if len(must) > 3:
        return False
    if frozenset(st.neighbourhood(set(must), cap)) == N:
        return True
    # extra seeds can only help through nodes the forced seeds did not reach
    rest = sorted(set(N) - st.neighbourhood(set(must), cap))
    for extra in range(1, 4 - len(must)):
        for add in itertools.combinations(rest, extra):
            if frozenset(st.neighbourhood(set(must) | set(add), cap)) == N:
                return True
    return False


# --------------------------------------------------------------------------- cuts
class Cut:
    __slots__ = ("N", "D", "S", "k", "anchor", "roots", "kind", "with_anchor", "differs",
                 "reason", "plans")

    def __init__(self, N, anchor, roots, kind, with_anchor):
        self.N = frozenset(N)
        self.anchor = anchor
        self.roots = tuple(roots)
        self.kind = kind
        self.with_anchor = with_anchor
        self.D = self.S = None
        self.k = None
        self.differs = None
        self.reason = ""
        self.plans = None


def make_cut(ov: Overlap, N: int, meta) -> Cut:
    return Cut(ov.vals(N), *meta)


def describe(st: DagState, cut: Cut, cap: int = 12, check_control: bool = True) -> Cut:
    """Fill D, S, k, validity (reason == '' when valid) and the control-shape flag."""
    N = cut.N
    cut.D = st.obligations(N)
    bad = set(N) | st.descendants(N)
    cut.S = frozenset(st.starts) | frozenset(v for v in st.defs if v not in bad)
    cut.k = len(N) - 1 - len(cut.D)
    cut.reason = validate(st, cut)
    if check_control:
        cut.differs = not private_cone_shaped(st, N, cap)
    return cut


def validate(st: DagState, cut: Cut) -> str:
    """'' if the cut is safe: D nonempty, D disjoint from S, S executable from the starts by the
    kept definitions in source order, no S value depends on N, and every baseline plan replays."""
    N, D, S = cut.N, cut.D, cut.S
    if not D:
        return "no_obligations"
    if D & S:
        return "D_meets_S"
    have = set(st.starts)
    for v in sorted((v for v in S if v not in st.starts), key=lambda v: st.pos[v]):
        op, a, b = st.defs[v]
        if a not in have or b not in have:
            return "S_not_executable"
        if a in N or b in N:
            return "S_imports_N"
        have.add(v)
    plans = baseline_plans(st, cut)
    if plans is None:
        return "plan_not_self_contained"
    for p in plans:
        try:
            replay_steps(S, p["steps"], st.puzzle.value_limit)
        except ValueError:
            return "plan_replay_fail"
    cut.plans = plans
    return ""


def baseline_plans(st: DagState, cut: Cut):
    """One plan per goal in D: its ancestor closure inside N, source order, ending with the goal."""
    out = []
    for g in sorted(cut.D):
        need = set()
        stack = [g]
        while stack:
            v = stack.pop()
            if v in need:
                continue
            if v not in cut.N:
                if v not in cut.S:
                    return None          # descendant leak: operand neither in N nor in S
                continue
            need.add(v)
            _, a, b = st.defs[v]
            stack += [a, b]
        steps = []
        for v in sorted(need, key=lambda v: st.pos[v]):
            op, a, b = st.defs[v]
            steps.append([int(v), op, int(a), int(b)])
        if steps[-1][0] != g:
            return None
        out.append({"goal": int(g), "steps": steps})
    return out


def generate(st: DagState, ov: Overlap | None = None, cap: int = 12, max_group: int = 4,
             max_pairs_from: int = 10, funnel: dict | None = None, deadline: float | None = None):
    """Distinct shared-boundary cuts, deterministic order. Anchors are shared helpers (>= 2
    users) and targets with users (targets used as helpers). Roots are (a) targets below the
    anchor or (b) the anchor's direct users. A group of 2..max_group roots gives the core
    {anchor} | roots | (descendants(anchor) & ancestors(roots)), with and without the anchor,
    extended by private cones and made convex (cap nodes)."""
    ov = ov or Overlap(st)
    funnel = funnel if funnel is not None else new_funnel()
    seen = set()
    for h in ov.nodes:
        if deadline is not None and time.process_time() > deadline:
            return
        users = st.users[h]
        if len(users) < 2 and h not in st.targets:
            continue
        if not users:
            continue
        i = ov.idx[h]
        dh = ov.desc[i]
        for kind in ("targets", "users"):
            if kind == "targets":
                cand_mask = dh & ov.target_mask
            else:
                cand_mask = ov.bits(users)
            cands = []
            for r in ov.vals(cand_mask):
                core_r = (dh & ov.anc[ov.idx[r]]) | (1 << ov.idx[r])
                if bin(core_r).count("1") + 1 <= cap:
                    cands.append((r, core_r))
            if len(cands) < 2:
                continue
            groups = []
            if len(cands) <= max_pairs_from:
                for s in range(2, max_group + 1):
                    groups += itertools.combinations(range(len(cands)), s)
            else:   # consecutive windows (source order) plus all pairs among the nearest
                for s in range(2, max_group + 1):
                    groups += [tuple(range(j, j + s)) for j in range(len(cands) - s + 1)]
                groups += [g for g in itertools.combinations(range(max_pairs_from), 2)
                           if g[1] - g[0] > 1]
            for g in groups:
                core = 0
                for j in g:
                    core |= cands[j][1]
                roots = tuple(cands[j][0] for j in g)
                for with_anchor in (True, False):
                    funnel["generated"] += 1
                    N = core | (1 << i) if with_anchor else core
                    if bin(N).count("1") > cap:
                        funnel["too_big"] += 1
                        continue
                    N = ov.private_extend(N, cap)
                    N = ov.convex(N, cap)
                    if N is None:
                        funnel["too_big"] += 1
                        continue
                    if N in seen:
                        continue
                    seen.add(N)
                    funnel["distinct"] += 1
                    yield N, (h, roots, kind, with_anchor)


# --------------------------------------------------------------------------- repair
def splice(st: DagState, cut: Cut, recipes):
    """Definition table and positions with N replaced by the witness; None if cyclic."""
    defs = {v: d for v, d in st.defs.items() if v not in cut.N}
    pos = dict(st.pos)
    p0 = min(st.pos[v] for v in cut.N)
    for j, r in enumerate(recipes):
        defs[r.result] = (r.op, r.left, r.right)
        pos[r.result] = p0 - 1 + (j + 1) / (len(recipes) + 1)
    starts = set(st.puzzle.starting_values)
    roots = [t for t in st.puzzle.targets if t not in starts]
    needed = closure(defs, roots, starts, pos)
    if needed is None:
        return None
    return defs, pos, needed


def try_cut(st: DagState, cut: Cut, lim: Limits, funnel: dict, k2_seconds: float = 0.5,
            kmax: int = 2, events: list | None = None, cap: int = 12):
    """Run the oracle on a described, valid cut. Returns a verified strictly shorter program or
    None (incumbent kept)."""
    pz = st.puzzle
    k = cut.k
    funnel["oracle_called"] += 1
    q = Query(cut.S, cut.D, cut.D, pz.value_limit)
    sub = lim if k < 2 else Limits(deadline=min(lim.deadline, time.monotonic() + k2_seconds),
                                   max_nodes=lim.max_nodes)
    d = decide(q, k, sub)
    if sub is not lim:
        lim.nodes += sub.nodes
    ev = {"N": sorted(cut.N), "D": sorted(cut.D), "k": k, "status": d.status,
          "differs": cut.differs}
    if events is not None:
        events.append(ev)
    if d.status == INFEASIBLE:
        funnel["infeasible"] += 1
        return None
    if d.status != FEASIBLE:
        funnel["unknown"] += 1
        if sub is lim:
            lim.check()            # propagate the outer budget
        return None
    funnel["feasible"] += 1
    if cut.differs is None:
        cut.differs = not private_cone_shaped(st, cut.N, cap)
    ev["differs"] = cut.differs
    funnel["feasible_differs"] = funnel.get("feasible_differs", 0) + int(cut.differs)
    recs = tuple(d.recipes)
    try:
        held = replay_recipes(cut.S, recs, pz.value_limit)
        if not cut.D <= held or len({r.result for r in recs}) != len(recs):
            raise ValueError("witness misses a goal or writes twice")
    except ValueError:
        funnel["witness_bad"] += 1
        ev["fail"] = "witness_bad"
        return None
    sp = splice(st, cut, recs)
    if sp is None:
        funnel["cyclic"] += 1
        ev["fail"] = "cyclic"
        return None
    defs, pos, needed = sp
    before = len(st.defs)
    after = len(needed)
    ev["virtual"] = [before, after]
    if after < before:
        funnel["virtual_gain"] += 1
        funnel["virtual_saved"] += before - after
    info: dict = {}
    prog = squeeze(pz, defs, pos, info)
    ev["exact_fit"] = info.get("exact_fit")
    if prog is None:
        funnel["alloc_fail"] += 1
        ev["fail"] = "alloc_fail"
        return None
    if not info.get("exact_fit"):
        funnel["belady"] += 1
    try:
        check_program(pz, prog)
    except Exception:  # noqa: BLE001
        funnel["replay_fail"] += 1
        ev["fail"] = "replay_fail"
        return None
    ev["physical"] = [len(st.program), len(prog)]
    if len(prog) >= len(st.program):
        funnel["no_strict_gain"] += 1
        ev["fail"] = "no_strict_gain"
        return None
    return [tuple(x) for x in prog]


def improve(puzzle: Puzzle, program: Program, cpu_seconds: float = 2.0, cap: int = 12,
            kmax: int = 2, k2_seconds: float = 0.5, only_differs: bool = False,
            funnel: dict | None = None, events: list | None = None,
            max_nodes: int | None = None) -> Program:
    """Overlap arm: CPU budget includes lifting, indexing, generation, oracle, squeeze and
    verification. Cuts are tried in order of k, then size. Restarts after every acceptance."""
    t_cpu_end = time.process_time() + cpu_seconds
    t_wall_end = time.monotonic() + cpu_seconds
    funnel = funnel if funnel is not None else new_funnel()
    best = [tuple(i) for i in program]
    check_program(puzzle, best)
    lim = Limits(deadline=t_wall_end, max_nodes=max_nodes if max_nodes is not None else 10**12)
    try:
        while True:
            st = DagState(puzzle, best)
            ov = Overlap(st)
            queue = []
            for N, meta in generate(st, ov, cap=cap, funnel=funnel, deadline=t_cpu_end):
                k, _ = ov.k_of(N)
                if k < 0:
                    funnel["k_negative"] += 1
                    continue
                funnel["by_k"][k] += 1
                if k > kmax:
                    funnel["k_excluded"] += 1
                    continue
                queue.append((k, bin(N).count("1"), N, meta))
            if time.process_time() > t_cpu_end:
                raise BudgetExceeded("cpu")
            queue.sort(key=lambda x: x[:3])
            accepted = None
            for k, _, N, meta in queue:
                if time.process_time() > t_cpu_end:
                    raise BudgetExceeded("cpu")
                c = describe(st, make_cut(ov, N, meta), cap, check_control=only_differs)
                if c.reason:
                    funnel["invalid"] += 1
                    funnel["excluded_reasons"][c.reason] += 1
                    continue
                if only_differs and not c.differs:
                    continue
                funnel["k_eligible"] += 1
                prog = try_cut(st, c, lim, funnel, k2_seconds, kmax, events, cap)
                if prog is not None:
                    accepted = prog
                    break
            if accepted is None:
                break
            funnel["accepted"] += 1
            funnel["saved"] += len(best) - len(accepted)
            best = accepted
    except BudgetExceeded:
        funnel["budget_stop"] = funnel.get("budget_stop", 0) + 1
    check_program(puzzle, best)
    return best


# --------------------------------------------------------------------------- export
def fixture_records(puzzle: Puzzle, st: DagState, cuts, start_index: int = 0, extra=None):
    """(fixture v1 record, sidecar meta) pairs for valid cuts with k >= 0."""
    out = []
    for n, c in enumerate(cuts, start_index):
        if c.reason or c.k is None or c.k < 0:
            continue
        cid = f"{puzzle.id}/u4c{n:05d}"
        rec = {"version": FIXTURE_VERSION, "id": cid, "limit": int(puzzle.value_limit),
               "S": sorted(int(v) for v in c.S), "D": sorted(int(v) for v in c.D),
               "T": sorted(int(v) for v in c.D), "plans": c.plans}
        meta = {"id": cid, "puzzle": puzzle.id, "N": sorted(int(v) for v in c.N),
                "k": c.k, "baseline_writes": len(c.N),
                "removed_targets": sorted(int(v) for v in c.N if v in st.targets),
                "anchor": int(c.anchor), "roots": [int(r) for r in c.roots], "kind": c.kind,
                "with_anchor": c.with_anchor, "differs_from_control": bool(c.differs),
                "incumbent_len": len(st.program), "incumbent_defs": len(st.defs),
                "T_semantics": "T = D (all removed original targets are in D)"}
        if extra:
            meta.update(extra.get(cid, {}))
        out.append((rec, meta))
    return out


def validate_record(rec: dict) -> None:
    """Fixture v1 checks used before export (and usable by any consumer)."""
    keys = {"version", "id", "limit", "S", "D", "T", "plans"}
    if set(rec) != keys or rec["version"] != FIXTURE_VERSION:
        raise ValueError("bad keys/version")
    for k in ("S", "D", "T"):
        a = rec[k]
        if a != sorted(set(a)) or not all(type(v) is int and 1 <= v <= rec["limit"] for v in a):
            raise ValueError(f"{k} not sorted unique ints in range")
    if set(rec["D"]) & set(rec["S"]):
        raise ValueError("D meets S")
    if not set(rec["D"]) <= set(rec["T"]):
        raise ValueError("D not in T")
    goals = [p["goal"] for p in rec["plans"]]
    if not set(rec["D"]) <= set(goals):
        raise ValueError("goal without plan")
    for p in rec["plans"]:
        if p["steps"][-1][0] != p["goal"]:
            raise ValueError("plan does not end with its goal")
        replay_steps(rec["S"], p["steps"], rec["limit"])


def write_jsonl_atomic(path: str, rows) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        for r in rows:
            f.write(json.dumps(r, separators=(",", ":")) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
