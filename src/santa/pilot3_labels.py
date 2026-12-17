"""Pilot3 D3: reprice the DAgger teacher without retraining.

Opt-in research module (no core code changed, no defaults changed, no model fitting).  Uses
``santa_dagger_pilot.Sim`` / ``Expert`` semantics unchanged: action order, state definitions, continuation (all later
student decisions executed as the anchor action), seeds and tie rule (ties go to the anchor, action 0) are frozen.
The only thing that varies is the allocator that turns the completed pool of each alternative into a verified
physical length:

* ``squeeze``  : the original expert (``pulse_sbalt.program_of`` = ``squeeze`` + ``check_program``);
* ``r8``       : ``rank_schedule.schedule_squeeze`` (40 restarts, seed 0) + ``check_program``.

The allocator identity is part of every cache key.  A state is *reconstructed* by walking the recorded action prefix
from the root and checking the recorded state hash and observation; a state that does not match is reported as
unreconstructible and never replaced by anything else.
"""
from __future__ import annotations

import time

import numpy as np

from . import rank_manifest as rm
from . import santa_dagger_pilot as sd
from .pulse_sbalt import program_of
from .rank_schedule import DEFAULT_RESTARTS, DEFAULT_SEED, schedule_squeeze
from .verify import check_program

INF = float("inf")
ALLOCATORS = ("squeeze", "r8")
R8_ID = f"r8:schedule_squeeze:restarts{DEFAULT_RESTARTS}:seed{DEFAULT_SEED}"
ALLOCATOR_ID = {"squeeze": "squeeze:virtual_registers.squeeze", "r8": R8_ID}


class Unreconstructible(RuntimeError):
    pass


class MissingWitness(RuntimeError):
    """Both alternatives lack a verified program under the allocator: no label can be defined."""


# ------------------------------------------------------------------------------------------ allocators
def allocate(puzzle, pool, which: str) -> dict:
    """Verified physical length of a completed pool under one allocator.  len None = no verified witness."""
    t0 = time.process_time()
    info: dict = {}
    try:
        if which == "squeeze":
            prog, _ = program_of(puzzle, pool)
        elif which == "r8":
            prog = schedule_squeeze(puzzle, pool.defs, pool.pos, info)
            if prog is not None:
                check_program(puzzle, prog)
        else:
            raise ValueError(which)
        err = None if prog is not None else "no witness"
        n = None if prog is None else len(prog)
    except Exception as e:  # noqa: BLE001 - surfaced, never converted into a tie
        n, err = None, repr(e)[:120]
    out = {"len": n, "error": err, "cpu": round(time.process_time() - t0, 4)}
    if which == "r8":
        out["used"] = info.get("used")
        out["rebuilds"] = info.get("rebuilds_new")
    return out


# ------------------------------------------------------------------------------------------ decision rule
def decide(values) -> int:
    """The frozen tie rule of the old expert: action 1 only if STRICTLY shorter, ties to the anchor (action 0).
    A missing witness (None / inf) loses to a verified one; both missing raises (never a tie)."""
    v = [INF if x is None else float(x) for x in values]
    if v[0] == INF and v[1] == INF:
        raise MissingWitness("both continuations lack a verified program")
    return 1 if v[1] < v[0] else 0


# ------------------------------------------------------------------------------------------ reconstruction
def reconstruct(sim: sd.Sim, puzzle, key, state_hash: str, obs, atol: float = 1e-6):
    """Node at the recorded action prefix; raises Unreconstructible on any mismatch."""
    node = sim.root(puzzle)
    for i, a in enumerate(key):
        if node.terminal:
            raise Unreconstructible(f"prefix {tuple(key)} reaches a terminal node at step {i}")
        node = sim.child(node, int(a))
    if node.terminal:
        raise Unreconstructible("final node of prefix is terminal")
    if node.shash != state_hash:
        raise Unreconstructible(f"state hash {node.shash} != recorded {state_hash}")
    if obs is not None and not np.allclose(np.asarray(obs, np.float32), node.obs, atol=atol):
        raise Unreconstructible("observation differs from the recorded one")
    return node


# ------------------------------------------------------------------------------------------ repriced expert
class Repricer:
    """Two completed alternatives of a state, priced under both allocators.  Cache keys include the allocator."""

    def __init__(self, sim: sd.Sim):
        self.sim = sim
        self.cache: dict[tuple, dict] = {}
        self.leaf_cache: dict[tuple, dict] = {}

    def leaf(self, term: sd.Node, which: str) -> dict:
        k = (term.puzzle.id, term.key, term.shash, ALLOCATOR_ID[which])
        if k not in self.leaf_cache:
            self.leaf_cache[k] = allocate(term.puzzle, term.pool, which)
        return self.leaf_cache[k]

    def label(self, node: sd.Node) -> dict:
        ck = (node.shash, node.chash, sd.CONT, tuple(ALLOCATOR_ID[w] for w in ALLOCATORS))
        if ck in self.cache:
            return dict(self.cache[ck], hit=True)
        out = self._label(node)
        self.cache[ck] = out
        return dict(out, hit=False)

    def _label(self, node: sd.Node) -> dict:
        t0 = time.process_time()
        ends = [self.sim.free_path(self.sim.child(node, a)) for a in (0, 1)]
        out = {"virtual": [e.virtual() for e in ends], "end_keys": [list(e.key) for e in ends],
               "build_cpu": round(time.process_time() - t0, 3)}
        for w in ALLOCATORS:
            L = [self.leaf(e, w) for e in ends]
            v = [x["len"] for x in L]
            rec = {"v": [None if x is None else float(x) for x in v], "detail": L}
            try:
                rec["a"] = decide(v)
            except MissingWitness as e:
                rec["a"], rec["error"] = None, str(e)
            out[w] = rec
        return out
