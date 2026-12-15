"""Policy P5: pulse over the target ORDER (report/pulse_strategies.md §1, §4 P5).

Elementary-path view ([ESP16]): a path is an order in which the targets are
built; an arc "build t next" costs the instructions its plan emits from the
current registers (path dependent). The search follows [WCR14]:

* State: a cloned ``Machine`` (registers, LRU clock, program so far, remaining
  targets); g = len(program).
* Primal bound: UB / best = v2's program (``cheapest_next.solve``), so the
  result is never worse than v2 by construction.
* Pulse queueing ([WCR14] §3.3): from a popped state a DFS runs to depth
  ``delta`` over next-target choices; the states reached at depth ``delta``
  are paused into a priority queue.
* Best promise ([WCR14] §3.4): the queue is keyed by
  psi = g + len(completion), ties -> deeper state.
* Children: the top-``k`` remaining targets by price from a small-budget
  Planner (v2's pricer; v2's full-budget replan when the price is > 2); the
  plan is emitted on a clone.
* Bound pruning ([CSP13] §3.3): g + |remaining| >= UB -> prune. Admissible:
  every remaining target needs >= 1 instruction.
* Rollback ([ESP16] §4.3, adapted): all targets must be visited, so "skip v_k"
  becomes "swap the last two". Implemented as a label per set of remaining
  targets holding the best g seen: a state whose (..., tk, tj) prefix costs
  >= an already generated (..., tj, tk) prefix (same remaining set) is pruned.
  This generalises the two-node swap to any permutation with the same
  remaining set. It is heuristic here (register contents differ between the
  two orders), unlike in the paper.
* Path completion ([WCR14] §3.2): every queued state is completed with the v2
  cheapest-next loop (``complete_from``) on a clone, using a cheap budget and
  lazy re-pricing. If g + len(completion) < UB the incumbent is updated. The
  completion is heuristic, so it never prunes (the paper's min-weight case).
* Internal deadline ``time_limit`` (wall clock, includes the v2 run): the
  search stops itself and returns the incumbent, well before the SIGALRM
  timeout of scripts/solve.py. Results depend on wall clock (CPU load).
"""
from __future__ import annotations

import heapq
import time

from .cheapest_next import solve as v2_solve
from .cheapest_next import tree_cost
from .io import Program, Puzzle
from .solver import Machine, Planner
from .verify import InvalidProgram, check_program


class _Deadline(Exception):
    """Internal deadline reached inside a completion."""


def clone_machine(m: Machine) -> Machine:
    """Deep copy of a Machine (the puzzle is immutable and shared)."""
    c = Machine.__new__(Machine)
    c.puzzle = m.puzzle
    c.regs = list(m.regs)
    c.where = dict(m.where)
    c.last_use = list(m.last_use)
    c.program = list(m.program)
    c.remaining = set(m.remaining)
    c.clock = m.clock
    return c


def root_machine(puzzle: Puzzle) -> Machine:
    """The machine v2 starts from (adds a 2 when the only start values are 1s)."""
    m = Machine(puzzle)
    if max(puzzle.starting_values) < 2 and puzzle.value_limit >= 2:
        one = puzzle.starting_values[0]
        m.emit("+", one, one, set())
    return m


def price_all(m: Machine, score_budget: int, beam: int):
    """v2's pricing round: [(cost, t, node)] for every remaining target, sorted."""
    pricer = Planner(m.values, m.puzzle.value_limit, budget=score_budget, beam=beam)
    out = []
    for t in sorted(m.remaining):
        node = pricer.plan(t)
        out.append((tree_cost(node), t, node))
    out.sort(key=lambda x: (x[0], x[1]))
    return out


def leaves(node) -> frozenset:
    """Leaf values of an expression DAG (shared sub-nodes visited once)."""
    out: set[int] = set()
    seen: set[int] = set()
    stack = [node]
    while stack:
        n = stack.pop()
        if isinstance(n, int):
            out.add(n)
        elif n[3] not in seen:
            seen.add(n[3])
            stack.append(n[1])
            stack.append(n[2])
    return frozenset(out)


