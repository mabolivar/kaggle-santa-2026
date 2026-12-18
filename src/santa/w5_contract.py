"""Wave 5 shared contract: construction states, commitment plans, the baseline builder step, completion and
replay, the role interfaces (generator G, teacher T, student L) and the decision/label/program records.

Owned by the coordinator. Workers import from here and never reimplement the state key, the content key, plan
validation, the builder step or the completion rule.

Model.
- A ``State`` is a value-level construction state in the retained (relaxed) model: the values produced so far
  are never lost. ``prefix`` is the ordered list of committed writes; ``commits`` holds the cumulative write
  count at the end of each committed plan. States are immutable, so rewinding means keeping the parent object.
- A ``Plan`` is a commitment of 1 or more writes ``(op, a, b, v)`` executable in order from the state. The
  builder's own next commitment (one ``split_beam.construct`` iteration) is kind ``baseline`` and is offered
  whole. Generator alternatives are 2..6 writes (1 allowed when it finishes the puzzle: kind ``terminal``).
- Physical programs exist only after completion: ``finish`` hands the prefix to the common allocator
  (``rank_schedule.schedule_squeeze``) and replays with ``check_program``. The allocator takes the closure from
  the targets, so a committed write that nothing uses disappears from the replayed program. Records therefore
  keep ``committed_writes`` and ``replayed_len`` as separate fields; neither is a proof.
"""
from __future__ import annotations

import dataclasses
import json
import time
from dataclasses import dataclass, field
from functools import cached_property
from typing import Iterable, Protocol, Sequence

from . import w4_contract as C4
from .io import Puzzle
from .verify import check_program

CONTRACT_VERSION = "w5-contract-v1"
ContractError = C4.ContractError
sha = C4.sha
canonical_json = C4.canonical_json

OPS = ("+", "-", "*", "/")
KINDS = ("baseline", "joint", "independent", "fallback", "terminal", "stress")
# scopes for labels; 'rollout' costs are never proofs
SCOPES = ("relaxed_full", "relaxed_group", "physical_tiny", "restricted_pool", "rollout")
PROOF = ("EXACT", "BOUNDED", "INFEASIBLE_PROVEN", "UNKNOWN", "NOT_A_PROOF")
CHOOSERS = ("student", "baseline", "teacher", "forced_stress")
MENU_MAX_WRITES = 6          # generator alternatives: 2..6 writes (1 only for kind 'terminal')
BUILDER_K = 128              # the unchanged builder (manifest anchor rule k128)


# ----------------------------------------------------------------------------------------------- writes
def _ap(op: str, a: int, b: int) -> int | None:
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op == "*":
        return a * b
    if op == "/":
        return a // b if b and a % b == 0 else None
    raise ContractError(f"bad op {op!r}")


def canon_write(w) -> tuple:
    """(op, a, b, v) as ints. Operand order is kept: it decides the emitted instruction and therefore the
    replayed program sha. Raises on a malformed write."""
    if len(w) != 4:
        raise ContractError(f"malformed write {w!r}")
    op, a, b, v = w[0], int(w[1]), int(w[2]), int(w[3])
    if op not in OPS:
        raise ContractError(f"bad op {op!r}")
    return (op, a, b, v)


def write_key(w) -> tuple:
    """Order-free identity of a write (+ and * operands sorted): used for plan_id and deduplication."""
    op, a, b, v = w
    if op in "+*" and a > b:
        a, b = b, a
    return (op, a, b, v)


# ----------------------------------------------------------------------------------------------- state
def content_key(values, remaining, limit, scope="relaxed_full") -> str:
    """THE join key for every worker (same formula as Wave 4 T's release)."""
    return sha({"values": sorted(int(v) for v in values), "remaining": sorted(int(v) for v in remaining),
                "limit": int(limit), "scope": scope})[:16]


