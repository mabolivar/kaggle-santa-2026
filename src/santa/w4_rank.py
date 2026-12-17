"""w4_rank: masked action environment, small action scorer and explicit DAgger / ranking collection loop (Wave 4, L).

Phase 1 scope: environment, frozen feature schema, collection loop for arms H, S, D, R, smoke-level synthetic labels.
Nothing here changes a solver default, the earlier pilot (src/santa/santa_dagger_pilot.py) or the contract.

Decisions frozen for this module (outcome-blind):
* Candidate pool at a state = every contract-legal write (w4_contract.legal_actions over the current values) whose result is a
  new value, in action_id order, optionally restricted by a deterministic pool filter. Same pool and transition for every policy.
* Transition: values := values + {result}; prefix := prefix + (action_id,). Terminal when every goal is a value.
* Labels never enter the scorer's features. Optimal set = pool actions with Q == V(state) (V over the FULL legal set); if no pool
  action attains V it is a coverage miss (never injected); unsolved states are withheld.
* Roll-in mixture follows imitation's InteractiveTrajectoryCollector: one rng.uniform per step, robot if u > beta.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np

from . import w4_contract as C

SCHEMA = "w4_rank.features.v1"
FEATURES = (
    "op_plus", "op_minus", "op_times", "op_div",          # operator one-hot
    "bl_a", "bl_b", "bl_res",                              # bit lengths / bit length of the limit
    "target_hit",                                          # result is a remaining goal
    "res_divides_goal",                                    # fraction of remaining goals divisible by result (result > 1)
    "goal_divides_res",                                    # fraction of remaining goals that divide result (goal > 1)
    "goal_adjacent",                                       # fraction of remaining goals one write away from result with a current value
    "goal_closeness",                                      # min |log2(res/goal)| / log2(limit) over remaining goals
    "remaining_frac",                                      # remaining goals / 10
    "free_slot_frac",                                      # register pressure: (R - #values) / R
    "step_frac",                                           # step / max_steps
    "operand_share",                                       # fraction of other pool actions sharing an operand
)
NF = len(FEATURES)
FORBIDDEN = ("action_id", "provenance", "label", "future", "Q", "hash", "witness")
assert not any(any(f in n for f in FORBIDDEN) for n in FEATURES)
SCHEMA_HASH = hashlib.sha256((SCHEMA + "|" + ",".join(FEATURES)).encode()).hexdigest()[:16]


# ---------------------------------------------------------------------------------------------- environment
def teacher_content_key(values, remaining_goals, limit, scope) -> str:
    """Identical to w4_teacher.content_key: sha256 of canonical (sorted values, sorted REMAINING goals, limit, scope)[:16]."""
    return C.sha({"values": sorted(int(v) for v in values), "remaining": sorted(int(v) for v in remaining_goals),
                  "limit": int(limit), "scope": scope})[:16]


@dataclass(frozen=True)
class State:
    starts: tuple
    goals: tuple
    limit: int
    values: tuple          # sorted tuple of available values
    prefix: tuple          # executed action ids
    step: int

    @property
    def remaining(self):
        have = set(self.values)
        return tuple(g for g in self.goals if g not in have)

    @property
    def content_key(self) -> str:
        """Path-independent join key, T's exact formula (w4_teacher.content_key, scope relaxed_full)."""
        return teacher_content_key(self.values, self.remaining, self.limit, "relaxed_full")

    @property
    def prefix_hash(self) -> str:
        return C.sha(list(self.prefix))


def parent_dict(starts, goals, limit):
    return {"starts": sorted(int(v) for v in starts), "goals": sorted(int(v) for v in goals), "limit": int(limit)}


