"""Pilot D: standard DAgger vs equal-budget static imitation on a small sequential Santa environment.

Opt-in research module (no core code changed; no defaults changed).  Uses ``rank_manifest.run_loop``,
``split_beam`` planning and ``pulse_sbalt.program_of`` (squeeze + ``check_program``) as libraries only.

Environment (one episode builds one puzzle)
-------------------------------------------
* The frozen builder is split_beam's anchor loop (K=128, nalt=1).  Its decision rounds (price c > 1) are numbered
  0, 1, 2, ...  Only the rounds in ``CTRL`` are *student decisions*; every other round is executed by the frozen
  builder (the anchor action) exactly like a singleton.  This keeps the label/CPU cost inside the pilot cap.
* A student decision has exactly two legal actions: A = the cheapest remaining target by narrow price (the anchor's
  own refined plan) and B = its distinct runner-up target with its own deterministic plan from the same pool.  If the
  runner-up has no plan the decision is a singleton and is auto-executed (excluded from decision statistics).
  No padded slots.  Committing A, ``step(0)``, reproduces the anchor exactly (tested).
* Fixed observation (``OBS_DIM`` floats): per candidate [price, immediate writes, side-covered targets, helper
  writes, operand reuse, target bits], then remaining fraction, pool pressure, decision position.  Rollout costs are
  never part of the observation.

Expert
------
Rollout expert: force each action from the identical snapshot and finish with the same frozen builder.  Each
action's value is computed at the next student-decision stage (horizon = the gap between consecutive CTRL
indices) by ``proxy = virtual length so far + sum of the remaining targets' current narrow prices``, or, if the
construction has finished, by the verified physical length.  Smaller wins, ties go to the anchor (action 0).
All costs are empirical.  ``full_label`` completes both continuations with the frozen builder (verified lengths),
used to check the proxy on a small sample.

Everything is cached by full state / candidates / continuation settings.
"""
from __future__ import annotations

import contextlib
import copy
import hashlib
import json
import time
from dataclasses import dataclass, field

import numpy as np

from . import rank_manifest as rm
from .io import Puzzle
from .pulse_sbalt import program_of, shadow_new
from .split_beam import materialise, plan_target

CTRL = (6, 12, 18, 24)         # frozen student-decision rounds (indices of c>1 rounds of the frozen builder)
OBS_DIM = 15
K_POOL = 128
CONT = "anchor_builder_K128_nalt1_full_completion_verified"


# ------------------------------------------------------------------------------------------ CPU ledger
class Ledger:
    """CPU seconds by phase (process time; includes everything charged inside the context)."""

    def __init__(self):
        self.t: dict[str, float] = {}
        self.n: dict[str, int] = {}
        self._stack: list[str] = []

    @contextlib.contextmanager
    def phase(self, name: str):
        t0 = time.process_time()
        self._stack.append(name)
        try:
            yield
        finally:
            self._stack.pop()
            dt = time.process_time() - t0
            self.t[name] = self.t.get(name, 0.0) + dt
            self.n[name] = self.n.get(name, 0) + 1
            # nested phases are subtracted from the parent so totals add up
            if self._stack:
                p = self._stack[-1]
                self.t[p] = self.t.get(p, 0.0) - dt

    def total(self) -> float:
        return sum(self.t.values())

    def as_dict(self) -> dict:
        return {k: round(v, 3) for k, v in sorted(self.t.items())}


LEDGER = Ledger()


# ------------------------------------------------------------------------------------------ nodes
@dataclass
class Cand:
    t: int
    c: int
    steps: tuple
    new: list                    # [(v, op, a, b)] new definitions if committed now


@dataclass(eq=False)
class Node:
    puzzle: Puzzle
    key: tuple                   # action prefix from the root (student decisions only)
    pool: object
    rem: set
    di: int                      # index of the pending round (CTRL member) or the final index when terminal
    cands: list | None           # [A, B] at a decision node, None when terminal
    obs: np.ndarray | None
    shash: str
    chash: str
    cpu: float                   # CPU spent creating this node from its parent (incl. auto rounds + obs)
    prices: list = field(default_factory=list)
    children: dict = field(default_factory=dict)
    n_auto: int = 0              # singleton student rounds auto-executed on the way here
    _phys: tuple | None = None   # (physical length or None, error, hash)
    verify_cpu: float = 0.0

    @property
    def terminal(self) -> bool:
        return self.cands is None

    def virtual(self) -> int:
        return len(self.pool.defs)

    def physical(self):
        """Verified physical length of a terminal node (squeeze + check_program) or None."""
        if self._phys is None:
            assert self.terminal
            t0 = time.process_time()
            try:
                with LEDGER.phase("verify"):
                    prog, _ = program_of(self.puzzle, self.pool)
                self._phys = (None if prog is None else len(prog), None if prog else "squeeze failed",
                              None if prog is None else hashlib.sha256(json.dumps(prog).encode()).hexdigest()[:16])
            except Exception as e:  # noqa: BLE001 - surfaced, never converted to a tie
                self._phys = (None, repr(e)[:120], None)
            self.verify_cpu = time.process_time() - t0
        return self._phys[0]


