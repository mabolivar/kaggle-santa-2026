"""Wave 4 J (w4_joint): opportunity audit, frozen windows, joint recipe selection and replayable physical splices.

Everything here is deterministic. Value arithmetic and legality follow `w4_contract` (positive, <= limit, exact /).
A *window* is a contiguous block [s, e) of an exact-fit physical program (every write is the first production of a
new value, so the program is the emission of a value DAG).  The window is repaired at DAG level (values and
definitions) and re-allocated on the WHOLE puzzle by the frozen common allocator `rank_schedule.schedule_squeeze`;
`check_program` is the only judge of the final length.
"""
from __future__ import annotations

import hashlib
import itertools
import json
from collections import defaultdict

from . import w4_contract as C
from .io import Puzzle
from .path_relinking import closure, lift
from .verify import check_program

MAXV = 1 << 62


# ------------------------------------------------------------------------------------------------ J1 audit
def _ap(op, a, b):
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op == "*":
        return a * b
    return a // b


def versioned_replay(puzzle: Puzzle, prog) -> dict:
    """Replay with a new version id per write. Version ids: write index i >= 0, start slot k -> -1-k.
    Returns writes (deps, last use, first-seen), plus the register file / version file at every boundary on demand."""
    nreg = puzzle.registers
    regs = [None] * nreg
    ver = [None] * nreg
    for k, v in enumerate(puzzle.starting_values):
        regs[k], ver[k] = v, -1 - k
    starts = set(puzzle.starting_values)
    targets = set(puzzle.targets) - starts
    seen = set(starts)
    last_read: dict[int, int] = {}
    writes = []
    for i, (op, ra, rb, d) in enumerate(prog):
        a, b = regs[ra], regs[rb]
        va, vb = ver[ra], ver[rb]
        v = _ap(op, a, b)
        last_read[va] = i
        last_read[vb] = i
        writes.append(dict(i=i, op=op, ra=ra, rb=rb, dst=d, a=a, b=b, va=va, vb=vb, v=v, repeat=v in seen,
                           target=v in targets and v not in seen))
        regs[d], ver[d] = v, i
        seen.add(v)
    for w in writes:
        w["last_use"] = last_read.get(w["i"], -1)
    return dict(writes=writes, last_read=last_read, targets=targets, starts=starts)


def audit_program(puzzle: Puzzle, prog) -> dict:
    r = versioned_replay(puzzle, prog)
    W = r["writes"]
    n = len(W)
    distinct = len({w["v"] for w in W} - r["starts"])
    repeats = sum(1 for w in W if w["repeat"])
    first_seen = {w["v"]: w["i"] for w in reversed(W) if w["target"]}          # first production index of targets
    unread = sum(1 for w in W if w["last_use"] < 0 and not w["target"])
    ntar = len(r["targets"])
    return dict(n_writes=n, n_distinct=distinct, repeats=repeats, ceiling=n - distinct, unread_non_target=unread,
                n_targets=ntar, targets_first_seen=len(first_seen), exact_fit=(repeats == 0))


# ------------------------------------------------------------------------------------------------ DAG / windows
def prog_dag(puzzle: Puzzle, prog):
    """(defs, pos, order, exact) with order = values by first production; exact iff every write is a new value
    and the closure of the targets is the whole program (no dead or repeated write)."""
    defs, pos = lift(puzzle, prog)
    order = sorted(defs, key=lambda v: pos[v])
    return defs, pos, order, len(defs) == len(prog)


def prefix_hash(prog, s: int) -> str:
    return hashlib.sha256(json.dumps([list(i) for i in prog[:s]], separators=(",", ":")).encode()).hexdigest()