class ArithEnv:
    """Masked, variable-length environment over ready arithmetic writes (relaxed value-set model)."""

    def __init__(self, registers: int = 8, max_steps: int | None = None, pool_filter=None):
        self.registers = registers
        self.max_steps_fixed = max_steps
        self.pool_filter = pool_filter

    def max_steps(self, parent):
        return self.max_steps_fixed or (2 * len(parent["goals"]) + 4)

    def reset(self, parent) -> State:
        s = tuple(sorted(set(int(v) for v in parent["starts"])))
        return State(s, tuple(sorted(int(g) for g in parent["goals"])), int(parent["limit"]), s, (), 0)

    def terminal(self, st: State) -> bool:
        return not st.remaining

    def pool(self, st: State) -> list[dict]:
        have = set(st.values)
        acts = [a for a in C.legal_actions(st.values, st.limit) if a["result"] not in have]
        acts.sort(key=lambda a: a["action_id"])
        if self.pool_filter is not None:
            acts = list(self.pool_filter(st, acts))
        return acts

    def step(self, st: State, act: dict) -> State:
        if act["result"] in st.values:
            raise C.ContractError("write repeats an existing value")
        return State(st.starts, st.goals, st.limit, tuple(sorted(st.values + (act["result"],))), st.prefix + (act["action_id"],), st.step + 1)

    def to_contract_state(self, st: State, split: str, episode: int, max_steps: int):
        regs = list(st.values) + [None] * max(0, self.registers - len(st.values))
        return C.make_state(parent=C.parent_key(st.starts, st.goals, st.limit), split=split, episode=episode, step=st.step,
                            prefix_hash=st.prefix_hash, registers=regs, seen_targets=[g for g in st.goals if g in st.values],
                            remaining_goals=list(st.remaining), value_limit=st.limit, live_outs=[], suffix_uses=[],
                            free_slots=[i for i, v in enumerate(regs) if v is None], local_goals=list(st.goals), budget=max_steps,
                            scope="relaxed_full")


# ---------------------------------------------------------------------------------------------- features
def _reaches(res: int, vals, g: int, limit: int) -> bool:
    for v in vals:
        for a, b in ((res, v), (v, res)):
            for op in C.OPS:
                if C.apply_op(op, a, b) == g:
                    return True
    return False


def featurize(env: ArithEnv, st: State, pool: list[dict], max_steps: int) -> np.ndarray:
    """(len(pool), NF) raw features, permutation-equivariant in the pool; only pre-execution information."""
    n = len(pool)
    X = np.zeros((n, NF))
    if n == 0:
        return X
    rem = st.remaining
    L = max(st.limit, 2)
    bl = lambda x: int(x).bit_length() / L.bit_length()          # noqa: E731
    lg = math.log2(L)
    operands = [set(a["inputs"]) for a in pool]
    for i, a in enumerate(pool):
        r = a["result"]
        X[i, C.OPS.index(a["op"])] = 1.0
        X[i, 4], X[i, 5], X[i, 6] = bl(a["inputs"][0]), bl(a["inputs"][1]), bl(r)
        X[i, 7] = float(r in rem)
        if rem:
            X[i, 8] = sum(1 for g in rem if r > 1 and g % r == 0) / len(rem)
            X[i, 9] = sum(1 for g in rem if g > 1 and r % g == 0) / len(rem)
            vals = st.values + (r,)
            X[i, 10] = sum(1 for g in rem if g != r and _reaches(r, vals, g, st.limit)) / len(rem)
            X[i, 11] = min(abs(math.log2(r / g)) for g in rem) / lg
        X[i, 12] = len(rem) / 10.0
        X[i, 13] = (env.registers - len(st.values)) / env.registers
        X[i, 14] = st.step / max(1, max_steps)
        X[i, 15] = (sum(1 for j in range(n) if j != i and operands[i] & operands[j]) / (n - 1)) if n > 1 else 0.0
    return X


# ---------------------------------------------------------------------------------------------- labels (synthetic)
@lru_cache(maxsize=None)
def _relaxed(values: tuple, goals: tuple, limit: int, max_depth: int):
    d, _ = C.relaxed_optimum(list(values), list(goals), limit, max_depth)
    return d


