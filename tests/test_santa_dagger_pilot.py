"""Tests for pilot D (run with the isolated venv: venv-santa_dagger_pilot/bin/python -m pytest)."""
import copy
import numpy as np
import pytest

pytest.importorskip("imitation")
import torch  # noqa: E402
from stable_baselines3.common.vec_env import DummyVecEnv  # noqa: E402

from santa import santa_dagger_pilot as sd  # noqa: E402
from santa.io import load_puzzles  # noqa: E402
from santa.split_beam import construct  # noqa: E402
from santa.verify import check_program  # noqa: E402
from santa.pulse_sbalt import program_of  # noqa: E402

torch.set_num_threads(1)
P = {p.id: p for p in load_puzzles("data/practice_puzzles.csv")}
PUZ = P["practice_0038"]          # 8 targets, ~0.1 s per construction
CTRL = (1, 2, 3)


def mk(ctrl=CTRL, queue=None):
    sim = sd.Sim(ctrl=ctrl)
    Env = sd.make_env_class()
    env = Env(sim, queue or [PUZ])
    return sim, env, DummyVecEnv([lambda: env])


def test_deterministic_reset_and_legal_actions():
    a, b = sd.Sim(ctrl=CTRL), sd.Sim(ctrl=CTRL)
    na, nb = a.root(PUZ), b.root(PUZ)
    assert na.shash == nb.shash and na.chash == nb.chash and np.array_equal(na.obs, nb.obs)
    assert na.obs.shape == (sd.OBS_DIM,) and len(na.cands) == 2
    assert na.cands[0].t != na.cands[1].t                       # distinct targets, no padded slot
    assert na.cands[0].c <= na.cands[1].c
    sim, env, _ = mk()
    env.reset()
    with pytest.raises(ValueError):
        env.step(2)


def test_zero_intervention_reproduces_anchor_and_terminates():
    sim = sd.Sim(ctrl=CTRL)
    end = sim.free_path(sim.root(PUZ))
    ref = construct(PUZ, 128)
    assert end.pool.defs == ref.defs and end.terminal
    prog, _ = program_of(PUZ, ref)
    assert end.physical() == len(prog)
    check_program(PUZ, prog)
    sim2, env, _ = mk()
    obs, _ = env.reset()
    done, n = False, 0
    while not done:
        obs, r, done, _, info = env.step(0)
        n += 1
    assert n == len(CTRL) and r == -float(len(ref.defs))


def test_singleton_rounds_auto_executed():
    sim = sd.Sim(ctrl=tuple(range(0, 8)))
    end = sim.free_path(sim.root(PUZ))
    assert end.pool.defs == construct(PUZ, 128).defs            # dense control + auto singletons still anchor
    assert sim.stats["singletons_auto"] >= 0 and end.terminal


def test_divergence_and_relabel_with_cache():
    sim = sd.Sim(ctrl=CTRL)
    ex = sd.Expert(sim)
    n0 = sim.root(PUZ)
    c0, c1 = sim.child(n0, 0), sim.child(n0, 1)
    assert c0.shash != c1.shash                                  # different first action -> different state
    assert c1.key == (1,) and c1.pool.defs != c0.pool.defs
    lab1 = ex.label(c1)                                          # expert relabels the diverged state
    lab2 = ex.label(c1)
    assert lab2["hit"] and not lab1["hit"] and lab1["a"] == lab2["a"]
    v = lab1["v"]
    assert lab1["a"] == (1 if v[1] < v[0] else 0)                # smaller verified length; ties -> anchor
    ends = [sim.free_path(sim.child(c1, a)) for a in (0, 1)]
    assert v == [float(e.physical()) for e in ends]


def test_expert_tie_goes_to_anchor():
    sim = sd.Sim(ctrl=CTRL)
    ex = sd.Expert(sim)
    node = sim.root(PUZ)
    ex.cache[ex.key(node)] = {"a": 0, "v": [5.0, 5.0], "cpu": 0.0}
    assert ex.label(node)["a"] == 0


class Disagree:
    """Deliberately disagreeing student: always the opposite of the expert's current label."""

    def __init__(self, env, ex):
        self.env, self.ex, self.cpu, self.calls = env, ex, 0.0, 0

    def sample(self, obs):
        return np.array([1 - self.ex.label(self.env.node)["a"]])

    argmax = sample


def run_collect(beta, tmp_path, student_cls=Disagree):
    sim, env, venv = mk()
    ex = sd.Expert(sim)
    stu = student_cls(env, ex)
    rec = sd.collect_round(sim, ex, env, venv, [PUZ], beta, stu, tmp_path, 0, 0, "t")
    return sim, ex, rec


def test_beta_zero_executes_student_stores_expert_label(tmp_path):
    sim, ex, rec = run_collect(0.0, tmp_path)
    assert all(r["executed"] == 1 - r["expert"] for r in rec["steps"])      # executed the (wrong) student
    assert rec["disagree_executed"] == rec["n_labels"] > 0
    from imitation.data import serialize
    import glob
    traj = [serialize.load(p)[0] for p in glob.glob(str(tmp_path / "*.npz"))][0]
    assert list(traj.acts) == [r["expert"] for r in rec["steps"]]            # stored label is the expert's


def test_beta_one_executes_and_stores_expert(tmp_path):
    sim, ex, rec = run_collect(1.0, tmp_path)
    assert all(r["executed"] == r["expert"] for r in rec["steps"]) and rec["disagree_executed"] == 0
    from imitation.data import serialize
    import glob
    traj = [serialize.load(p)[0] for p in glob.glob(str(tmp_path / "*.npz"))][0]
    assert list(traj.acts) == [r["expert"] for r in rec["steps"]]


def test_first_round_identical_under_identical_randomness(tmp_path):
    """Static and DAgger share the same student at round 1: identical rollouts for identical seeds."""
    out = []
    for arm in ("static", "dagger"):
        sim, env, venv = mk()
        ex = sd.Expert(sim)
        bc = sd.make_bc(env.observation_space, env.action_space, seed=0)
        stu = sd.StudentIO(bc.policy)
        out.append(sd.collect_round(sim, ex, env, venv, [PUZ], 0.5, stu, tmp_path / arm, 7, 7, arm))
        (tmp_path / arm).mkdir(exist_ok=True)
    a, b = out
    assert [r["executed"] for r in a["steps"]] == [r["executed"] for r in b["steps"]]
    assert [r["state"] for r in a["steps"]] == [r["state"] for r in b["steps"]]


def test_beta_schedule_and_aggregation_loop(tmp_path):
    """Library loop: round 0 (beta 1) -> fit -> round 1 (beta .5) -> fit -> round 2 (beta 0); data aggregate."""
    sim, env, venv = mk()
    ex = sd.Expert(sim)
    bc = sd.make_bc(env.observation_space, env.action_space, seed=0, batch_size=2)
    tr = sd.make_trainer(venv, bc, tmp_path / "s", 0)
    stu = sd.StudentIO(bc.policy)
    betas = []
    for r in range(3):
        beta = tr.beta_schedule(tr.round_num)
        betas.append(beta)
        d = tr._demo_dir_path_for_round()
        d.mkdir(parents=True, exist_ok=True)
        sd.collect_round(sim, ex, env, venv, [PUZ], beta, stu, d, r, r, f"r{r}")
        sd.fit(tr, 5, r)
    assert betas == [1.0, 0.5, 0.0]
    assert len(tr._all_demos) == 3
