"""Path relinking between programs of the same puzzle (prototype).

Design: report/path_relinking.md.

Representation
--------------
A program is lifted to a *definition table* ``defs[v] = (op, a, b)`` over
values (first definition of each value; registers are forgotten). A solution
is a choice of one definition per needed value; its cost is the number of
non-starting values in the ancestor closure of the targets. Every definition
is arithmetically valid wherever its operands exist (it was replayed under
the puzzle's rules), so a mixed table is valid iff it is closed, acyclic and
can be scheduled in <= 48 registers.

Move (initiating C -> guiding G): pick a value v whose definition differs and
adopt G's definition for v, either *truncated* (import G's ancestors of v only
down to values C already has; may create a cycle -> rejected) or *full*
(import G's whole ancestor cone of v; always acyclic). Unreferenced values
are garbage-collected by recomputing the closure. Greedy PR takes the move of
lowest resulting cost each step until C == G; the best feasible point on the
path is re-emitted with exact last-use register allocation and verified.
"""
from __future__ import annotations

import time

from .io import Program, Puzzle
from .verify import check_program

OPS = {"+": lambda a, b: a + b, "-": lambda a, b: a - b,
       "*": lambda a, b: a * b, "/": lambda a, b: a // b}


def lift(puzzle: Puzzle, program: Program):
    """Replay -> (defs, pos). pos[v] = index of the first production of v."""
    regs = [None] * puzzle.registers
    for k, v in enumerate(puzzle.starting_values):
        regs[k] = v
    starts = set(puzzle.starting_values)
    defs, pos = {}, {}
    for k, (op, i, j, d) in enumerate(program):
        a, b = regs[i], regs[j]
        v = OPS[op](a, b)
        regs[d] = v
        if v not in starts and v not in defs:
            defs[v] = (op, a, b)
            pos[v] = k
    return defs, pos


def closure(defs, roots, starts, pos=None):
    """Post-order list of needed non-start values, or None on a cycle / missing def.

    Children are visited in `pos` order when given (keeps the schedule close to
    the source programs)."""
    state = {}            # 1 = on stack, 2 = done
    out = []
    for r in roots:
        if r in starts or state.get(r) == 2:
            continue
        stack = [(r, 0)]
        while stack:
            v, phase = stack.pop()
            if phase == 1:
                state[v] = 2
                out.append(v)
                continue
            s = state.get(v)
            if s == 2:
                continue
            if s == 1:
                return None
            d = defs.get(v)
            if d is None:
                return None
            state[v] = 1
            stack.append((v, 1))
            kids = [x for x in (d[1], d[2]) if x not in starts]
            if len(kids) == 2 and pos is not None and pos.get(kids[0], 0) < pos.get(kids[1], 0):
                kids.reverse()          # stack: push later one first
            for x in kids:
                s2 = state.get(x)
                if s2 == 1:
                    return None
                if s2 is None:
                    stack.append((x, 0))
    return out


def emit(puzzle: Puzzle, defs, order):
    """Emit `order` (a topological list of values) with exact last-use register freeing.

    Returns a program or None if more than `registers` values are live."""
    n = puzzle.registers
    last = {}
    for i, v in enumerate(order):
        _, a, b = defs[v]
        last[a] = i
        last[b] = i
    where = {}
    free = []
    for r in range(n - 1, len(puzzle.starting_values) - 1, -1):
        free.append(r)
    for k, v in enumerate(puzzle.starting_values):
        if v in where or v not in last:
            free.append(k)              # duplicate or never-used starting value
        else:
            where[v] = k
    prog = []
    for i, v in enumerate(order):
        op, a, b = defs[v]
        ra, rb = where[a], where[b]
        for x in {a, b}:
            if last[x] == i:
                free.append(where.pop(x))
        if not free:
            return None
        d = free.pop()
        prog.append((op, ra, rb, d))
        if v in last:
            where[v] = d
        else:
            free.append(d)
    return prog


def kahn_order(defs, needed, starts, pos):
    """Topological order of `needed` that follows `pos` (source-program positions).

    Values without a position (imported / re-planned) are scheduled just
    before their first user, which keeps their live range short."""
    pos = dict(pos)
    users = {}
    for v in needed:
        _, a, b = defs[v]
        users.setdefault(a, []).append(v)
        users.setdefault(b, []).append(v)
    for v in reversed(needed):                  # needed is topological: users come later
        if v not in pos:
            us = users.get(v)
            pos[v] = (min(pos[u] for u in us) - 1e-6) if us else float(len(needed))
    import heapq
    indeg = {}
    for v in needed:
        _, a, b = defs[v]
        indeg[v] = len({x for x in (a, b) if x not in starts})
    heap = [(pos[v], v) for v in needed if indeg[v] == 0]
    heapq.heapify(heap)
    out = []
    while heap:
        _, v = heapq.heappop(heap)
        out.append(v)
        for u in set(users.get(v, ())):
            indeg[u] -= 1
            if indeg[u] == 0:
                heapq.heappush(heap, (pos[u], u))
    return out


def target_order(puzzle, pos):
    starts = set(puzzle.starting_values)
    ts = [t for t in puzzle.targets if t not in starts]
    return sorted(ts, key=lambda t: (pos.get(t, 1 << 30), t))


def realise(puzzle, defs, pos_list):
    """Schedule + allocate registers; return a verified program or None (width > 48)."""
    starts = set(puzzle.starting_values)
    roots = [t for t in puzzle.targets if t not in starts]
    needed = closure(defs, roots, starts)
    if needed is None:
        return None
    orders = [kahn_order(defs, needed, starts, pos) for pos in pos_list]
    for pos in pos_list:
        orders.append(closure(defs, target_order(puzzle, pos), starts, pos))
    orders.append(closure(defs, sorted(roots), starts))
    for order in orders:
        prog = emit(puzzle, defs, order)
        if prog is not None:
            check_program(puzzle, prog)
            return prog
    return None


def cone(defs, v, starts, stop=None):
    """Ancestor values of v in `defs` (incl. v). With `stop`, do not descend below values in stop."""
    out = {}
    stack = [v]
    while stack:
        x = stack.pop()
        if x in out or x in starts:
            continue
        d = defs[x]
        out[x] = d
        for y in (d[1], d[2]):
            if y not in out and y not in starts and (stop is None or y not in stop):
                stack.append(y)
    return out


def relink(puzzle: Puzzle, C, G, pos_c, pos_g, deadline, greedy=True, targets_only=False):
    """Greedy path relinking from definition table C toward G.

    Yields (cost, defs) for every strictly-better-than-start point on the path
    (and the start itself)."""
    starts = set(puzzle.starting_values)
    roots = [t for t in puzzle.targets if t not in starts]
    tset = set(roots)
    cur = {v: C[v] for v in closure(C, roots, starts)}
    cost0 = len(cur)
    points = []
    while time.time() < deadline:
        diff = [v for v in cur if v in G and cur[v] != G[v]]
        if targets_only:
            diff = [v for v in diff if v in tset]
        if not diff:
            break
        best = None
        for v in diff:
            for stop in (cur, None):
                imp = cone(G, v, starts, stop if stop is None else (cur.keys() - {v}))
                if stop is not None and len(imp) == len(cone(G, v, starts)):
                    continue                     # same as the full import
                nd = dict(cur)
                nd.update(imp)
                order = closure(nd, roots, starts)
                if order is None:
                    continue                     # cycle
                c = len(order)
                if best is None or c < best[0]:
                    best = (c, {x: nd[x] for x in order})
        if best is None:
            break
        cur = best[1]
        points.append((best[0], cur))
    return cost0, points


def path_relink_pool(puzzle: Puzzle, programs: list[Program], time_limit: float = 8.0,
                     max_pairs: int = 6):
    """Elite pool = given programs. Relink ordered pairs (best first), then descend.

    Returns (best_program, info)."""
    t0 = time.time()
    deadline = t0 + time_limit
    starts = set(puzzle.starting_values)
    roots = [t for t in puzzle.targets if t not in starts]
    lifted = []
    seen = set()
    for prog in sorted(programs, key=len):
        key = tuple(prog)
        if key in seen:
            continue
        seen.add(key)
        defs, pos = lift(puzzle, prog)
        order = closure(defs, roots, starts, pos)
        defs = {v: defs[v] for v in order}
        lifted.append((len(order), defs, pos, prog))
    lifted.sort(key=lambda x: x[0])
    best_prog = min(programs, key=len)
    info = {"pool": [len(p) for *_, p in lifted], "lifted": [c for c, *_ in lifted], "pairs": 0}
    # control: re-emit the best lifted table alone (dead code / duplicates removed)
    for c, defs, pos, prog in lifted:
        p2 = realise(puzzle, defs, [pos])
        if p2 is not None and len(p2) < len(best_prog):
            best_prog = p2
    info["reemit"] = len(best_prog)
    pairs = [(i, j) for i in range(len(lifted)) for j in range(len(lifted)) if i != j]
    pairs.sort(key=lambda ij: lifted[ij[0]][0] + lifted[ij[1]][0])
    for i, j in pairs[:max_pairs]:
        if time.time() > deadline:
            break
        ci, Ci, pi, _ = lifted[i]
        cj, Gj, pj, _ = lifted[j]
        _, points = relink(puzzle, Ci, Gj, pi, pj, deadline)
        info["pairs"] += 1
        for c, defs in sorted(points, key=lambda x: x[0]):
            if c >= len(best_prog):
                break
            p2 = realise(puzzle, defs, [pi, pj])
            if p2 is not None:
                best_prog = p2
                break
    info["best"] = len(best_prog)
    info["seconds"] = round(time.time() - t0, 2)
    return best_prog, info


# --------------------------------------------------------------------------- #
# Local search on the definition table: single-value ruin & recreate
# --------------------------------------------------------------------------- #
def _tree_defs(node, out):
    if isinstance(node, int):
        return
    op, l, r, v = node
    if v in out:
        return
    out[v] = (op, l if isinstance(l, int) else l[3], r if isinstance(r, int) else r[3])
    _tree_defs(l, out)
    _tree_defs(r, out)


def replan_pass(puzzle, cur, deadline, budget=300, targets_only=False, min_excl=2, pos=None):
    """For each value v (largest first): drop v's exclusive ancestors and re-plan v
    with the Planner from *all* values of the program that do not depend on v
    (not just the <= 48 register contents the forward policies see).
    First-improvement; returns (defs, number of improving moves)."""
    from .cheapest_next import tree_cost
    from .solver import Planner
    starts = set(puzzle.starting_values)
    roots = [t for t in puzzle.targets if t not in starts]
    cands = sorted(roots if targets_only else cur, reverse=True)
    improved = 0
    for v in cands:
        if time.time() > deadline:
            break
        if v not in cur:
            continue
        K = closure(cur, roots, starts | {v})            # v as a leaf: exclusive cone dropped
        if v not in roots and not any(v in cur[x][1:] for x in K):
            continue
        if len(cur) - len(K) < min_excl:                 # exclusive cone is v alone
            continue
        users = {}
        for x in K:
            _, a, b = cur[x]
            users.setdefault(a, []).append(x)
            users.setdefault(b, []).append(x)
        D, st = set(), [v]
        while st:
            x = st.pop()
            for y in users.get(x, ()):
                if y not in D:
                    D.add(y)
                    st.append(y)
        S = (set(K) - D) | starts
        try:
            node = Planner(S, puzzle.value_limit, budget=budget, beam=3).plan(v)
        except RecursionError:
            continue
        if len(K) + tree_cost(node) < len(cur):
            nd = {x: cur[x] for x in K}
            _tree_defs(node, nd)
            order = closure(nd, roots, starts)
            if order is not None and len(order) < len(cur):
                nd = {x: nd[x] for x in order}
                if pos is not None and realise(puzzle, nd, [pos]) is None:
                    continue                             # would need > 48 live registers
                cur = nd
                improved += 1
    return cur, improved


def descend(puzzle, cur, deadline, max_pass=4, **kw):
    for _ in range(max_pass):
        cur, imp = replan_pass(puzzle, cur, deadline, **kw)
        if not imp or time.time() > deadline:
            break
    return cur


# --------------------------------------------------------------------------- #
# Policy entry point: elite pool -> R&R descent -> truncated PR + descent
# --------------------------------------------------------------------------- #
def improve(puzzle: Puzzle, programs: list[Program], time_limit: float = 10.0,
            pool_size: int = 4, pr_points: int = 3):
    """Post-optimise a pool of valid programs of one puzzle.

    1. lift each program, run the R&R descent (60% of the budget on the best one);
    2. relink the two best local optima in both directions and descend from the
       best `pr_points` realisable points of each path.
    Returns (program, info); never longer than the best input program."""
    t0 = time.time()
    end = t0 + time_limit
    starts = set(puzzle.starting_values)
    roots = [t for t in puzzle.targets if t not in starts]
    pool = sorted({tuple(p) for p in programs}, key=len)[:pool_size]
    best = list(pool[0])
    info = {"input": len(best), "rr": [], "pr": None}
    elite = []
    for k, pr in enumerate(pool):
        now = time.time()
        if now >= end:
            break
        share = 0.6 * time_limit if k == 0 else (end - now) * 0.5 / max(1, len(pool) - k)
        defs, pos = lift(puzzle, list(pr))
        cur = {x: defs[x] for x in closure(defs, roots, starts, pos)}
        r = descend(puzzle, cur, min(end, now + share), pos=pos)
        prog = realise(puzzle, r, [pos])
        if prog is None:
            r, prog = cur, list(pr)
        info["rr"].append(len(prog))
        elite.append((len(prog), r, pos))
        if len(prog) < len(best):
            best = prog
    elite.sort(key=lambda e: e[0])
    if len(elite) > 1 and time.time() < end:
        for i, j in ((0, 1), (1, 0)):
            _, pts = relink(puzzle, elite[i][1], elite[j][1], None, None,
                            min(end, time.time() + 0.15 * time_limit))
            for c, defs in sorted(pts[:-1], key=lambda x: x[0])[:pr_points]:
                if time.time() >= end:
                    break
                if realise(puzzle, defs, [elite[i][2]]) is None:
                    continue
                r = descend(puzzle, defs, min(end, time.time() + 0.1 * time_limit), pos=elite[i][2])
                prog = realise(puzzle, r, [elite[i][2]])
                if prog is not None and len(prog) < len(best):
                    best = prog
                    info["pr"] = len(prog)
    check_program(puzzle, best)
    info["best"] = len(best)
    info["seconds"] = round(time.time() - t0, 2)
    return best, info