@dataclass
class Label:
    status: str                     # "certified" | "coverage_miss" | "withheld"
    V: int | None
    q: np.ndarray                   # Q per pool action, nan = unknown
    opt: np.ndarray                 # boolean mask over pool (all False unless certified)


class SyntheticRelaxedLabels:
    """Exact relaxed_full labels by brute force (tiny domains only). Counts queries (stands in for T's teacher)."""
    scope = "relaxed_full"

    def __init__(self, max_depth: int = 8):
        self.max_depth = max_depth
        self.calls = 0
        self.cpu = 0.0

    def label(self, st: State, pool: list[dict]) -> Label:
        t0 = time.process_time()
        self.calls += 1
        V = _relaxed(st.values, st.goals, st.limit, self.max_depth)
        q = np.full(len(pool), np.nan)
        for i, a in enumerate(pool):
            d = _relaxed(tuple(sorted(st.values + (a["result"],))), st.goals, st.limit, self.max_depth)
            if d is not None:
                q[i] = 1 + d
        self.cpu += time.process_time() - t0
        if V is None or not pool:
            return Label("withheld", V, q, np.zeros(len(pool), bool))
        opt = q == V
        if opt.any():
            return Label("certified", V, q, opt)
        if np.isnan(q).any():
            return Label("withheld", V, q, opt)
        return Label("coverage_miss", V, q, opt)

    def query_rows(self, st: State, pool: list[dict], lab: Label, split: str, episode: int, max_steps: int, env: ArithEnv):
        """Contract QueryRows for this label (interface check against T's schema; not T's data)."""
        skey = env.to_contract_state(st, split, episode, max_steps)["state_key"]
        ch = C.sha([a["action_id"] for a in pool])
        out = []
        for a, qv in zip(pool, lab.q):
            ok = not np.isnan(qv)
            out.append(C.make_query(state_key=skey, candidate_set_hash=ch, action_id=a["action_id"], scope=self.scope,
                                    proof_status="EXACT" if ok else "UNKNOWN", lower=int(qv) if ok else 0,
                                    upper=int(qv) if ok else 0, witness_ref=None, solver_config={"kind": "synthetic_bfs"}, cpu=0.0,
                                    reason="synthetic"))
        return out