def complete_from(m: Machine, budget: int = 150, score_budget: int = 50, beam: int = 3,
                  lazy: bool = True, deadline: float | None = None) -> Machine | None:
    """Finish ``m`` in place with the v2 cheapest-next loop; return m (or None).

    lazy=False mirrors ``cheapest_next.solve`` exactly (every remaining target
    re-priced every round). lazy=True is lazy greedy: each round, targets in
    P (cost 1) are taken at once, two_step (cost 2) is checked for all; other
    targets keep their previous price/plan while its leaves are still in S,
    and only the cheapest stale entries are re-priced until the fresh minimum
    is <= the next stale price. Returns None on deadline.
    """
    limit = m.puzzle.value_limit
    cache: dict[int, tuple] = {}  # t -> (cost, node, leaves), maybe stale
    while m.remaining:
        if deadline is not None and time.time() > deadline:
            return None
        S = m.values
        pricer = Planner(S, limit, budget=score_budget, beam=beam)
        best_t, best_node, best_c = None, None, None
        if not lazy:
            for t in sorted(m.remaining):
                node = pricer.plan(t)
                c = tree_cost(node)
                if best_c is None or c < best_c:
                    best_t, best_node, best_c = t, node, c
                    if c <= 1:
                        break
        else:
            P = pricer.P
            rem = sorted(m.remaining)
            quick = next((t for t in rem if t in P), None)
            if quick is not None:
                best_t, best_node, best_c = quick, P[quick], 1
            else:
                for t in rem:
                    node = pricer.two_step(t)
                    if node is not None:
                        best_t, best_node, best_c = t, node, 2
                        break
            if best_c is None:
                # lazy greedy over stale prices (stale plans are still valid
                # upper bounds while their leaves are in S)
                heap = []
                for t in rem:
                    e = cache.get(t)
                    if e is not None and e[2] <= S:
                        heap.append((e[0], t, False))
                    else:
                        heap.append((-1, t, False))  # unknown: price first
                heapq.heapify(heap)
                while heap:
                    c, t, fresh = heapq.heappop(heap)
                    if fresh:
                        best_t, best_c, best_node = t, c, cache[t][1]
                        break
                    node = pricer.plan(t)
                    cf = tree_cost(node)
                    old = cache.get(t)
                    if old is not None and c >= 0 and old[0] < cf:
                        cache[t] = old  # stale plan is cheaper and still valid
                        cf = old[0]
                    else:
                        cache[t] = (cf, node, leaves(node))
                    heapq.heappush(heap, (cf, t, True))
        if best_c > 2:
            node = Planner(S, limit, budget=budget, beam=beam).plan(best_t)
            if tree_cost(node) < best_c:
                best_node = node
        m.emit_tree(best_node)
        cache.pop(best_t, None)
    return m


class _State:
    __slots__ = ("m", "depth")

    def __init__(self, m: Machine, depth: int):
        self.m = m
        self.depth = depth


