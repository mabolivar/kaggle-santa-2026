"""Live two-frontier Pulse (M11): a forward pool of concrete prefixes meets reverse demand labels.

Three arms share the reverse generator, the candidate budget and the fallback:

  start   start-pool completion only (control): a reverse label D is closed from the starts
          (tiny: exact U2 join with a total-write budget; large: the shared `complete` fallback)
  meet    + direct meets: forward labels are concrete pools A (starts plus the values of one
          prefix, with its recipes). A meet needs D <= A for ONE prefix; probes run on arrival
          from both sides (new D against stored A, new A against stored D)
  bridge  + a bounded bridge for a single pair (A, D): M = D - A; with r bridge writes, skip
          when r < |M|, else ask U2 for M from pool A with k = r - |M| paid helpers. A failure
          rules out only this pairing within the relaxed model. Prefixes are never combined.

bidir_exact(...)      tiny exact engine (complete recipe lists, layered BFS on both sides). Every
                      solution of length <= F + B (+ bridge budget) is found as a meet, so the
                      search stops when best <= that horizon + 1 and returns the optimum with a
                      witness. An incomplete forward pool never certifies anything.
bidir_construct(...)  large-instance heuristic: the target-first beam (shared `Gen`, `complete`)
                      plus a live forward beam ranked by current reverse demands. Proves nothing.
"""
from __future__ import annotations

import time
from collections import Counter

from .helper_pulse import decide
from .pulse_types import FEASIBLE, INFEASIBLE, Limits, Query, Recipe

ARMS = ("start", "meet", "bridge")


def _calc(op, a, b, limit):
    if op == "+":
        z = a + b
    elif op == "-":
        z = a - b
    elif op == "*":
        z = a * b
    else:
        if b == 0 or a % b:
            return None
        z = a // b
    return z if 0 < z <= limit else None


def forward_children(A, limit):
    """Every pool A + {z} one legal write away (ordered operands, z not yet held)."""
    out = {}
    vals = sorted(A)
    for a in vals:
        for b in vals:
            for op in "+-*/":
                if op in "+*" and a > b:
                    continue
                z = _calc(op, a, b, limit)
                if z is not None and z not in A and z not in out:
                    out[z] = Recipe(op, a, b, z)
    return out


def _dedup(recipes):
    out, seen = [], set()
    for r in recipes:
        if r.result not in seen:
            seen.add(r.result)
            out.append(r)
    return tuple(out)


class _FLabel:
    __slots__ = ("A", "f", "recipes")

    def __init__(self, A, f, recipes):
        self.A, self.f, self.recipes = A, f, recipes


class _RLabel:
    __slots__ = ("D", "b", "steps")

    def __init__(self, D, b, steps):
        self.D, self.b, self.steps = D, b, steps       # steps: reverse order (last write first)