def _shadow(pool, steps):
    return shadow_new(pool, steps)


def make_candidates(puzzle: Puzzle, dec) -> list | None:
    """[A, B] for a decision (A = anchor's refined plan; B = distinct runner-up target), or None if singleton."""
    pool, p = dec.pool, dec.params
    A = Cand(dec.t, dec.c, tuple(dec.steps), _shadow(pool, dec.steps))
    opts = sorted(((c, t, s) for c, t, s in dec.prices if t != dec.t and s is not None), key=lambda x: (x[0], x[1]))
    if not opts:
        return None
    cu, u, su = opts[0]
    if cu > 1 and p["width"] > p["pwidth"]:
        c2, s2 = plan_target(pool, u, width=p["width"], depth=p["depth"], beta=p["beta"])
        if s2 is not None and c2 < cu:
            cu, su = c2, s2
    B = Cand(u, cu, tuple(su), _shadow(pool, su))
    return [A, B]


def features(puzzle: Puzzle, pool, rem, di: int, cands: list) -> np.ndarray:
    targets = set(puzzle.targets)
    out = []
    for c in cands:
        new = c.new
        vals = {v for v, *_ in new}
        ops = [x for _, _, a, b in new for x in (a, b)]
        side = sum(1 for v in vals if v in rem and v != c.t)
        helpers = sum(1 for v in vals if v not in targets)
        reuse = (sum(1 for x in ops if x in pool.V or x in pool.starts) / (len(ops) + 1e-9)) if ops else 1.0
        out += [c.c / 10.0, len(new) / 10.0, side / 4.0, helpers / 10.0, reuse, c.t.bit_length() / 64.0]
    out += [len(rem) / max(len(puzzle.targets), 1), len(pool.V) / K_POOL, di / 30.0]
    return np.asarray(out, np.float32)