@dataclass(frozen=True)
class State:
    parent: str                 # puzzle id
    starts: tuple               # sorted distinct starting values
    targets: tuple              # sorted distinct non-start targets
    limit: int
    prefix: tuple = ()          # committed writes, canonical (op, a, b, v)
    commits: tuple = ()         # cumulative write counts at plan boundaries
    covers: tuple = ()          # per commit: tuple of targets it was committed for (builder recency rule)

    @cached_property
    def values(self) -> frozenset:
        return frozenset(self.starts) | frozenset(w[3] for w in self.prefix)

    @cached_property
    def remaining(self) -> tuple:
        vs = self.values
        return tuple(t for t in self.targets if t not in vs)

    @property
    def seen(self) -> tuple:
        vs = self.values
        return tuple(t for t in self.targets if t in vs)

    @property
    def done(self) -> bool:
        return not self.remaining

    @property
    def step(self) -> int:
        return len(self.commits)

    @cached_property
    def state_key(self) -> str:
        return sha({"v": CONTRACT_VERSION, "parent": self.parent, "prefix": [list(w) for w in self.prefix],
                    "commits": list(self.commits)})

    def content_key(self, scope="relaxed_full") -> str:
        return content_key(self.values, self.remaining, self.limit, scope)

    def defs(self) -> dict:
        return {w[3]: (w[0], w[1], w[2]) for w in self.prefix}

    def record(self) -> dict:
        return {"state_key": self.state_key, "content_key": self.content_key(), "parent": self.parent,
                "step": self.step, "writes": len(self.prefix), "remaining": len(self.remaining),
                "prefix": [list(w) for w in self.prefix], "commits": list(self.commits),
                "covers": [list(c) for c in self.covers]}


def root_state(puzzle: Puzzle) -> State:
    starts = tuple(sorted(set(int(v) for v in puzzle.starting_values)))
    targets = tuple(sorted(set(int(t) for t in puzzle.targets) - set(starts)))
    return State(puzzle.id, starts, targets, int(puzzle.value_limit))


def state_from_record(rec: dict, puzzle: Puzzle) -> State:
    s = root_state(puzzle)
    s = dataclasses.replace(s, prefix=tuple(canon_write(w) for w in rec["prefix"]),
                            commits=tuple(int(c) for c in rec["commits"]),
                            covers=tuple(tuple(int(t) for t in c) for c in rec.get("covers", [()] * len(rec["commits"]))))
    if s.state_key != rec["state_key"]:
        raise ContractError("state_key mismatch on reload")
    return s


# ----------------------------------------------------------------------------------------------- plans
@dataclass(frozen=True)
class Plan:
    writes: tuple
    kind: str
    source: str
    covers: tuple = ()           # targets the plan was built for (informational; recency uses them)
    meta: str = "{}"             # canonical JSON, generator-specific (group, recipe ids, reuse claims)

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ContractError(f"bad plan kind {self.kind!r}")
        if not self.writes:
            raise ContractError("empty plan")

    @cached_property
    def plan_id(self) -> str:
        return sha({"writes": [list(write_key(w)) for w in self.writes]})[:16]

    def record(self) -> dict:
        return {"plan_id": self.plan_id, "kind": self.kind, "source": self.source,
                "writes": [list(w) for w in self.writes], "covers": list(self.covers), "meta": json.loads(self.meta)}


def make_plan(writes: Iterable, kind: str, source: str, covers: Iterable = (), meta: dict | None = None) -> Plan:
    return Plan(tuple(canon_write(w) for w in writes), kind, source, tuple(int(t) for t in covers),
                canonical_json(meta or {}))


def check_plan(state: State, plan: Plan) -> tuple:
    """Validate the plan from ``state``; returns the produced remaining targets. Raises ContractError."""
    vals = set(state.values)
    for k, (op, a, b, v) in enumerate(plan.writes):
        if a not in vals or b not in vals:
            raise ContractError(f"write {k}: operand not available ({a}, {b})")
        r = _ap(op, a, b)
        if r is None or r != v:
            raise ContractError(f"write {k}: {a}{op}{b} != {v}")
        if not 0 < v <= state.limit:
            raise ContractError(f"write {k}: {v} out of range")
        if v in vals:
            raise ContractError(f"write {k}: {v} already available (no duplicate writes)")
        vals.add(v)
    rem = set(state.remaining)
    return tuple(sorted(t for t in rem if t in vals))


def apply(state: State, plan: Plan) -> State:
    produced = check_plan(state, plan)
    covers = tuple(sorted(set(plan.covers) | set(produced)))
    return dataclasses.replace(state, prefix=state.prefix + plan.writes,
                               commits=state.commits + (len(state.prefix) + len(plan.writes),),
                               covers=state.covers + (covers,))


def is_alternative_shape(plan: Plan, state: State) -> bool:
    """Generator alternatives: 2..6 writes; 1 write only as kind 'terminal' that completes the puzzle."""
    n = len(plan.writes)
    if plan.kind == "baseline":
        return True
    if plan.kind == "terminal":
        return 1 <= n <= MENU_MAX_WRITES and apply(state, plan).done
    return 2 <= n <= MENU_MAX_WRITES