# ---------------------------------------------------------------------------------------------- scorer
class Scorer:
    """Two-layer tanh scorer, shared across actions; features normalised with statistics frozen from training parents."""

    def __init__(self, seed: int = 0, hidden: int = 8):
        r = np.random.default_rng(seed)
        self.p = {"W1": r.normal(0, 0.3, (NF, hidden)), "b1": np.zeros(hidden), "w2": r.normal(0, 0.3, hidden), "b2": np.zeros(1)}
        self.mu = np.zeros(NF)
        self.sd = np.ones(NF)
        self.m = {k: np.zeros_like(v) for k, v in self.p.items()}
        self.v = {k: np.zeros_like(v) for k, v in self.p.items()}
        self.t = 0
        self.seed, self.hidden = seed, hidden

    def clone(self):
        o = Scorer(self.seed, self.hidden)
        o.p = {k: v.copy() for k, v in self.p.items()}
        o.m = {k: v.copy() for k, v in self.m.items()}
        o.v = {k: v.copy() for k, v in self.v.items()}
        o.mu, o.sd, o.t = self.mu.copy(), self.sd.copy(), self.t
        return o

    def set_norm(self, X: np.ndarray):
        self.mu = X.mean(0)
        sd = X.std(0)
        self.sd = np.where(sd < 1e-8, 1.0, sd)

    def _fwd(self, X):
        Z = (X - self.mu) / self.sd
        H = np.tanh(Z @ self.p["W1"] + self.p["b1"])
        return Z, H, H @ self.p["w2"] + self.p["b2"][0]

    def score(self, X):
        return self._fwd(X)[2] if len(X) else np.zeros(0)

    def backward(self, X, ds):
        Z, H, _ = self._fwd(X)
        dH = np.outer(ds, self.p["w2"]) * (1 - H ** 2)
        return {"W1": Z.T @ dH, "b1": dH.sum(0), "w2": H.T @ ds, "b2": np.array([ds.sum()])}

    def adam(self, g, lr=1e-2, b1=0.9, b2=0.999, eps=1e-8):
        self.t += 1
        for k in self.p:
            self.m[k] = b1 * self.m[k] + (1 - b1) * g[k]
            self.v[k] = b2 * self.v[k] + (1 - b2) * g[k] ** 2
            self.p[k] -= lr * (self.m[k] / (1 - b1 ** self.t)) / (np.sqrt(self.v[k] / (1 - b2 ** self.t)) + eps)

    # -- checkpoint (JSON, float repr round-trips exactly, so reload is bit-identical)
    def state(self):
        f = lambda d: {k: v.tolist() for k, v in d.items()}      # noqa: E731
        return {"schema": SCHEMA_HASH, "seed": self.seed, "hidden": self.hidden, "t": self.t, "mu": self.mu.tolist(),
                "sd": self.sd.tolist(), "p": f(self.p), "m": f(self.m), "v": f(self.v)}

    def save(self, path) -> str:
        s = json.dumps(self.state(), sort_keys=True)
        open(path, "w").write(s)
        return hashlib.sha256(s.encode()).hexdigest()

    @classmethod
    def load(cls, path):
        s = json.load(open(path))
        assert s["schema"] == SCHEMA_HASH, "feature schema mismatch"
        o = cls(s["seed"], s["hidden"])
        o.t, o.mu, o.sd = s["t"], np.array(s["mu"]), np.array(s["sd"])
        for name in ("p", "m", "v"):
            setattr(o, name, {k: np.array(v) for k, v in s[name].items()})
        return o

    def weights_hash(self):
        return hashlib.sha256(json.dumps(self.state(), sort_keys=True).encode()).hexdigest()


# ---------------------------------------------------------------------------------------------- policies
def softmax(s):
    e = np.exp(s - s.max())
    return e / e.sum()


class LearnedPolicy:
    def __init__(self, model: Scorer, env: ArithEnv, sample: bool = False, version: str = "student"):
        self.model, self.env, self.sample, self.version = model, env, sample, version

    def choose(self, st, pool, X, rng):
        """Index into pool. Greedy: max score, ties to the smallest action_id (pool is action_id sorted)."""
        s = self.model.score(X)
        if self.sample:
            return int(rng.choice(len(pool), p=softmax(s)))
        return int(np.argmax(s))


class HeuristicPolicy:
    """Frozen heuristic H (also the common baseline fallback): goal hit, then goal adjacency, then closeness; ties to action_id."""
    version = "H"

    def __init__(self, env: ArithEnv):
        self.env = env

    def choose(self, st, pool, X, rng=None):
        key = [(-X[i, 7], -X[i, 10], X[i, 11], pool[i]["action_id"]) for i in range(len(pool))]
        return min(range(len(pool)), key=lambda i: key[i])


def rollout_policy(env, parent, policy, rng=None):
    """Policy-only rollout (no teacher). Returns (status, actions): status in solved | step_cap | empty_pool."""
    st = env.reset(parent)
    ms = env.max_steps(parent)
    acts = []
    while not env.terminal(st):
        if st.step >= ms:
            return "step_cap", acts
        pool = env.pool(st)
        if not pool:
            return "empty_pool", acts
        X = featurize(env, st, pool, ms)
        a = pool[policy.choose(st, pool, X, rng)]
        acts.append(a["action_id"])
        st = env.step(st, a)
    return "solved", acts