# ------------------------------------------------------------------------------------------ simulator
class Sim:
    """Deterministic simulator with a node tree per puzzle (cache by action prefix; children computed lazily)."""

    def __init__(self, ctrl=CTRL, K: int = K_POOL):
        self.ctrl, self.K = tuple(ctrl), K
        self.roots: dict[str, Node] = {}
        self.stats = {"nodes": 0, "node_hits": 0, "singletons_auto": 0, "failures": 0}
        self.trace: set | None = None      # nodes touched by the current arm/round (standalone CPU accounting)

    # -- core: run the frozen builder from (pool, rem, start) to the next CTRL decision (or the end)
    def _advance(self, puzzle: Puzzle, pool, rem, start: int, key: tuple, n_auto: int = 0) -> Node:
        t0 = time.process_time()
        nxt_list = [i for i in self.ctrl if i >= start]
        while True:
            nxt = nxt_list[0] if nxt_list else None
            with LEDGER.phase("env"):
                pool, rem, dec = rm.run_loop(puzzle, K=self.K, nalt=1, pool=pool, rem=rem, start_index=start,
                                             stop_at=nxt)
            if dec is None:
                cpu = time.process_time() - t0
                self.stats["nodes"] += 1
                return Node(puzzle, key, pool, rem, start, None, None, rm.state_hash(pool, rem), "terminal", cpu,
                            n_auto=n_auto)
            with LEDGER.phase("env"):
                cands = make_candidates(puzzle, dec)
            if cands is not None:
                obs = features(puzzle, pool, rem, dec.index, cands)
                cpu = time.process_time() - t0
                self.stats["nodes"] += 1
                return Node(puzzle, key, pool, rem, dec.index, cands, obs, rm.state_hash(pool, rem),
                            rm.candidates_hash([[list(x) for x in c.new] for c in cands]), cpu,
                            prices=[(c, t) for c, t, _ in dec.prices], n_auto=n_auto)
            # singleton student round: auto-execute the anchor action, excluded from decision statistics
            self.stats["singletons_auto"] += 1
            n_auto += 1
            pool, rem = self._commit(pool, rem, dec.t, dec.steps)
            start = dec.index + 1
            nxt_list = [i for i in self.ctrl if i >= start]

    @staticmethod
    def _commit(pool, rem, t, steps):
        """Exactly the commit lines of run_loop for a chosen plan (works for any target t)."""
        new = materialise(pool, steps)
        used = set(new) | {t}
        for v in list(new):
            d = pool.defs[v]
            used.update(x for x in (d[1], d[2]) if x in pool.V)
        pool.touch(used)
        rem -= set(new)
        rem.discard(t)
        return pool, rem

    def root(self, puzzle: Puzzle) -> Node:
        if puzzle.id not in self.roots:
            pool = rm.Pool(puzzle, self.K)
            rem = set(puzzle.targets) - pool.starts
            self.roots[puzzle.id] = self._advance(puzzle, pool, rem, 0, ())
        else:
            self.stats["node_hits"] += 1
        return self.roots[puzzle.id]

    def child(self, node: Node, a: int) -> Node:
        assert not node.terminal and a in (0, 1)
        if a in node.children:
            self.stats["node_hits"] += 1
            if self.trace is not None:
                self.trace.add(node.children[a])
            return node.children[a]
        c = node.cands[a]
        pool = copy.deepcopy(node.pool)
        rem = set(node.rem)
        pool, rem = self._commit(pool, rem, c.t, c.steps)
        ch = self._advance(node.puzzle, pool, rem, node.di + 1, node.key + (a,))
        node.children[a] = ch
        if self.trace is not None:
            self.trace.add(ch)
        return ch

    def touch_expert(self, node: Node):
        """A cached label still stands for the continuations it needed (standalone CPU accounting)."""
        if self.trace is not None:
            for a in (0, 1):
                n = node.children.get(a)
                while n is not None:
                    self.trace.add(n)
                    n = n.children.get(0) if not n.terminal else None

    def traced_cpu(self) -> float:
        return sum(n.cpu + getattr(n, "verify_cpu", 0.0) for n in (self.trace or ()))

    def free_path(self, node: Node, actions=None):
        """Follow the anchor (action 0) to the end; returns the terminal node."""
        while not node.terminal:
            node = self.child(node, 0)
        return node


# ------------------------------------------------------------------------------------------ expert
class ExpertFailure(RuntimeError):
    pass


class Expert:
    """Rollout expert: force each action from the identical snapshot, finish both continuations with the frozen
    builder (all later student decisions executed as the anchor) + allocator (squeeze + check_program), smaller
    verified physical length wins, ties go to the anchor (action 0).  Cached by full state, candidates and
    continuation.  Costs are empirical (one continuation per action), not exact optima."""

    def __init__(self, sim: Sim):
        self.sim = sim
        self.cache: dict[tuple, dict] = {}
        self.calls = 0
        self.cache_hits = 0
        self.cpu = 0.0
        self.failures = 0

    def key(self, node: Node):
        return (node.shash, node.chash, CONT)

    def label(self, node: Node) -> dict:
        self.calls += 1
        k = self.key(node)
        if k in self.cache:
            self.cache_hits += 1
            self.sim.touch_expert(node)
            return dict(self.cache[k], hit=True)
        t0 = time.process_time()
        with LEDGER.phase("expert"):
            ends = [self.sim.free_path(self.sim.child(node, a)) for a in (0, 1)]
            ph = [e.physical() for e in ends]
        fail = [x is None for x in ph]
        if all(fail):
            self.failures += 1
            raise ExpertFailure(f"{node.puzzle.id} {node.key}: both continuations failed squeeze/verify")
        if any(fail):              # a failed continuation loses to a verified one; counted, never a tie
            self.failures += 1
            ph = [float("inf") if f else x for f, x in zip(fail, ph)]
        a = 1 if ph[1] < ph[0] else 0
        rec = {"a": a, "v": [float(x) for x in ph], "cpu": time.process_time() - t0, "failed": fail}
        self.cpu += rec["cpu"]
        self.cache[k] = rec
        return dict(rec, hit=False)