def window_info(puzzle: Puzzle, prog, s: int, e: int) -> dict:
    """Window [s, e) of an exact-fit program: values, demands (targets and values read by the untouched suffix),
    entry registers and available operand values, exit register identities."""
    defs, pos, order, exact = prog_dag(puzzle, prog)
    if not exact:
        raise ValueError("not exact-fit")
    starts = set(puzzle.starting_values)
    targets = set(puzzle.targets) - starts
    vr = versioned_replay(puzzle, prog)
    Wr = vr["writes"]
    vals = [Wr[i]["v"] for i in range(s, e)]
    Wset = set(vals)
    reads_after = set()
    for w in Wr[e:]:
        reads_after.add(w["a"])
        reads_after.add(w["b"])
    demands = [v for v in vals if v in targets or v in reads_after]
    # entry register file and future-live operand values
    regs = [None] * puzzle.registers
    ver = [None] * puzzle.registers
    for k, v in enumerate(puzzle.starting_values):
        regs[k], ver[k] = v, -1 - k
    snap_entry = snap_exit = None
    for i in range(0, len(prog) + 1):
        if i == s:
            snap_entry = (list(regs), list(ver))
        if i == e:
            snap_exit = (list(regs), list(ver))
        if i < len(prog):
            w = Wr[i]
            regs[w["dst"]], ver[w["dst"]] = w["v"], i
    er, ev = snap_entry
    xr, xv = snap_exit
    lr = vr["last_read"]
    live_in = sorted({v for v, vv in zip(er, ev) if v is not None and lr.get(vv, -1) >= s})
    A = sorted(set(live_in) | starts)
    live_outs = [[k, v] for k, (v, vv) in enumerate(zip(xr, xv)) if v is not None and lr.get(vv, -1) >= e]
    produced_before = {Wr[i]["v"] for i in range(s)}
    return dict(s=s, e=e, vals=vals, W=Wset, demands=demands, A=A, entry_regs=er, live_outs=live_outs,
                suffix_uses=sorted(reads_after), seen_targets=sorted((targets & produced_before) | (set(puzzle.targets) & starts)),
                remaining_goals=sorted(targets - produced_before), defs=defs, pos=pos,
                free_slots=[k for k, (v, vv) in enumerate(zip(er, ev)) if v is None or lr.get(vv, -1) < s],
                prefix_hash=prefix_hash(prog, s))


def freeze_windows(puzzle: Puzzle, prog, kmax: int = 10, kmin: int = 4, region_frac: float = 1 / 3,
                   min_demands: int = 2) -> list[dict]:
    """Frozen deterministic window list (<= 2): the suffix (last kmax writes) and the first region of kmax writes
    at index >= floor(len/3) (prefix order) that does not overlap the suffix and has >= min_demands demands.
    Eligibility needs an exact-fit program, len >= 2*kmax+2 and >= min_demands demands. Independent of outcomes."""
    L = len(prog)
    out = []
    defs, pos, order, exact = prog_dag(puzzle, prog)
    if not exact or L < 2 * kmax + 2:
        return out
    cand = [("suffix", L - kmax, L)]
    for s in range(int(L * region_frac), L - kmax):
        if s + kmax > L - kmax:
            break
        if len(window_info(puzzle, prog, s, s + kmax)["demands"]) >= min_demands:
            cand.append(("region", s, s + kmax))
            break
    for kind, s, e in cand:
        wi = window_info(puzzle, prog, s, e)
        if len(wi["demands"]) >= min_demands:
            out.append(dict(kind=kind, s=s, e=e, n_demands=len(wi["demands"])))
    return out


def window_state(puzzle: Puzzle, prog, wi: dict, split: str, kind: str) -> dict:
    """w4_contract state record (scope fixed_window)."""
    return C.make_state(parent=puzzle.id, split=split, episode=0, step=wi["s"], prefix_hash=wi["prefix_hash"],
                        registers=wi["entry_regs"], seen_targets=wi["seen_targets"],
                        remaining_goals=wi["remaining_goals"], value_limit=puzzle.value_limit,
                        live_outs=wi["live_outs"], suffix_uses=wi["suffix_uses"], free_slots=wi["free_slots"],
                        local_goals=wi["demands"], budget=wi["e"] - wi["s"], scope="fixed_window")


# ------------------------------------------------------------------------------------------------ recipes
def canon(op, a, b):
    if op in "+*" and a > b:
        a, b = b, a
    return (op, a, b)


def partners(t: int, x: int, L: int):
    """All ways to write t as a single operation with x as one operand: yields (def, y) where def=(op,a,b) is
    canonical and y is the OTHER operand, positive and <= L."""
    out = []
    y = t - x
    if y > 0:
        out.append((canon("+", x, y), y))
    y = x - t                                    # t = x - y
    if y > 0:
        out.append((("-", x, y), y))
    y = t + x                                    # t = y - x
    if y <= L:
        out.append((("-", y, x), y))
    if t % x == 0:
        y = t // x
        out.append((canon("*", x, y), y))
    if x % t == 0:                               # t = x / y
        y = x // t
        out.append((("/", x, y), y))
    y = t * x                                    # t = y / x
    if y <= L:
        out.append((("/", y, x), y))
    return out