# ---------------------------------------------------------------------------------------------- collection
@dataclass
class Sample:
    parent_key: str
    split: str
    round: int
    content_key: str
    X: np.ndarray
    action_ids: list
    q: np.ndarray
    opt: np.ndarray
    status: str


@dataclass
class Dataset:
    samples: list = field(default_factory=list)

    def add(self, items, rnd):
        for s in items:
            s.round = rnd
            self.samples.append(s)

    def counts(self):
        out = {}
        for s in self.samples:
            out.setdefault(s.round, {}).setdefault(s.status, 0)
            out[s.round][s.status] += 1
        return out


def mix_action(rng, beta: float, expert_i, student_i):
    """imitation InteractiveTrajectoryCollector semantics: one uniform draw per step, robot action if u > beta.
    Returns (executed index, used_robot). Falls back to the student when the expert has no certified action."""
    use_robot = rng.uniform(0, 1) > beta
    return (student_i if (use_robot or expert_i is None) else expert_i), use_robot


def run_episode(env, parent, split, episode, student, labels, beta, rng, sample_rng, version, hooks=None):
    """One roll-in. At every visited state: teacher label (always queried), student choice recorded as `proposed`,
    executed = expert pick with prob beta else the student's choice. Returns dict(rows, samples, outcome, ...)."""
    st = env.reset(parent)
    ms = env.max_steps(parent)
    pk = C.parent_key(st.starts, st.goals, st.limit)
    rows, samples, mistakes = [], [], []
    outcome, reason = "solved", None
    while not env.terminal(st):
        if st.step >= ms:
            outcome, reason = "fallback", "step_cap"
            break
        pool = env.pool(st)
        if not pool:
            outcome, reason = "fallback", "empty_pool"
            break
        X = featurize(env, st, pool, ms)
        lab = labels.label(st, pool)
        samples.append(Sample(pk, split, -1, st.content_key, X, [a["action_id"] for a in pool], lab.q, lab.opt, lab.status))
        exp_i = int(np.flatnonzero(lab.opt)[0]) if lab.opt.any() else None     # smallest action_id in the certified set
        stu_i = student.choose(st, pool, X, sample_rng)
        ex_i, use_robot = mix_action(rng, beta, exp_i, stu_i)                   # library semantics: one draw per step
        mistake = bool(lab.opt.any() and not lab.opt[ex_i])
        sk = env.to_contract_state(st, split, episode, ms)
        succ = env.step(st, pool[ex_i])
        interv = {"source": "student" if ex_i == stu_i and use_robot else "expert", "expert_unavailable": exp_i is None,
                  "mistake": mistake, "label_status": lab.status}
        if mistake:
            interv["recovery_of"] = sk["state_key"]
            interv["recovery_successor_content_key"] = succ.content_key
            m = {"pre_state": sk["state_key"], "pre_content_key": st.content_key, "succ_content_key": succ.content_key,
                 "executed": pool[ex_i]["action_id"]}
            mistakes.append(m)
            if hooks and "on_mistake" in hooks:
                hooks["on_mistake"](st, pool[ex_i], succ)
        rows.append(C.make_episode(parent=pk, split=split, episode=episode, policy_version=version, beta=float(beta), step=st.step,
                                   state_key=sk["state_key"], proposed_action=pool[stu_i], executed_action=pool[ex_i],
                                   expert_queried=True, parent_snapshot=parent, intervention=interv))
        st = succ
    fb = None
    if outcome == "fallback":
        status, acts = rollout_policy(env, parent, HeuristicPolicy(env))
        fb = {"reason": reason, "baseline_status": status, "baseline_len": len(acts) if status == "solved" else None}
    return {"rows": rows, "samples": samples, "mistakes": mistakes, "outcome": outcome, "fallback": fb,
            "length": len(rows), "final_values": list(st.values)}