# ------------------------------------------------------------------------------------------ gym env
def make_env_class():  # noqa: C901
    import gymnasium as gym
    from gymnasium import spaces

    class SantaEnv(gym.Env):
        """Sequential decisions on a queue of puzzles; reward = -(final virtual length) at the end, else 0."""

        metadata = {}

        def __init__(self, sim: Sim, queue=None):
            super().__init__()
            self.sim = sim
            self.queue = list(queue or [])
            self.observation_space = spaces.Box(-10.0, 10.0, (OBS_DIM,), np.float32)
            self.action_space = spaces.Discrete(2)
            self.node: Node | None = None
            self.episode_log: list[dict] = []
            self._idle = np.zeros(OBS_DIM, np.float32)
            self.done_nodes: list[Node] = []
            self.last_node: Node | None = None
            self.last_action: int | None = None

        def set_queue(self, q):
            self.queue = list(q)

        def reset(self, *, seed=None, options=None):
            super().reset(seed=seed)
            if not self.queue:
                self.node = None
                return self._idle.copy(), {"idle": True}
            puzzle = self.queue.pop(0)
            node = self.sim.root(puzzle)
            while node.terminal:           # puzzle with no student decision at all
                self.done_nodes.append(node)
                if not self.queue:
                    self.node = None
                    return self._idle.copy(), {"idle": True}
                node = self.sim.root(self.queue.pop(0))
            self.node = node
            return node.obs.copy(), {"puzzle": puzzle.id}

        def step(self, action):
            node = self.node
            assert node is not None and not node.terminal
            a = int(action)
            if a not in (0, 1):
                raise ValueError(f"illegal action {a}")
            ch = self.sim.child(node, a)
            self.node = ch
            self.last_node, self.last_action = ch, a
            if ch.terminal:
                self.done_nodes.append(ch)
                return self._idle.copy(), -float(ch.virtual()), True, False, {"puzzle": node.puzzle.id,
                                                                              "virtual": ch.virtual()}
            return ch.obs.copy(), 0.0, False, False, {"puzzle": node.puzzle.id}

    return SantaEnv


# ------------------------------------------------------------------------------------------ learning (imitation)
def make_bc(obs_space, act_space, seed: int, batch_size: int = 16, lr: float = 1e-3, net=(32, 32)):
    """Small MLP policy + imitation BC trainer (imitation 1.0.1)."""
    import torch
    from imitation.algorithms import bc
    from stable_baselines3.common.policies import ActorCriticPolicy
    torch.manual_seed(seed)
    policy = ActorCriticPolicy(obs_space, act_space, lr_schedule=lambda _: lr, net_arch=list(net))
    return bc.BC(observation_space=obs_space, action_space=act_space, rng=np.random.default_rng(seed),
                 policy=policy, batch_size=batch_size, optimizer_kwargs={"lr": lr}, l2_weight=0.0,
                 ent_weight=1e-3, device="cpu")


def make_trainer(venv, bc_trainer, scratch_dir, seed: int):
    from imitation.algorithms.dagger import DAggerTrainer, LinearBetaSchedule
    return DAggerTrainer(venv=venv, scratch_dir=str(scratch_dir), rng=np.random.default_rng(seed),
                         beta_schedule=LinearBetaSchedule(2), bc_trainer=bc_trainer)


def fit(trainer, n_batches: int, torch_seed: int):
    import torch
    torch.manual_seed(torch_seed)
    t0 = time.process_time()
    with LEDGER.phase("fit"):
        trainer.extend_and_update(dict(n_batches=n_batches, log_rollouts_venv=None, log_interval=10 ** 9,
                                       progress_bar=False))
    return time.process_time() - t0


class StudentIO:
    """Student inference: stochastic sampling for collection (imitation default), argmax for evaluation."""

    def __init__(self, policy):
        self.policy = policy
        self.cpu = 0.0
        self.calls = 0

    def sample(self, obs):
        t0 = time.process_time()
        with LEDGER.phase("student_inference"):
            a = self.policy.predict(obs, deterministic=False)[0]
        self.cpu += time.process_time() - t0
        self.calls += len(obs)
        return a

    def argmax(self, obs):
        t0 = time.process_time()
        with LEDGER.phase("student_inference"):
            a = self.policy.predict(obs, deterministic=True)[0]
        self.cpu += time.process_time() - t0
        self.calls += len(obs)
        return a


