"""A2: matched backward search (owner comment 7857388132 on PR #1).

Isolates traversal (beam against depth-first) from ranking inside the target-first constructor of
`target_pulse`. Everything else is frozen and shared with the production beam: generator (`Gen`),
starts, theta=4, cap=40, look=2, K=3, join=0, calibration (first greedy rollout), terminal test,
completion (`bd_mitm.complete`) and physical verifier (`check_program`). Each arm gets a fresh
constructor with its own incumbent.

Arms
  prod_beam    the production widening beam of `tf_construct(mode="beam")` (6, 12, 24, ...),
               same loop, run under the CPU clock
  beam         matched beam: `ordered_unique_children` per parent, duplicates merged across parents
               in each layer (lowest g + h kept), width applied, widened like production
  dfs          depth-first: the first ranked child is expanded next, siblings kept on a stack,
               backtracking after a terminal or exhaustion
  dfs_recipe   control: the same DFS with children in the generator's own order (`_children`
               order, by generator score), so ranking is separated from traversal

The estimate h(D) ranks only; nothing is pruned on g + h, since h is unproved. The only cut is the
shared safe cut g >= U (remaining cost is nonnegative). Everything here is heuristic, even when a
stack empties, because the generator restricts the recipes.

Time is process CPU (`time.process_time`) from before calibration, with a wall-clock safety stop.
"""
from __future__ import annotations

import time
from collections import Counter

from .target_pulse import Constructor, Node, _children, _terminal

ARMS = ("prod_beam", "beam", "dfs", "dfs_recipe")


class CpuConstructor(Constructor):
    """Constructor whose deadline is process CPU, with a wall safety stop. Records every
    improvement as (cpu_s, length)."""

    def __init__(self, p, cpu_s, wall_s=None, **kw):
        super().__init__(p, **kw)
        self.c0 = time.process_time()
        self.w0 = time.monotonic()
        self.cpu_cap = cpu_s
        self.wall_cap = wall_s if wall_s is not None else 2 * cpu_s + 30
        self.events = []                      # (cpu_s, len) at each improvement
        self.wall_stop = False

    def cpu(self):
        return time.process_time() - self.c0

    def out_of_time(self):
        if time.monotonic() - self.w0 > self.wall_cap:
            self.wall_stop = True
            return True
        return self.cpu() > self.cpu_cap

    def complete(self, node):
        before = len(self.best) if self.best else None
        L = super().complete(node)
        if self.best and (before is None or len(self.best) < before):
            self.events.append((round(self.cpu(), 4), len(self.best)))
        return L


def ordered_unique_children(c, node, ranked=True):
    """The shared expansion routine: the whole local menu of `node` (every child `_children`
    makes), siblings with an identical demand set reduced to the lowest-g arrival, then sorted by
    g + h(D) with ties in stable generator order (ranked=True), or left in generator order
    (ranked=False, the recipe-order control)."""
    kids = _children(c.gen, node, c.look)
    best = {}
    order = []
    for _, ch in kids:                       # generator order
        old = best.get(ch.D)
        if old is None:
            best[ch.D] = ch
            order.append(ch.D)
        elif ch.g < old.g:
            best[ch.D] = ch
    out = [best[D] for D in order]
    c.stats["children"] += len(kids)
    c.stats["sibling_dups"] += len(kids) - len(out)
    if ranked:
        out.sort(key=lambda ch: ch.g + c.h(ch.D))   # sort is stable: ties keep generator order
    return out


def _U(c):
    return len(c.best) if c.best else float("inf")


