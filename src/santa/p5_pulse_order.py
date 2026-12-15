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
* Bound pruning ([CSP13] §3.3): prune when g + |remaining| + extra >= UB.
  ``lb_extra=True`` (default) adds extra = d - 1, where d is a proven lower
  bound on min_t cost(t | current register values) over the remaining
  targets. Admissible (report/exactness_analysis.md §3.6, §4.3): an
  instruction writes one value, so the first instruction that produces ANY
  remaining target is at step >= d, and every other remaining target needs
  its own later instruction; hence length >= (d - 1) + |remaining|. Per-target
  extras are NOT summed (one intermediate can serve many targets). d comes
  only from exact facts already computed: d >= 2 after ``forced`` (no target
  in P, Planner.P is the exact one-step set); d >= 3 when the cheapest
  Planner price is >= 3 (``two_step`` is an exact cost-2 test); d = 3 when a
  price is 3 (cost <= 2 refuted, so 3 is exact); d >= 4 only when the P3
  BudgetTable has refuted level 3 (exact) for EVERY remaining target
  (``lb`` capped at 4, level 4 is grammar-restricted and never trusted).
  Pushed states carry the extra known at push time (1 after forced).
  With UB 4-8x above g + |remaining|, expect it to fire rarely.
* Dominance (``dominance``):
  - "superset" (default, sound): state A dominates B if g(A) <= g(B),
    values(A) ⊇ values(B) (distinct values held in registers) and
    remaining(A) ⊆ remaining(B) (A covered every target B covered; the
    covered set is part of the key because built targets can be evicted).
    Proof, directly in M0 (48 registers), not only in the never-forget
    model M1: take an optimal completion Q of B. Q reads only values that
    are live at B, all present at A. Extra values held by A that Q never
    reads are dead, i.e. free registers, so the live values of Q's value
    sequence started from A are exactly those started from B (<= 48 at every
    step), and the intervals that start at time 0 can take any distinct
    registers, so linear-scan allocation replays Q from A in the same length.
    Every target Q builds for B is either built by Q from A or already
    covered by A. So opt(A) <= g(A) + |Q| <= opt(B): pruning B never removes
    the optimum of the (full, M0) completion space.
  - "values": the same test with equality only (transposition table keyed
    on (values, remaining); catches reorderings of independent plans).
  - "remaining": the old label (one best g per remaining-target set). Unsound:
    two prefixes with the same remaining set hold different intermediates,
    so the pruned one may have the better completion. Kept for comparison;
    ``stats["shadow_rollback"]`` counts how often it would have fired in the
    sound modes.
  - "off": no dominance.
  Caveats: (i) soundness is about the optimum, not about this heuristic
  search: arcs are a top-k beam and completions are v2-style greedy, and
  the LRU clock / register positions of A and B differ, so the greedy
  completion of the pruned B could still have been shorter than A's.
  (ii) the check is on states as emitted (before ``forced``), and the pop
  check uses strict dominance so a queued state never prunes itself.
  (iii) ``forced`` (take every one-step target now) is a sound dominance
  rule in M1 (move t's instruction to the front of any optimal completion);
  in M0 it needs one free or dead register at that moment, which holds
  whenever fewer than 48 values are live (peak liveness in v4 is 26).
  Measured (50-puzzle subset, 8 s, table_K=3, one process, interleaved):
  old label + plain bound 11711, superset 11716, values 11725 (v2 12364;
  noise +-30-60). Sound rules double search volume (pops 372 -> 706,
  completions 907 -> 1876), nearly all on shared puzzles, where the extra
  bound fires (939 prunes) and dominance prunes 953 states (all equal
  value sets; superset adds none). Default: superset + lb_extra (sound,
  score-neutral).
* Path completion ([WCR14] §3.2): every queued state is completed with the v2
  cheapest-next loop (``complete_from``) on a clone, using a cheap budget and
  lazy re-pricing. If g + len(completion) < UB the incumbent is updated. The
  completion is heuristic, so it never prunes (the paper's min-weight case).
* Child pricing with P3's exact tables (``table_K`` = 3 or 4, 0 = off):
  Planner prices of the remaining targets are refined by ``BudgetTable``
  (levels 3..table_K, one shared ``F2Cache`` per solve) where that can change
  the top-k; an exact table witness is emitted instead of a re-plan.
  ``comp_table`` (0/3/4) does the same P3-style inside ``complete_from``.
  Measured on the 50-puzzle subset (12 s traces): table_K=3 ~ -0..1% vs off,
  table_K=4 and comp_table=3 neutral; time 4/8/12 s -> 11890/11709/11628
  (v2 12364), so returns flatten after ~8 s.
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
from .p3_backward_budget import BudgetTable, F2Cache, replay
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
                  lazy: bool = True, deadline: float | None = None, table_K: int = 0,
                  f2cache: F2Cache | None = None, stats: dict | None = None) -> Machine | None:
    """Finish ``m`` in place with the v2 cheapest-next loop; return m (or None).

    lazy=False mirrors ``cheapest_next.solve`` exactly (every remaining target
    re-priced every round). lazy=True is lazy greedy: each round, targets in
    P (cost 1) are taken at once, two_step (cost 2) is checked for all; other
    targets keep their previous price/plan while its leaves are still in S,
    and only the cheapest stale entries are re-priced until the fresh minimum
    is <= the next stale price. Returns None on deadline.

    table_K >= 3 (P3-style rounds): each round the remaining targets are first
    probed level by level (0..table_K) with P3's exact BudgetTable; the first
    level holding a target decides the round (smallest such target) and its
    optimal witness is emitted with no Planner search. Only when no target
    costs <= table_K does the round fall back to the pricing above. Levels
    >= 3 are skipped (every 3rd round probed) after 3 straight misses.
    """
    limit = m.puzzle.value_limit
    cache: dict[int, tuple] = {}  # t -> (cost, node, leaves), maybe stale
    miss, rnd = 0, 0
    while m.remaining:
        if deadline is not None and time.time() > deadline:
            return None
        S = m.values
        pricer = Planner(S, limit, budget=score_budget, beam=beam)
        best_t, best_node, best_c = None, None, None
        if table_K >= 3:
            rnd += 1
            top = table_K if (miss < 3 or rnd % 3 == 0) else 2
            tab = BudgetTable(S, limit, table_K, planner=pricer, f2cache=f2cache)
            rem = sorted(m.remaining)
            hit = None
            for lvl in range(top + 1):
                if lvl == 4 and f2cache is not None:
                    f2cache.update(S, pricer.P)
                elif lvl == 4:
                    break
                for t in rem:
                    node = tab.at_level(t, lvl)
                    if node is not None:
                        hit = (lvl, t, node)
                        break
                if hit is not None:
                    break
            if top >= 3:
                miss = 0 if (hit is not None and hit[0] >= 3) else miss + 1
            if hit is not None:
                if hit[0] >= 3:
                    replay(hit[2], S, limit)  # defensive (ValueError ends the search)
                    if stats is not None:
                        stats["comp_tab"] = stats.get("comp_tab", 0) + 1
                m.emit_tree(hit[2])
                cache.pop(hit[1], None)
                continue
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
    __slots__ = ("m", "depth", "extra")

    def __init__(self, m: Machine, depth: int, extra: int = 0):
        self.m = m
        self.depth = depth
        self.extra = extra


def solve(puzzle: Puzzle, time_limit: float = 8.0, k: int = 3, delta: int = 2,
          budget: int = 1000, score_budget: int = 300, beam: int = 3,
          child_score_budget: int = 100, child_budget: int = 300,
          comp_budget: int = 150, comp_score_budget: int = 50, lazy: bool = False,
          force1: bool = True, table_K: int = 3, table_skip: bool = True,
          comp_table: int = 0, dominance: str = "superset", lb_extra: bool = True,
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
                "prune_rollback", "forced", "deadline", "tab_probes", "tab_hits",
                "tab_emits", "tab_skipped", "prune_bound_extra", "prune_dom",
                "prune_dom_pop", "shadow_rollback", "extra1", "extra2", "extra3"):
        st.setdefault(key, 0)
    st.setdefault("trace", [])
    if base is None:
        base = v2_solve(puzzle, budget=budget, score_budget=score_budget, beam=beam)
    best = base
    UB = len(base)
    st["v2"] = UB
    limit = puzzle.value_limit

    f2c = F2Cache(limit) if max(table_K, comp_table) >= 4 else None
    if dominance not in ("superset", "values", "remaining", "off"):
        raise ValueError(f"unknown dominance {dominance!r}")
    labels: dict[frozenset, int] = {}  # remaining set -> best g (old label / shadow)
    tt: dict[tuple, int] = {}  # (values, remaining) -> best g ("values")
    dom: list = []  # [(g, values, remaining)] of accepted states ("superset")
    s_in: list = [None]
    Q: list = []
    tick = 0

    def complete(m: Machine):
        nonlocal best, UB
        c = complete_from(clone_machine(m), budget=comp_budget,
                          score_budget=comp_score_budget, beam=beam, lazy=lazy,
                          deadline=deadline, table_K=comp_table, f2cache=f2c, stats=st)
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
            st["trace"].append((round(time.time() - t0, 2), L))
        return L

    def push(m: Machine, depth: int):
        nonlocal tick
        psi = complete(m)
        tick += 1
        # after forced no remaining target is one step away: d >= 2
        extra = 1 if (lb_extra and force1 and m.remaining) else 0
        heapq.heappush(Q, (psi, -depth, tick, _State(m, depth, extra)))

    tab_state = {"miss": 0, "calls": 0}

    def table_prices(m: Machine, pricer: Planner, prices: list) -> list:
        """Refine Planner prices with P3's exact BudgetTable (levels 3..table_K).

        Planner.plan is exact for prices <= 2 (S, P, two_step), so a Planner
        price of 3 is exact as well; level l is probed only for targets priced
        > l, and only while the k-th cheapest price is > l (otherwise it cannot
        change the top-k). A table witness at level <= table_K is an optimal
        plan (level 3 exact; level 4 found => cost exactly 4). Entries become
        (cost, t, node, exact). Adaptive skip after 3 straight miss rounds.
        """
        prices = [(c, t, n, c <= 3) for c, t, n in prices]
        if table_K < 3 or len(prices) == 0:
            return prices, None
        kk = min(k, len(prices)) - 1
        if prices[kk][0] < 4:
            return prices, None
        tab_state["calls"] += 1
        if table_skip and tab_state["miss"] >= 3 and tab_state["calls"] % 3:
            st["tab_skipped"] += 1
            return prices, None
        S = pricer.S
        tab = BudgetTable(S, limit, table_K, planner=pricer, f2cache=f2c)
        hit = False
        for lvl in range(3, table_K + 1):
            if prices[kk][0] <= lvl:
                break
            if lvl == 4:
                f2c.update(S, pricer.P)
            new = []
            for c, t, n, ex in prices:
                if c > lvl:
                    if time.time() > deadline:
                        raise _Deadline
                    st["tab_probes"] += 1
                    node = tab.at_level(t, lvl)
                    if node is not None:
                        try:
                            replay(node, S, limit)
                        except ValueError:
                            st["tab_bad"] = st.get("tab_bad", 0) + 1
                        else:
                            st["tab_hits"] += 1
                            hit = True
                            c, n, ex = lvl, node, True
                new.append((c, t, n, ex))
            new.sort(key=lambda x: (x[0], x[1]))
            prices = new
        tab_state["miss"] = 0 if hit else tab_state["miss"] + 1
        return prices, tab

    def min_cost_lb(prices: list, tab) -> int:
        """Proven lower bound d on min over remaining t of the exact cost.

        Planner prices <= 3 are exact (P and two_step are exact tests), so a
        minimum price <= 3 is the exact minimum; otherwise d >= 3, and d >= 4
        only if the table has exactly refuted level 3 for every target."""
        c0 = prices[0][0]
        if c0 <= 3:
            return c0
        if tab is not None and all(tab.lb(t) >= 4 for _, t, _, _ in prices):
            return 4
        return 3

    def children(m: Machine):
        """Top-k next targets by price, each emitted on a clone."""
        out = []
        pricer = Planner(m.values, limit, budget=child_score_budget, beam=beam)
        prices = []
        for t in sorted(m.remaining):
            node = pricer.plan(t)
            prices.append((tree_cost(node), t, node))
        prices.sort(key=lambda x: (x[0], x[1]))
        prices, tab = table_prices(m, pricer, prices)
        if lb_extra and prices:
            extra = min_cost_lb(prices, tab) - 1
            if extra > 0:
                st[f"extra{min(extra, 3)}"] += 1
            g = len(m.program)
            if g + len(m.remaining) + extra >= UB:
                st["prune_bound_extra"] += 1
                return out
        for c, t, node, exact in prices[:k]:
            if t not in m.remaining:
                continue
            if exact:
                st["tab_emits"] += c >= 3
            elif c > 2 and child_budget:
                n2 = Planner(m.values, limit, budget=child_budget, beam=beam).plan(t)
                if tree_cost(n2) < c:
                    node = n2
            ch = clone_machine(m)
            ch.emit_tree(node)
            st["children"] += 1
            out.append(ch)
        return out

    def dominated(g: int, vals: frozenset, rem: frozenset, strict: bool) -> bool:
        """Is (g, vals, rem) dominated by an accepted state (see docstring)?
        strict=True ignores an identical entry (the state itself)."""
        if dominance == "values":
            old = tt.get((vals, rem))
            return old is not None and (old < g if strict else old <= g)
        for g2, v2, r2 in dom:
            if g2 <= g and r2 <= rem and v2 >= vals:
                if strict and g2 == g and r2 == rem and v2 == vals:
                    continue
                return True
        return False

    def ok(m: Machine) -> bool:
        g = len(m.program)
        if g + len(m.remaining) >= UB:
            st["prune_bound"] += 1
            return False
        rem = frozenset(m.remaining)
        old = labels.get(rem)
        if dominance == "remaining":
            if old is not None and g >= old:
                st["prune_rollback"] += 1
                return False
            labels[rem] = g
            return True
        if old is not None and g >= old:
            st["shadow_rollback"] += 1
        if old is None or g < old:
            labels[rem] = g
        if dominance == "off":
            return True
        vals = frozenset(m.where)
        if dominated(g, vals, rem, strict=False):
            st["prune_dom"] += 1
            return False
        if dominance == "values":
            tt[(vals, rem)] = g
        else:
            dom.append((g, vals, rem))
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
            g = len(m.program)
            if g + len(m.remaining) >= UB:
                st["prune_bound"] += 1
                continue
            if g + len(m.remaining) + s.extra >= UB:
                st["prune_bound_extra"] += 1
                continue
            if dominance == "remaining":
                if labels.get(frozenset(m.remaining), 1 << 60) < g:
                    st["prune_rollback"] += 1  # a cheaper same-set prefix appeared
                    continue
            elif dominance != "off" and dominated(
                    g, frozenset(m.where), frozenset(m.remaining), strict=True):
                st["prune_dom_pop"] += 1  # a dominating state appeared later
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