def bidir_exact(starts, goals, limit, cap, *, arm="meet", join=2, bridge=2, schedule=(),
                limits: Limits | None = None):
    """Exact relaxed minimum number of writes producing every goal from `starts` (<= cap), with a
    witness. arm in ARMS. join: start arm's total-write budget for the U2 start-pool join.
    bridge: bridge arm's total-write budget r. schedule: optional forced prefix of 'f'/'r' layer
    expansions (then the smaller frontier is expanded next). Returns (writes|None, recipes, stats)."""
    from .target_pulse import all_recipes
    if arm not in ARMS:
        raise ValueError(arm)
    S = frozenset(starts)
    need0 = frozenset(goals) - S
    st = Counter()
    limits = limits or Limits()
    t0 = time.perf_counter()
    if not need0:
        return 0, (), st
    use_fwd = arm != "start"
    extra = join if arm == "start" else (bridge if arm == "bridge" else 0)

    fwd = {S: _FLabel(S, 0, ())}            # pool -> label (first = shallowest)
    by_val: dict = {}                        # value -> forward labels holding it (beyond S)
    rev: dict = {}                           # demand set -> label (first = shallowest)
    by_max: dict = {}                        # max(D) -> reverse labels
    r0 = _RLabel(need0, 0, ())
    flayer, rlayer = [fwd[S]], [r0]
    F = B = 0                                # depths fully expanded on each side
    f_done = not use_fwd                     # start arm: the forward side is the start pool only
    r_done = False
    best = [None, None, None]                # writes, recipes, meet record
    u2_cache: dict = {}

    def record(w, recipes, meet):
        if best[0] is None or w < best[0]:
            best[0], best[1], best[2] = w, recipes, meet
            st["improvements"] += 1
            if st.get("first_feasible_us") is None:
                st["first_feasible_us"] = int((time.perf_counter() - t0) * 1e6)

    def witness(fl, mid, rl):
        return _dedup(tuple(fl.recipes) + tuple(mid) + tuple(reversed(rl.steps)))

    def u2(pool, M, r):
        """Min writes for M from `pool` if <= r (exact U2); None when certified above r."""
        key = (pool, M, r)
        if key in u2_cache:
            return u2_cache[key]
        k = r - len(M)
        res = None
        if k >= 0:
            st["u2_queries"] += 1
            d = decide(Query(pool, M, M, limit), k, limits)
            if d.status == FEASIBLE:
                res = tuple(d.recipes)
                st["u2_hits"] += 1
            elif d.status == INFEASIBLE:
                st["u2_certified_misses"] += 1
            else:                               # interrupted: a miss proves nothing
                raise RuntimeError("U2 undecided inside the exact engine")
        u2_cache[key] = res
        return res

    def probe(fl, rl, side):
        st["probes"] += 1
        base = fl.f + rl.b
        if best[0] is not None and base >= best[0]:
            return
        M = rl.D - fl.A
        if not M:
            st["direct_meets"] += 1
            st["meets_" + side + "_arrival"] += 1
            record(base, witness(fl, (), rl),
                   dict(kind="direct", prefix=sorted(fl.A), f=fl.f, demand=sorted(rl.D), b=rl.b,
                        arrival=side))
            return
        if extra and len(M) <= extra and (best[0] is None or base + len(M) < best[0]):
            if arm == "start" and fl.f:
                return
            mid = u2(fl.A, M, extra)
            if mid is not None:
                st["bridge_meets" if arm == "bridge" else "join_meets"] += 1
                record(base + len(mid), witness(fl, mid, rl),
                       dict(kind="bridge" if arm == "bridge" else "start_join",
                            prefix=sorted(fl.A), f=fl.f, demand=sorted(rl.D), b=rl.b,
                            bridge=len(mid), arrival=side))

    def add_r(rl):
        rev[rl.D] = rl
        if not rl.D:
            probe(fwd[S], rl, "reverse")
            return
        by_max.setdefault(max(rl.D), []).append(rl)
        if extra:                              # bridge/join needs |D - A| <= extra: scan pools
            for fl in list(fwd.values()):
                probe(fl, rl, "reverse")
            return
        if all(x in by_val for x in rl.D):     # probe by the rarest requirement
            bucket = min((by_val[x] for x in rl.D), key=len)
            for fl in bucket:
                if rl.D <= fl.A:
                    probe(fl, rl, "reverse")

    def add_f(fl):
        fwd[fl.A] = fl
        for x in fl.A - S:
            by_val.setdefault(x, []).append(fl)
        if extra:
            for rl in list(rev.values()):
                probe(fl, rl, "forward")
            return
        for x in fl.A - S:                     # D <= A implies max(D) in A
            for rl in by_max.get(x, ()):
                if rl.D <= fl.A:
                    probe(fl, rl, "forward")

    add_r(r0)
    sched = list(schedule)
    while True:
        limits.tick()
        fh = 0 if not use_fwd else (cap if f_done else F)
        rh = cap if r_done else B
        horizon = fh + rh + extra              # every solution of length <= horizon is found
        if best[0] is not None and best[0] <= horizon + 1:
            break
        if horizon >= cap or (f_done and r_done):
            break
        side = sched.pop(0) if sched else None
        if side not in ("f", "r"):
            side = "f" if use_fwd and not f_done and (r_done or len(flayer) <= len(rlayer)) else "r"
        if side == "f" and f_done:
            side = "r"
        if side == "r" and r_done:
            side = "f"
        if side == "f":
            nxt = []
            for fl in flayer:
                for z, rec in forward_children(fl.A, limit).items():
                    A2 = fl.A | {z}
                    if A2 in fwd:
                        continue
                    limits.tick()
                    nl = _FLabel(A2, fl.f + 1, fl.recipes + (rec,))
                    st["forward_labels"] += 1
                    add_f(nl)
                    nxt.append(nl)
            flayer = nxt
            F += 1
            if not nxt or F >= cap:
                f_done = True
        else:
            nxt = []
            for rl in rlayer:
                if not rl.D:
                    continue
                st["expanded"] += 1
                for v in sorted(rl.D):
                    for r in all_recipes(v, limit):
                        D2 = (rl.D - {v}) | (frozenset((r.left, r.right)) - S)
                        if D2 in rev or len(D2) > cap:
                            continue
                        limits.tick()
                        nl = _RLabel(D2, rl.b + 1, rl.steps + (r,))
                        st["reverse_labels"] += 1
                        add_r(nl)
                        nxt.append(nl)
            rlayer = nxt
            B += 1
            if not nxt or B >= cap:
                r_done = True
    st["F"], st["B"] = F, B
    w = best[0]
    if w is None or w > cap:
        return None, (), st
    st["meet"] = best[2]
    return w, best[1], st