# ----------------------------------------------------------------------------------------------- builder step
def _pseudo_puzzle(state: State) -> Puzzle:
    return Puzzle(id=state.parent, starting_values=state.starts, targets=state.targets, value_limit=state.limit)


def builder_pool(state: State, K: int = BUILDER_K):
    """Rebuild split_beam's Pool at ``state``: same defs and positions, and the K-value recency window replayed
    from the commit history exactly as construct() touches it (new values, the covered targets, and their
    operands that are still in the window)."""
    from .split_beam import Pool
    pool = Pool(_pseudo_puzzle(state), K)
    lo = 0
    for hi, cov in zip(state.commits, state.covers):
        new = []
        for (op, a, b, v) in state.prefix[lo:hi]:
            pool.add(v, (op, a, b), new)
        used = set(new) | set(cov)
        for v in list(new):
            d = pool.defs[v]
            used.update(x for x in (d[1], d[2]) if x in pool.V)
        pool.touch(used)
        lo = hi
    return pool


def builder_options(state: State, K: int = BUILDER_K, width: int = 8, pwidth: int = 2, depth: int = 10,
                    beta: float = 7.0, with_steps: bool = False):
    """Price every remaining target the way construct() does. Returns (pool, prices) with prices sorted by
    (cost, target); each entry (cost, target, steps)."""
    from .split_beam import plan_target
    pool = builder_pool(state, K)
    if pool.dirty:
        pool.build()
    prices = []
    for t in state.remaining:
        c, steps = plan_target(pool, t, width=pwidth, depth=depth, beta=beta, nprod=3)
        prices.append((c, t, steps))
    prices.sort(key=lambda x: (x[0], x[1]))
    return pool, prices


def _materialise_plan(state: State, pool, t: int, steps, kind: str, source: str) -> Plan:
    from .split_beam import materialise
    new = materialise(pool, steps)
    writes = [(pool.defs[v][0], pool.defs[v][1], pool.defs[v][2], v) for v in new]
    return make_plan(writes, kind, source, covers=(t,))


_BSTEP: dict = {}


def builder_step(state: State, K: int = BUILDER_K, width: int = 8, pwidth: int = 2, depth: int = 10,
                 beta: float = 7.0) -> Plan:
    """The unchanged builder's next commitment from ``state``: one construct() iteration, offered whole.
    Memoised per (state_key, parameters); deterministic."""
    key = (state.state_key, K, width, pwidth, depth, beta)
    if key not in _BSTEP:
        if len(_BSTEP) > 200_000:
            _BSTEP.clear()
        _BSTEP[key] = _builder_step(state, K, width, pwidth, depth, beta)
    return _BSTEP[key]


def _builder_step(state: State, K, width, pwidth, depth, beta) -> Plan:
    from .split_beam import plan_target
    if state.done:
        raise ContractError("builder_step on a finished state")
    while True:
        pool, prices = builder_options(state, K, width, pwidth, depth, beta)
        c, t, steps = prices[0]
        if c > 1 and width > pwidth:
            c2, s2 = plan_target(pool, t, width=width, depth=depth, beta=beta)
            if s2 is not None and c2 < c:
                c, steps = c2, s2
        if steps is not None:
            return _materialise_plan(state, pool, t, steps, "baseline", f"split_beam.construct.K{K}")
        s0 = min(pool.starts)          # construct()'s bootstrap: small constants 1, 2, 4
        for v, d in ((1, ("/", s0, s0)), (2, ("+", 1, 1)), (4, ("+", 2, 2))):
            if v not in pool.V and v not in pool.defs:
                return make_plan([(d[0], d[1], d[2], v)], "baseline", f"split_beam.construct.K{K}.bootstrap")
        depth *= 2
        if depth > 80:
            raise ContractError(f"{state.parent}: builder found no plan")


class Completion:
    """Content-addressed cache of builder completions: state_key -> completed State."""

    def __init__(self, K: int = BUILDER_K):
        self.K = K
        self.cache: dict[str, State] = {}
        self.cpu = 0.0
        self.calls = 0

    def complete(self, state: State) -> State:
        t0 = time.process_time()
        path, s = [], state
        while not s.done and s.state_key not in self.cache:
            path.append(s)
            s = apply(s, builder_step(s, self.K))
        end = self.cache.get(s.state_key, s)
        for p in path:
            self.cache[p.state_key] = end
        self.cpu += time.process_time() - t0
        self.calls += 1
        return end