def collect_round(sim: Sim, expert: Expert, env, venv, puzzles, beta: float, robot: StudentIO, save_dir,
                  rng_seed: int, torch_seed: int, tag: str, argmax_student: StudentIO | None = None) -> dict:
    """One imitation InteractiveTrajectoryCollector round over `puzzles` (episode per puzzle).

    The collector stores the expert's label at every student decision regardless of what is executed (library
    semantics); the executed action is the expert's with probability beta, else the (sampled) student's."""
    import torch
    from imitation.algorithms.dagger import InteractiveTrajectoryCollector
    torch.manual_seed(torch_seed)
    coll = InteractiveTrajectoryCollector(venv, get_robot_acts=robot.sample, beta=beta, save_dir=str(save_dir),
                                          rng=np.random.default_rng(rng_seed))
    skipped = [p.id for p in puzzles if sim.root(p).terminal]      # no student decision at all
    puzzles = [p for p in puzzles if not sim.root(p).terminal]
    env.set_queue(puzzles)
    sim.trace = set()
    cpu0, hits0, calls0, ecpu0 = time.process_time(), expert.cache_hits, expert.calls, expert.cpu
    inf0 = robot.cpu + (argmax_student.cpu if argmax_student else 0.0)
    obs = coll.reset()
    steps, eps = [], []
    n_done = 0
    cur: list[dict] = []
    while n_done < len(puzzles):
        node = env.node
        assert node is not None and not node.terminal
        lab = expert.label(node)
        if node.key == ():          # root label's anchor continuation must equal the anchor's verified length
            assert lab["v"][0] == float(sim.free_path(node).physical()), "root label != anchor"
        sdet = int(argmax_student.argmax(obs)[0]) if argmax_student else None
        obs, _, done, infos = coll.step(np.array([lab["a"]]))
        ex = env.last_action
        rec = {"tag": tag, "puzzle": node.puzzle.id, "di": node.di, "state": node.shash, "obs": [float(x) for x in node.obs],
               "expert": lab["a"], "values": lab["v"], "hit": lab["hit"], "executed": ex,
               "student_argmax": sdet, "executed_is_expert": ex == lab["a"],
               "regret_student": None if sdet is None else lab["v"][sdet] - min(lab["v"]),
               "off_anchor": any(k != 0 for k in env.last_node.key), "key": list(env.last_node.key)}
        cur.append(rec)
        steps.append(rec)
        if bool(done[0]):
            n_done += 1
            fin = env.done_nodes[-1]
            eps.append({"puzzle": node.puzzle.id, "key": list(fin.key), "virtual": fin.virtual(),
                        "physical": fin.physical(), "n_steps": len(cur)})
            cur = []
    wall_cpu = time.process_time() - cpu0
    st = [r for r in steps]
    first_diff = []
    for e in eps:
        ks = e["key"]
        first_diff.append(next((i for i, k in enumerate(ks) if k != 0), None))
    return {"tag": tag, "beta": beta, "skipped_no_decision": skipped, "puzzles": [p.id for p in puzzles], "n_puzzles": len(puzzles), "n_labels": len(st), "steps": steps,
            "episodes": eps, "cpu_actual": wall_cpu, "teacher_cpu_computed": expert.cpu - ecpu0,
            "cache_hits": expert.cache_hits - hits0, "expert_calls": expert.calls - calls0,
            "standalone_cpu": sim.traced_cpu(), "student_cpu": robot.cpu + (argmax_student.cpu if argmax_student else 0.0) - inf0,
            "first_diff_index": first_diff,
            "unique_states": len({r["state"] for r in st}), "disagree_executed": sum(1 for r in st if r["executed"] != r["expert"]),
            "student_expert_disagree": sum(1 for r in st if r["student_argmax"] is not None and r["student_argmax"] != r["expert"]),
            "regret_total": sum(r["regret_student"] or 0.0 for r in st),
            "expert_not_anchor": sum(1 for r in st if r["expert"] != 0)}


def evaluate_student(sim: Sim, puzzle: Puzzle, student: StudentIO) -> dict:
    """Whole student trajectory without expert help (argmax policy); verified physical length."""
    sim.trace = set()
    node = sim.root(puzzle)
    acts, obs_hist = [], []
    inf0 = student.cpu
    while not node.terminal:
        a = int(student.argmax(node.obs[None, :])[0])
        acts.append(a)
        node = sim.child(node, a)
    ph = node.physical()
    return {"puzzle": puzzle.id, "actions": acts, "physical": ph, "virtual": node.virtual(),
            "program_hash": node._phys[2], "error": node._phys[1], "standalone_cpu": sim.traced_cpu(),
            "student_inference_cpu": student.cpu - inf0}