def collect_round(env, parents, student, labels, beta, seed, rnd, version, ds: Dataset, start_episode=0, sample=True, hooks=None):
    """Explicit masked collection loop (round `rnd`): rng for the beta mixture, separate rng for student sampling."""
    rng = np.random.default_rng(seed)
    srng = np.random.default_rng(seed + 7919)
    student.sample = sample if hasattr(student, "sample") else None
    eps = []
    for j, (parent, split) in enumerate(parents):
        e = run_episode(env, parent, split, start_episode + j, student, labels, beta, rng, srng, version, hooks)
        ds.add(e["samples"], rnd)
        eps.append(e)
    return eps


# ---------------------------------------------------------------------------------------------- fitting
def nll_state(s, opt):
    """Set-valued NLL of one state and d/dscore."""
    p = softmax(s)
    po = np.where(opt, p, 0.0)
    z = po.sum()
    loss = -math.log(max(z, 1e-300))
    g = p.copy()
    g[opt] = p[opt] - po[opt] / z
    g[~opt] = p[~opt]
    return loss, g


def pair_state(s, q, weight="regret", cap=5.0):
    """Mean over certified unequal pairs (a better than b) of w * softplus(s_b - s_a). Ties give no preference."""
    k = np.flatnonzero(~np.isnan(q))
    if len(k) < 2:
        return None
    sk, qk = s[k], q[k]
    dq = qk[None, :] - qk[:, None]                     # [i, j] = q_j - q_i  > 0  means i better than j
    M = dq > 0
    n = int(M.sum())
    if n == 0:
        return None
    W = np.minimum(cap, dq) if weight == "regret" else np.ones_like(dq)
    D = sk[None, :] - sk[:, None]                      # s_j - s_i
    sp = np.logaddexp(0.0, D)
    sg = 1 / (1 + np.exp(-D))
    loss = float((W * sp)[M].sum() / n)
    Gm = np.where(M, W * sg, 0.0) / n
    g = np.zeros_like(s)
    g[k] = Gm.sum(0) - Gm.sum(1)                       # d/ds_j += , d/ds_i -=
    return loss, g


def eligible(sample: Sample, loss: str) -> bool:
    if loss == "nll":
        return sample.status == "certified"
    return np.isfinite(sample.q).sum() > 1 and len(set(sample.q[np.isfinite(sample.q)])) > 1


def stats_fraction(ds: Dataset):
    """Denominators for reporting: statuses, all-tie fraction for pairwise."""
    n = len(ds.samples)
    st = {}
    for s in ds.samples:
        st[s.status] = st.get(s.status, 0) + 1
    labelled = [s for s in ds.samples if np.isfinite(s.q).sum() > 1]
    all_tie = sum(1 for s in labelled if len(set(s.q[np.isfinite(s.q)])) == 1)
    return {"states": n, "status": st, "pair_states": len(labelled) - all_tie, "all_tie_states": all_tie,
            "all_tie_fraction": (all_tie / len(labelled)) if labelled else None}


def fit(model: Scorer, ds: Dataset, loss: str, steps: int, seed: int, batch: int = 8, lr: float = 1e-2, train_splits=("train",), weight="regret"):
    """`steps` Adam updates; batch = states sampled with replacement from eligible train states; loss averaged within state,
    then within parent, then across parents of the batch. Returns (cpu_seconds, mean_loss_last_10)."""
    t0 = time.process_time()
    pool = [s for s in ds.samples if s.split in train_splits and eligible(s, loss)]
    if not pool:
        return 0.0, None
    rng = np.random.default_rng(seed)
    hist = []
    for _ in range(steps):
        idx = rng.integers(0, len(pool), batch)
        by = {}
        for i in idx:
            by.setdefault(pool[i].parent_key, []).append(pool[i])
        Xs, ds_all, total = [], [], 0.0
        for pk, lst in by.items():
            wp = 1.0 / (len(by) * len(lst))
            for s in lst:
                sc = model.score(s.X)
                if loss == "nll":
                    l, g = nll_state(sc, s.opt)
                else:
                    r = pair_state(sc, s.q, weight)
                    l, g = r
                total += wp * l
                Xs.append(s.X)
                ds_all.append(wp * g)
        grads = model.backward(np.vstack(Xs), np.concatenate(ds_all))
        model.adam(grads, lr)
        hist.append(total)
    return time.process_time() - t0, float(np.mean(hist[-10:]))