def run_prod_beam(c, width=6, alpha=1.0):
    """Copy of the `tf_construct(mode="beam")` loop, unchanged except for the clock."""
    st = c.stats
    w = width
    while not c.out_of_time():
        width = w
        st["beam_runs"] += 1
        layer = [c.root()]
        depth = 0
        while layer and not c.out_of_time():
            nxt = {}
            for n in layer:
                if _terminal(c.gen, n):
                    c.complete(n)
                    st["completed"] += 1
                    continue
                for _, ch in _children(c.gen, n, c.look):
                    f = ch.g + alpha * c.h(ch.D)
                    if ch.D not in nxt or nxt[ch.D][0] > f:
                        nxt[ch.D] = (f, ch)
                if c.out_of_time():
                    break
            layer = [x[1] for x in sorted(nxt.values(), key=lambda x: x[0])[:width]]
            st["layers"] += 1
            depth += 1
            st["max_depth"] = max(st["max_depth"], depth)
        w *= 2


def run_matched_beam(c, width=6):
    """Matched beam: the shared routine per parent, then cross-parent duplicate merge (lowest
    g + h, equivalently lowest g for one D) and the width. Widened like production."""
    st = c.stats
    w = width
    while not c.out_of_time():
        width = w
        st["beam_runs"] += 1
        layer = [c.root()]
        depth = 0
        while layer and not c.out_of_time():
            nxt = {}
            for n in layer:
                if _terminal(c.gen, n):
                    c.complete(n)
                    st["completed"] += 1
                    continue
                for ch in ordered_unique_children(c, n, ranked=True):
                    f = ch.g + c.h(ch.D)
                    if ch.D not in nxt or nxt[ch.D][0] > f:
                        nxt[ch.D] = (f, ch)
                if c.out_of_time():
                    break
            layer = [x[1] for x in sorted(nxt.values(), key=lambda x: x[0])[:width]]
            st["layers"] += 1
            depth += 1
            st["max_depth"] = max(st["max_depth"], depth)
        w *= 2


def run_dfs(c, ranked=True):
    """The owner's stack DFS. Safe cut g >= U only."""
    st = c.stats
    stack = [c.root()]
    while stack and not c.out_of_time():
        node = stack.pop()
        st["dfs_pops"] += 1
        if c.best is not None and node.g >= len(c.best):
            st["safe_cuts"] += 1
            continue
        if node.depth > st["max_depth"]:
            st["max_depth"] = node.depth
        if _terminal(c.gen, node):
            c.complete(node)
            st["completed"] += 1
            continue
        children = ordered_unique_children(c, node, ranked=ranked)
        stack.extend(reversed(children))          # lowest estimated cost expands first
        if len(stack) > st["max_stack"]:
            st["max_stack"] = len(stack)
    st["stack_empty"] = int(not stack)


def run_arm(p, arm, cpu_s, *, theta=4, cap=40, look=2, K=3, wall_s=None):
    """Run one arm on puzzle p with a fresh constructor. Returns (best program, record)."""
    st = Counter()
    c = CpuConstructor(p, cpu_s, wall_s=wall_s, theta=theta, cap=cap, look=look, K=K, join=0,
                       stats=st)
    t_cal = time.process_time()
    c.calibrate()
    seed_len = len(c.best) if c.best else None
    if c.best and not c.events:
        c.events.append((round(c.cpu(), 4), len(c.best)))
    cal_cpu = time.process_time() - t_cal
    if arm == "prod_beam":
        run_prod_beam(c)
    elif arm == "beam":
        run_matched_beam(c)
    elif arm == "dfs":
        run_dfs(c, ranked=True)
    elif arm == "dfs_recipe":
        run_dfs(c, ranked=False)
    else:
        raise ValueError(arm)
    events = c.events
    first_improve = next((t for t, u in events if seed_len is not None and u < seed_len), None)
    rec = dict(arm=arm, U=len(c.best) if c.best else None, seed_U=seed_len,
               first_improvement_cpu_s=first_improve, events=events,
               cpu_s=round(c.cpu(), 3), calibration_cpu_s=round(cal_cpu, 3),
               wall_stop=c.wall_stop, rate=c.rate, stats=dict(st))
    return c.best, rec