# =========================================================================== #
# Large instances: target-first beam + live forward beam
# =========================================================================== #
def bidir_construct(p, arm="meet", seconds=2.0, seed=1, theta=4, cap=40, look=2, K=3, width=6,
                    fwidth=8, fK=4, fdepth=24, bridge=2, bridge_seconds=0.02, stats=None, meets=None):
    """Target-first beam (the tf_beam reverse generator, width doubling, `complete` fallback on
    terminal labels) plus, for arm meet/bridge, a live forward beam of concrete prefixes from the
    starts. Forward children are writes z = x op y of the pool whose value is demanded by some
    current reverse label (ranked by how many labels demand it); pools are ranked by covered
    demand per write. Every new reverse label probes the stored pools, every new pool probes the
    stored reverse labels; a meet (or a bridge, arm bridge) is turned into a program by the shared
    `complete` routine and replayed by check_program. Heuristic: nothing is certified.

    arm="start" does no forward work and its call pattern is exactly tf_construct(mode="beam").
    `meets` (optional list) receives one provenance dict per verified meet: prefix (sorted A), f,
    demand (sorted D), b, kind (direct/bridge), arrival (forward/reverse: the side that arrived
    last), bridge (number of bridge writes), length."""
    from .bd_mitm import complete as bd_complete
    from .target_pulse import Constructor, Node, _children, _fwd, _terminal
    from .verify import check_program
    if arm not in ARMS:
        raise ValueError(arm)
    st = stats if stats is not None else Counter()
    deadline = time.monotonic() + seconds
    c = Constructor(p, theta=theta, cap=cap, look=look, K=K, deadline=deadline, stats=st)
    S = c.gen.S
    limit = p.value_limit
    live = arm != "start"
    c.calibrate()
    src = {"best": "fallback"}

    def offer(prog, how):
        try:
            check_program(p, prog)
        except Exception:  # noqa: BLE001
            st["meet_verify_fail"] += 1
            return False
        st["verified_" + how] += 1
        if c.best is None or len(prog) < len(c.best):
            if c.best is not None:
                st["improved_by_" + how] += 1
            c.best = [tuple(i) for i in prog]
            c.best_found = round(time.monotonic() - c.t0, 3)
            src["best"] = how
        return True

    # forward beam state
    pools = {S: ((), 0)}                    # pool -> (forward steps, writes)
    flayer = [S]
    by_val: dict = {}
    rlabels: dict = {}                      # D -> Node (shallowest seen)
    by_max: dict = {}
    demand = Counter()

    def meet(A, node, side, mid=()):
        if c.out_of_time():
            return
        steps, f = pools[A]
        pre = list(steps) + [(r.result, r.op, r.left, r.right) for r in mid]
        full = pre + _fwd(node.steps)
        if c.best is not None and len({x[0] for x in full}) >= len(c.best):
            st["meet_pruned"] += 1      # distinct writes alone already match the incumbent
            return
        try:
            prog = bd_complete(p, set(), full)
        except Exception:  # noqa: BLE001
            st["meet_complete_fail"] += 1
            return
        st["meets_" + side + "_arrival"] += 1
        kind = "bridge" if mid else "direct"
        if offer(prog, kind) and meets is not None:
            meets.append({"prefix": tuple(sorted(A)), "f": f, "demand": tuple(sorted(node.D)),
                          "b": node.g, "kind": kind, "arrival": side, "bridge": len(mid),
                          "length": len(prog)})

    def bridge_probe(A, node, side):
        M = frozenset(node.D - A)
        if not M or len(M) > bridge or c.out_of_time():
            return
        st["bridge_queries"] += 1
        lim = Limits(deadline=min(deadline, time.monotonic() + bridge_seconds))
        d = decide(Query(A, M, M, limit), bridge - len(M), lim)
        if d.status == FEASIBLE:
            st["bridge_hits"] += 1
            meet(A, node, side, tuple(d.recipes))
        elif d.status == INFEASIBLE:
            st["bridge_certified_pair_misses"] += 1
        else:
            st["bridge_unknown"] += 1

    def add_r(node):
        D = node.D
        if D in rlabels:
            return
        rlabels[D] = node
        demand.update(D)
        if not D:
            return
        by_max.setdefault(max(D), []).append(node)
        st["probes"] += 1
        if all(x in by_val for x in D):
            bucket = min((by_val[x] for x in D), key=len)       # bucketed by the rarest value
            for A in bucket:
                if D <= A:
                    st["direct_meets"] += 1
                    meet(A, node, "reverse")
                    return
        if arm == "bridge":
            cnt = Counter()
            for x in D:
                for A in by_val.get(x, ()):
                    cnt[A] += 1
            need = len(D - S) - bridge
            for A, k in cnt.most_common(4):
                if k >= need:
                    bridge_probe(A, node, "reverse")

    def add_f(A, steps):
        pools[A] = (steps, len(steps))
        for x in A - S:
            by_val.setdefault(x, []).append(A)
        st["forward_labels"] += 1
        st["probes"] += 1
        for x in A - S:
            for node in by_max.get(x, ()):
                if node.D <= A:
                    st["direct_meets"] += 1
                    meet(A, node, "forward")
                elif arm == "bridge" and len(node.D - A) <= bridge:
                    bridge_probe(A, node, "forward")

    def forward_layer():
        nonlocal flayer
        cand = []
        for A in flayer:
            steps, f = pools[A]
            if f >= fdepth:
                continue
            vals = sorted(A)
            kids = []
            for i, a in enumerate(vals):
                for b in vals[i:]:
                    for op, x, y in (("+", a, b), ("*", a, b), ("-", b, a), ("/", b, a)):
                        z = _calc(op, x, y, limit)
                        if z is None or z in A or not demand[z]:
                            continue
                        kids.append((demand[z], z, (z, op, x, y)))
            kids.sort(key=lambda t: -t[0])
            for sc, z, step in kids[:fK]:
                A2 = A | {z}
                if A2 in pools:
                    continue
                cov = sum(demand[v] for v in A2 - S) / (f + 1)
                cand.append((cov, A2, steps + (step,)))
        cand.sort(key=lambda t: -t[0])
        nxt = []
        for cov, A2, steps in cand:
            if A2 in pools:
                continue
            add_f(A2, steps)
            nxt.append(A2)
            if len(nxt) >= fwidth or c.out_of_time():
                break
        flayer = nxt or flayer

    w = width
    while not c.out_of_time():
        st["beam_runs"] += 1
        layer = [c.root()]
        if live:
            add_r(layer[0])
        while layer and not c.out_of_time():
            nxt = {}
            for n in layer:
                if _terminal(c.gen, n):
                    before = c.best
                    if c.complete(n) is not None:          # same routine and counters as tf_beam
                        st["verified_fallback"] += 1
                        if c.best is not before:
                            src["best"] = "fallback"
                    continue
                for _, ch in _children(c.gen, n, c.look):
                    f_ = ch.g + c.h(ch.D)
                    if ch.D not in nxt or nxt[ch.D][0] > f_:
                        nxt[ch.D] = (f_, ch)
                if c.out_of_time():
                    break
            layer = [x[1] for x in sorted(nxt.values(), key=lambda x: x[0])[:w]]
            if live:
                for n in layer:
                    add_r(n)
                    if c.out_of_time():
                        break
                if not c.out_of_time():
                    forward_layer()
            st["layers"] += 1
        w *= 2
    st["best_source"] = src["best"]
    st["first_feasible_s"] = c.first_feasible
    st["gen_calls"] = c.gen.calls
    st["pools"] = len(pools)
    st["reverse_labels"] = len(rlabels)
    return c.best