def fit_norm(model: Scorer, ds: Dataset, train_splits=("train",)):
    X = np.vstack([s.X for s in ds.samples if s.split in train_splits and len(s.X)])
    model.set_norm(X)


# ---------------------------------------------------------------------------------------------- arms
def run_arm(arm: str, seed: int, env, labels, demo_parents, round_parents, steps=300, betas=(0.5, 0.0), common=None, sample=True, weight="regret"):
    """Arm S / D / R from the common round-0 checkpoint. Returns dict(model, ds, per-round logs, episodes)."""
    assert arm in ("S", "D", "R")
    model0, ds0 = common
    model = model0.clone()
    frozen = model0.clone()
    ds = Dataset(list(ds0.samples))
    log, eps_all = [], []
    ep0 = len(demo_parents)
    loss = "pairwise" if arm == "R" else "nll"
    for r, (beta, parents) in enumerate(zip(betas, round_parents), start=1):
        roll = LearnedPolicy(frozen if arm == "S" else model, env, sample=sample)
        n0 = len(ds.samples)
        eps = collect_round(env, parents, roll, labels, beta, 1000 * seed + 10 * r, r, f"{arm}_r{r}", ds, ep0, sample)
        ep0 += len(parents)
        cpu, l = fit(model, ds, loss, steps, 1000 * seed + 100 + r, weight=weight)
        log.append({"round": r, "beta": beta, "parents": len(parents), "new_states": len(ds.samples) - n0, "total_states": len(ds.samples),
                    "mistakes": sum(len(e["mistakes"]) for e in eps), "fallbacks": sum(e["outcome"] == "fallback" for e in eps),
                    "fit_loss": l, "fit_cpu": round(cpu, 3), "roll_in": "frozen_common" if arm == "S" else "current"})
        eps_all.append(eps)
    return {"arm": arm, "seed": seed, "model": model, "ds": ds, "log": log, "episodes": eps_all}


def make_common(seed: int, env, labels, demo_parents, steps=300):
    """Round 0: expert demonstrations (beta = 1), normalisation on train parents, common NLL behaviour-cloning checkpoint."""
    model = Scorer(seed)
    ds = Dataset()
    ds0 = collect_round(env, demo_parents, LearnedPolicy(model, env), labels, 1.0, 1000 * seed, 0, "demo", ds, 0)
    fit_norm(model, ds)
    cpu, l = fit(model, ds, "nll", steps, 1000 * seed + 100)
    return model, ds, {"fit_loss": l, "fit_cpu": round(cpu, 3), "episodes": len(ds0)}


def evaluate(env, parents, policy, labels=None):
    """Greedy rollouts without teacher calls. Optimal length via labels' V only for reporting when `labels` given."""
    out = []
    for parent, split in parents:
        status, acts = rollout_policy(env, parent, policy)
        st = env.reset(parent)
        opt = _relaxed(st.values, st.goals, st.limit, 8) if labels is not None else None
        out.append({"split": split, "status": status, "len": len(acts), "opt": opt})
    return out