def one_write_values(A, D, L):
    """value -> canonical def for every value one legal write over A, excluding values already available/demanded."""
    skip = set(A) | set(D)
    H = {}
    As = sorted(A)
    for i, x in enumerate(As):
        for y in As[i:]:
            for op in "+*":
                v = x + y if op == "+" else x * y
                if v <= L and v not in skip and v not in H:
                    H[v] = (op, x, y)
        for y in As:
            if x > y and x - y not in skip and (x - y) not in H:
                H[x - y] = ("-", x, y)
            if y and x % y == 0 and x // y not in skip and (x // y) not in H and x // y != x:
                H[x // y] = ("/", x, y)
    return H


def gen_recipes(t: int, A, D, L: int, H1: dict, a3: int = 40, cap_r3: int = 2000, diamond: bool = True):
    """Expanded recipe pool for demand t (<= 3 writes): direct a op b; q x b +- r / h +- d style two-write; chains
    (two helpers) and two independent helpers.  Operands: A (entry values) and other demands (cross-demand deps)."""
    P = set(A) | (set(D) - {t})
    Dset = set(D)
    out: dict[tuple, dict] = {}

    def add(nodes):
        key = tuple(nodes)
        if key in out:
            return
        used = set()
        for v, op, a, b in nodes:
            used.update((a, b))
        helpers = tuple(n[0] for n in nodes[:-1])
        deps = frozenset(x for x in used if x in Dset and x != t)
        out[key] = dict(nodes=key, deps=deps, cost=len(key), helpers=helpers)

    Ps = sorted(P)
    for x in Ps:
        for d, h in partners(t, x, L):                     # t = x op h
            if h in P:
                add([(t,) + d])
            elif h in H1 and h != t and h not in Dset:
                add([(h,) + H1[h], (t,) + d])
            elif 0 < h <= L and h != t and h not in Dset:
                pass
    # three writes: chain (t = x op h, h = z op h1, h1 in H1) and two independent helpers
    A3 = Ps if len(Ps) <= a3 else Ps[:a3]
    n3 = 0
    for x in Ps:
        for d, h in partners(t, x, L):
            if h in P or h in H1 or h == t or h in Dset or not (0 < h <= L):
                continue
            for z in A3:
                for d2, h1 in partners(h, z, L):
                    if h1 in H1 and h1 not in P and h1 != t and h1 not in Dset and h1 != h and n3 < cap_r3:
                        add([(h1,) + H1[h1], (h,) + d2, (t,) + d])
                        n3 += 1
    for hv in sorted(H1):
        for d, y in partners(t, hv, L):
            if y in H1 and y >= hv and y != t:
                add([(hv,) + H1[hv], (y,) + H1[y], (t,) + d])
    if diamond:
        # pool v2 (added after the v1 diagnosis): t = h op g and h = z op g, helper g (one write over A) used twice:
        # e.g. t = X/8 - 8 with 8 = 1+7 (the helper is both the divisor and the subtrahend)
        for g in sorted(H1):
            for d, h in partners(t, g, L):
                if h in P or h in H1 or h == t or h in Dset or not (0 < h <= L):
                    continue
                for d2, z in partners(h, g, L):              # h = z op g with z available
                    if z in P and n3 < cap_r3 * 2:
                        add([(g,) + H1[g], (h,) + d2, (t,) + d])
                        n3 += 1
    return list(out.values())


def original_recipes(defs, wi: dict) -> dict:
    """Original recipe of every demand: closure within the window, stopping at entry values and at other demands."""
    W, D = wi["W"], set(wi["demands"])
    res = {}
    for t in wi["demands"]:
        seen, order = set(), []

        def visit(v, root=False):
            if v in seen:
                return
            seen.add(v)
            _, a, b = defs[v]
            for x in (a, b):
                if x in W and x not in D:
                    visit(x)
            order.append(v)

        visit(t, True)
        nodes = tuple((v,) + tuple(defs[v]) for v in order)
        used = {x for n in nodes for x in n[2:]}
        res[t] = dict(nodes=nodes, deps=frozenset(x for x in used if x in D and x != t), cost=len(nodes),
                      helpers=tuple(n[0] for n in nodes[:-1]), orig=True)
    return res


def build_pool(puzzle: Puzzle, defs, wi: dict, cap: int = 8, shared_slots: int = 2, uncapped: bool = False):
    """Per-demand recipe pools. Returns (pools, log) with pools[t] = list of recipes (original first)."""
    L = puzzle.value_limit
    D = wi["demands"]
    A = wi["A"]
    H1 = one_write_values(A, D, L)
    orig = original_recipes(defs, wi)
    full = {}
    for t in D:
        gen = gen_recipes(t, A, D, L, H1)
        okeys = {orig[t]["nodes"]}
        full[t] = [r for r in gen if r["nodes"] not in okeys]
        for r in full[t]:
            r["orig"] = False
    # shared helper index: helper values appearing in recipes of >= 2 demands (originals included)
    owners = defaultdict(set)
    for t in D:
        for r in full[t] + [orig[t]]:
            for h in r["helpers"]:
                owners[h].add(t)
    shared = {h for h, o in owners.items() if len(o) >= 2}
    pools, log = {}, {}
    for t in D:
        cand = sorted(full[t], key=lambda r: (r["cost"], r["nodes"]))
        if uncapped:
            pools[t] = [orig[t]] + cand
            log[t] = dict(generated=len(full[t]), kept=len(pools[t]), discarded=0, shared_kept=0)
            continue
        sh = [r for r in cand if any(h in shared for h in r["helpers"])]
        chosen = [orig[t]]
        for r in sh[:shared_slots]:
            chosen.append(r)
        ck = {r["nodes"] for r in chosen}
        for r in cand:
            if len(chosen) >= cap:
                break
            if r["nodes"] not in ck:
                chosen.append(r)
                ck.add(r["nodes"])
        pools[t] = chosen
        log[t] = dict(generated=len(full[t]), kept=len(chosen), discarded=len(full[t]) + 1 - len(chosen),
                      shared_kept=sum(1 for r in chosen if any(h in shared for h in r["helpers"])),
                      shared_available=len(sh))
    return pools, log


# ------------------------------------------------------------------------------------------------ tuple selection
def merge(recs):
    """Union of recipe node lists. Returns (nodes dict v->(op,a,b), ok, reason). Rejects incompatible definitions
    of one value and cycles."""
    nd = {}
    for r in recs:
        for v, op, a, b in r["nodes"]:
            d = (op, a, b)
            if v in nd and nd[v] != d:
                return None, False, "incompatible"
            nd[v] = d
    state = {}

    def dfs(v):
        s = state.get(v)
        if s == 2:
            return True
        if s == 1:
            return False
        state[v] = 1
        _, a, b = nd[v]
        for x in (a, b):
            if x in nd and not dfs(x):
                return False
        state[v] = 2
        return True

    for v in nd:
        if not dfs(v):
            return None, False, "cycle"
    return nd, True, ""


def topo_nodes(nd):
    """Deterministic topological list of (v, op, a, b)."""
    out, seen = [], set()

    def visit(v):
        if v in seen:
            return
        seen.add(v)
        _, a, b = nd[v]
        for x in sorted((a, b)):
            if x in nd:
                visit(x)
        out.append((v,) + nd[v])

    for v in sorted(nd):
        visit(v)
    return out


def cartesian(pools: dict, D, topk: int = 3):
    """Plain enumeration of every recipe tuple. Returns (best list of (cost, idx tuple), n_tuples, n_valid)."""
    res = []
    ntu = nvalid = 0
    for idx in itertools.product(*[range(len(pools[t])) for t in D]):
        ntu += 1
        nd, ok, _ = merge([pools[t][i] for t, i in zip(D, idx)])
        if ok:
            nvalid += 1
            res.append((len(nd), idx))
    res.sort()
    return res[:topk], ntu, nvalid


def branch_and_bound(pools: dict, D, topk: int = 3, node_cap: int = 2_000_000):
    """Exact joint tuple search with a union lower bound. Returns (best list, visits, complete flag)."""
    D = list(D)
    best: list = []
    visits = [0]
    complete = [True]
    n = len(D)

    def kth():
        return best[topk - 1][0] if len(best) >= topk else MAXV

    def rec(k, chosen, nd):
        visits[0] += 1
        if visits[0] > node_cap:
            complete[0] = False
            return
        if k == n:
            if _acyclic(nd):
                best.append((len(nd), tuple(chosen)))
                best.sort()
                del best[topk:]
            return
        lb = len(nd) + (n - k)
        if lb > kth():
            return
        t = D[k]
        for i, r in enumerate(pools[t]):
            nd2 = dict(nd)
            ok = True
            for v, op, a, b in r["nodes"]:
                d = (op, a, b)
                if v in nd2 and nd2[v] != d:
                    ok = False
                    break
                nd2[v] = d
            if not ok:
                continue
            if len(nd2) + (n - k - 1) > kth():
                continue
            chosen.append(i)
            rec(k + 1, chosen, nd2)
            chosen.pop()

    rec(0, [], {})
    return best, visits[0], complete[0]


def _acyclic(nd) -> bool:
    state = {}

    def dfs(v):
        s = state.get(v)
        if s == 2:
            return True
        if s == 1:
            return False
        state[v] = 1
        _, a, b = nd[v]
        for x in (a, b):
            if x in nd and not dfs(x):
                return False
        state[v] = 2
        return True

    return all(dfs(v) for v in nd)


def arm_B(pools, D):
    nd, ok, _ = merge([pools[t][0] for t in D])
    return nd


def arm_I(pools, D):
    """Cheapest recipe per demand (ties: pool order), then merge; a recipe that conflicts with the merged union
    falls back to the demand's original; if even that conflicts the whole window falls back to B."""
    picks = []
    for t in D:
        picks.append(min(range(len(pools[t])), key=lambda i: (pools[t][i]["cost"], i)))
    nd, ok, why = merge([pools[t][i] for t, i in zip(D, picks)])
    if ok:
        return nd, picks, ""
    cur, idx = [], []
    for t, i in zip(D, picks):
        for j in (i, 0):
            nd, ok, _ = merge(cur + [pools[t][j]])
            if ok:
                cur.append(pools[t][j])
                idx.append(j)
                break
        else:
            return arm_B(pools, D), [0] * len(D), "fallback_B"
    nd, ok, _ = merge(cur)
    return nd, idx, "partial_fallback"


# ------------------------------------------------------------------------------------------------ splice
def splice_dag(defs, pos, wi: dict, nd_new: dict):
    """Replace the window values by `nd_new` (v -> (op,a,b)). Window values keep their original position, helpers
    that were not in the window get none (scheduled just before their first user)."""
    W = wi["W"]
    d2 = {v: d for v, d in defs.items() if v not in W}
    p2 = {v: p for v, p in pos.items() if v not in W}
    for v, d in nd_new.items():
        d2[v] = tuple(d)
        if v in W:
            p2[v] = pos[v]
        else:
            p2.pop(v, None)
    return d2, p2


def full_program(puzzle: Puzzle, defs, pos, info=None):
    """Common allocator + whole-puzzle check_program. Returns program or None."""
    from .rank_schedule import schedule_squeeze
    info = info if info is not None else {}
    prog = schedule_squeeze(puzzle, defs, pos, info)
    if prog is None:
        return None
    try:
        check_program(puzzle, prog)
    except Exception as e:                            # noqa: BLE001
        info["verify_error"] = repr(e)[:120]
        return None
    return prog


def program_sha(prog) -> str:
    return hashlib.sha256(json.dumps([list(i) for i in prog], separators=(",", ":")).encode()).hexdigest()


# ------------------------------------------------------------------------------------------------ candidate export
def ready_writes(nodes, A):
    """Writes of a plan whose both operands are already available (entry values)."""
    Aset = set(A)
    return [n for n in nodes if n[2] in Aset and n[3] in Aset]


def cli(name, rest):          # pragma: no cover - dispatcher stub (the real drivers live in scripts/w4_joint.py)
    raise SystemExit(f"mode {name} is implemented in scripts/w4_joint_run.py")


def physical_trial(puzzle: Puzzle, prog, s: int, e: int, nodes) -> dict:
    """Splice `nodes` (iterable of (v, op, a, b)) in place of window [s, e) of an exact-fit program, allocate the
    WHOLE puzzle with the common allocator and verify with check_program. Never trusts the virtual count."""
    defs, pos, order, exact = prog_dag(puzzle, prog)
    wi = window_info(puzzle, prog, s, e)
    nd = {int(v): (op, int(a), int(b)) for v, op, a, b in nodes}
    avail = set(wi["A"])
    # legality of every write: operands defined before use, positive, <= limit, exact division
    seen = set(avail)
    for v, op, a, b in topo_nodes(nd):
        if a not in seen or b not in seen or C.apply_op(op, a, b) != v or v > puzzle.value_limit:
            return dict(ok=False, reason="illegal_or_unavailable_write", virtual=len(nd), window=e - s)
        seen.add(v)
    if not set(wi["demands"]) <= set(nd):
        return dict(ok=False, reason="demand_missing", virtual=len(nd), window=e - s)
    d2, p2 = splice_dag(defs, pos, wi, nd)
    info: dict = {}
    new = full_program(puzzle, d2, p2, info)
    base = len(prog)
    if new is None:
        return dict(ok=False, reason="no_verified_program", virtual=len(nd), window=e - s, base=base, info=_slim(info))
    return dict(ok=True, virtual=len(nd), window=e - s, virtual_delta=len(nd) - (e - s), base=base, new=len(new),
                delta=len(new) - base, sha=program_sha(new), prog=[list(i) for i in new], info=_slim(info))


def _slim(info):
    return {k: v for k, v in info.items() if k in ("base_exact", "base_len", "new_exact", "new_len", "used", "peak_new",
                                                    "rebuilds_new", "failed", "verify_error", "n_orders")}