def solve(puzzle: Puzzle, time_limit: float = 4.0, k: int = 3, delta: int = 2,
          budget: int = 1000, score_budget: int = 300, beam: int = 3,
          child_score_budget: int = 100, child_budget: int = 300,
          comp_budget: int = 150, comp_score_budget: int = 50, lazy: bool = False,
          force1: bool = True,
          base: Program | None = None, stats: dict | None = None) -> Program:
    """P5 target-order pulse. Returns a program never longer than v2's.

    ``base`` (optional) is the incumbent program; default v2 with
    (budget, score_budget, beam). ``time_limit`` is a wall-clock deadline
    for the whole call, v2 included (v2 itself is not interrupted).
    """
    t0 = time.time()
    deadline = t0 + time_limit
    st = stats if stats is not None else {}
    for key in ("pops", "children", "completions", "improvements", "prune_bound",
                "prune_rollback", "forced", "deadline"):
        st.setdefault(key, 0)
    if base is None:
        base = v2_solve(puzzle, budget=budget, score_budget=score_budget, beam=beam)
    best = base
    UB = len(base)
    st["v2"] = UB
    limit = puzzle.value_limit

    labels: dict[frozenset, int] = {}  # remaining set -> best g (rollback)
    s_in: list = [None]
    Q: list = []
    tick = 0

    def complete(m: Machine):
        nonlocal best, UB
        c = complete_from(clone_machine(m), budget=comp_budget,
                          score_budget=comp_score_budget, beam=beam, lazy=lazy,
                          deadline=deadline)
        if c is None:
            raise _Deadline
        st["completions"] += 1
        L = len(c.program)
        if L < UB:
            try:
                check_program(puzzle, c.program)
            except InvalidProgram:
                st["invalid_completion"] = st.get("invalid_completion", 0) + 1
                return L
            best, UB = list(c.program), L
            st["improvements"] += 1
        return L

    def push(m: Machine, depth: int):
        nonlocal tick
        psi = complete(m)
        tick += 1
        heapq.heappush(Q, (psi, -depth, tick, _State(m, depth)))

    def children(m: Machine):
        """Top-k next targets by price, each emitted on a clone."""
        out = []
        for c, t, node in price_all(m, child_score_budget, beam)[:k]:
            if t not in m.remaining:
                continue
            if c > 2 and child_budget:
                n2 = Planner(m.values, limit, budget=child_budget, beam=beam).plan(t)
                if tree_cost(n2) < c:
                    node = n2
            ch = clone_machine(m)
            ch.emit_tree(node)
            st["children"] += 1
            out.append(ch)
        return out

    def ok(m: Machine) -> bool:
        g = len(m.program)
        if g + len(m.remaining) >= UB:
            st["prune_bound"] += 1
            return False
        key = frozenset(m.remaining)
        old = labels.get(key)
        if old is not None and g >= old:
            st["prune_rollback"] += 1
            return False
        labels[key] = g
        return True

    def forced(m: Machine) -> Machine:
        """Take every target that is one step away (v2 would take it next
        anyway): no branching and no depth consumed on such moves."""
        if not force1:
            return m
        while m.remaining:
            P = Planner(m.values, limit, budget=0, beam=beam).P
            t = next((t for t in sorted(m.remaining) if t in P), None)
            if t is None:
                break
            if m is s_in[0]:  # never mutate a state that is still queued
                m = clone_machine(m)
            m.emit_tree(P[t])
            st["forced"] += 1
        return m

    def dfs(m: Machine, depth: int, left: int):
        if time.time() > deadline:
            raise _Deadline
        s_in[0] = m
        m = forced(m)
        if not m.remaining:
            if len(m.program) < UB:  # a full order found inside the DFS
                complete(m)
            return
        if left == 0:
            push(m, depth)
            return
        for ch in children(m):
            if ok(ch):
                dfs(ch, depth + 1, left - 1)

    try:
        root = root_machine(puzzle)
        # the root is expanded directly: its own completion would only
        # re-derive (a cheaper) v2, and its psi is compared with nothing
        if root.remaining and len(root.program) + len(root.remaining) < UB:
            st["pops"] += 1
            dfs(root, 0, delta)
        while Q:
            psi, _, _, s = heapq.heappop(Q)
            m = s.m
            if len(m.program) + len(m.remaining) >= UB:
                st["prune_bound"] += 1
                continue
            if labels.get(frozenset(m.remaining), 1 << 60) < len(m.program):
                st["prune_rollback"] += 1  # a cheaper same-set prefix appeared
                continue
            st["pops"] += 1
            dfs(m, s.depth, delta)
    except _Deadline:
        st["deadline"] += 1
    except Exception as e:  # noqa: BLE001
        # never worse than v2: any planner/emit failure in the search just
        # ends it. scripts/solve.py's SIGALRM _Timeout is a BaseException,
        # so it still propagates.
        st["error"] = f"{type(e).__name__}: {e}"[:200]
    st["queue_left"] = len(Q)
    st["time"] = time.time() - t0

    if best is not base:
        try:
            check_program(puzzle, best)
        except InvalidProgram:
            st["final_invalid"] = 1
            return base
    st["p5"] = len(best)
    return best