# ---------------------------------------------------------------------------------------------- synthetic parents
def synthetic_parents(n: int, seed: int, limit: int = 12, max_goals: int = 3, min_opt: int = 2, max_opt: int = 5):
    """Deterministic tiny parents with relaxed optimum in [min_opt, max_opt]; split by w4_contract.synthetic_split."""
    rng = np.random.default_rng(seed)
    out, seen = [], set()
    while len(out) < n:
        g = sorted(int(x) for x in rng.choice(np.arange(2, limit + 1), size=int(rng.integers(2, max_goals + 1)), replace=False))
        key = tuple(g)
        if key in seen:
            continue
        seen.add(key)
        d = _relaxed((1,), key, limit, 8)
        if d is None or not (min_opt <= d <= max_opt):
            continue
        out.append((parent_dict([1], g, limit), C.synthetic_split([1], g, limit)))
    return out


# ---------------------------------------------------------------------------------------------- T's released labels
class JoinError(RuntimeError):
    pass


class TeacherReleaseLabels:
    """Exact labels read from T's tiny relaxed release (w4_teacher exchange v1), keyed by content_key.
    Proof status is carried per query; only EXACT rows with lower == upper give Q. A silent empty join is a failure."""
    scope = "relaxed_full"

    def __init__(self, directory, expect_sums_sha="2be2b0e9042336e4004727b59a05a7e948a979b1c732d9073c099b136c76b47d"):
        import lzma
        from pathlib import Path
        d = Path(directory)
        got = hashlib.sha256((d / "SHA256SUMS").read_bytes()).hexdigest()
        if got != expect_sums_sha:
            raise JoinError(f"SHA256SUMS mismatch {got}")
        for line in (d / "SHA256SUMS").read_text().splitlines():
            h, name = line.split()
            if hashlib.sha256((d / name).read_bytes()).hexdigest() != h:
                raise JoinError(f"file hash mismatch {name}")
        rd = lambda n: (json.loads(l) for l in lzma.open(d / f"w4_teacher_tiny_v1_relaxed_{n}.jsonl.xz", "rt"))   # noqa: E731
        self.state_ck = {}
        self.index = {}
        for r in rd("index"):
            self.state_ck[r["state_key"]] = r["content_key"]
            self.index[r["content_key"]] = {"V": int(r["V"]), "status": r["proof_status"], "parent": r["parent"], "split": r["split"],
                                            "depth": int(r["depth"]), "state_key": r["state_key"]}
        self.rows = {}
        for r in rd("queries"):
            ck = self.state_ck[r["state_key"]]
            self.rows.setdefault(ck, {})[r["action_id"]] = (r["proof_status"], int(r["lower"]), int(r["upper"]))
        self.roots = {}
        self.states = {}
        for r in rd("states"):
            self.states[r["state_key"]] = r
        for ck, ix in self.index.items():
            if ix["depth"] == 0:
                st = self.states[ix["state_key"]]
                par = parent_dict([1], [int(g) for g in st["remaining_goals"]], int(st["value_limit"]))
                self.roots[ix["parent"]] = (par, ix["split"])
        self.calls = self.joined = self.missed = 0
        self.cpu = 0.0

    def parents(self):
        return [self.roots[k] for k in sorted(self.roots)]

    def label(self, st: State, pool: list[dict]) -> Label:
        self.calls += 1
        ck = st.content_key
        ix, rows = self.index.get(ck), self.rows.get(ck)
        q = np.full(len(pool), np.nan)
        if ix is None or rows is None:
            self.missed += 1
            return Label("withheld", None, q, np.zeros(len(pool), bool))
        self.joined += 1
        if ix["status"] != "EXACT":
            return Label("withheld", None, q, np.zeros(len(pool), bool))
        for i, a in enumerate(pool):
            r = rows.get(a["action_id"])
            if r and r[0] == "EXACT" and r[1] == r[2]:
                q[i] = r[1]
        V = ix["V"]
        opt = q == V
        if opt.any():
            return Label("certified", V, q, opt)
        return Label("coverage_miss" if not np.isnan(q).any() and len(pool) else "withheld", V, q, opt)

    def assert_joined(self):
        if self.joined == 0:
            raise JoinError(f"empty join: {self.calls} queries, 0 joined")