# ----------------------------------------------------------------------------------------------- finish / replay
def program_sha(prog) -> str:
    """Full sha256 of the program, the same definition as the frozen incumbents' program_sha."""
    import hashlib
    return hashlib.sha256(json.dumps([list(i) for i in prog], separators=(",", ":")).encode()).hexdigest()


def finish(puzzle: Puzzle, state: State, info: dict | None = None):
    """Common allocator on the finished prefix + check_program. Returns (program, record)."""
    from .rank_schedule import schedule_squeeze
    if not state.done:
        raise ContractError("finish on an unfinished state")
    if puzzle.id != state.parent:
        raise ContractError("puzzle/state mismatch")
    defs = state.defs()
    pos = {w[3]: i for i, w in enumerate(state.prefix)}
    t0 = time.process_time()
    info = info if info is not None else {}
    prog = schedule_squeeze(puzzle, defs, pos, info)
    if prog is None:
        raise ContractError("allocator returned no program")
    n = check_program(puzzle, prog)
    rec = {"parent": state.parent, "state_key": state.state_key, "committed_writes": len(state.prefix),
           "replayed_len": n, "program_sha": program_sha(prog), "alloc_cpu": round(time.process_time() - t0, 4),
           "alloc_used": info.get("used")}
    return prog, rec


# ----------------------------------------------------------------------------------------------- roles
class Generator(Protocol):
    name: str

    def propose(self, state: State, caps: dict) -> list[Plan]:
        """Stateless menu at ``state``. MUST include the builder's baseline plan (builder_step) unchanged, must
        only contain plans that pass check_plan and is_alternative_shape, and may not depend on any teacher."""


class Teacher(Protocol):
    name: str

    def label(self, state: State, plans: Sequence[Plan], caps: dict) -> list[dict]:
        """One make_label row per plan (same order)."""


class Student(Protocol):
    name: str

    def scores(self, state: State, plans: Sequence[Plan]) -> list[float]:
        """Higher is better. No teacher calls."""


# ----------------------------------------------------------------------------------------------- records
_REQ = {
    "decision": ("parent", "episode", "trajectory", "state_key", "content_key", "step", "menu", "chosen",
                 "chooser", "successor_key", "generator", "student", "cpu"),
    "label": ("state_key", "content_key", "plan_id", "k", "scope", "proof_status", "regret_lo", "regret_hi",
              "v_parent", "v_successor", "teacher", "cpu", "reason"),
    "program": ("parent", "trajectory", "state_key", "committed_writes", "replayed_len", "program_sha",
                "baseline_len", "replay_status"),
}


def make_record(kind: str, **f) -> dict:
    if kind not in _REQ:
        raise ContractError(f"unknown record kind {kind!r}")
    miss = [k for k in _REQ[kind] if k not in f]
    if miss:
        raise ContractError(f"{kind}: missing {miss}")
    if kind == "label":
        if f["scope"] not in SCOPES:
            raise ContractError(f"bad scope {f['scope']!r}")
        if f["proof_status"] not in PROOF:
            raise ContractError(f"bad proof_status {f['proof_status']!r}")
        if f["scope"] == "rollout" and f["proof_status"] != "NOT_A_PROOF":
            raise ContractError("rollout costs are never proofs")
        if f["proof_status"] == "EXACT" and f["regret_lo"] != f["regret_hi"]:
            raise ContractError("EXACT label needs regret_lo == regret_hi")
    if kind == "decision" and f["chooser"] not in CHOOSERS:
        raise ContractError(f"bad chooser {f['chooser']!r}")
    rec = {"kind": kind, "contract": CONTRACT_VERSION, **f}
    rec["row_hash"] = sha(rec)
    return rec


def dumps(rec: dict) -> str:
    return canonical_json(rec)


def loads(line: str) -> dict:
    """Parse a record written by dumps(); ints come back as decimal strings inside canonical JSON, so callers
    that need ints use the dedicated reload helpers (state_from_record) or int()."""
    rec = json.loads(line)
    h = rec.pop("row_hash", None)
    if h is None or sha(rec) != h:
        raise ContractError("row_hash mismatch")
    rec["row_hash"] = h
    return rec
