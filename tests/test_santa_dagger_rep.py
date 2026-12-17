"""D2: seed/output parameterisation leaves the seed-0 pilot unchanged (run with the isolated venv)."""
import argparse
import importlib.util
import shutil
from pathlib import Path

import pytest

pytest.importorskip("imitation")
import torch  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("sdp_script", ROOT / "scripts/santa_dagger_pilot.py")
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)
DATA0 = ROOT / "docs/plans/santa_dagger_pilot-data"


def test_defaults_are_original_pilot():
    assert S.configure() == (0, DATA0)
    assert S.configure(0) == (0, DATA0)
    assert (S.NB, S.BATCH, S.N_DEMO, S.N_R1, S.N_R2) == (3000, 8, 4, 4, 4)
    assert S.configure(1)[1] == ROOT / "docs/plans/santa_dagger_rep-data/seed1"
    assert S.configure(1, "/tmp/x")[1] == Path("/tmp/x")
    S.configure()


def test_seed0_refit_reproduces_committed_checkpoint(tmp_path):
    """Seed 0 with a different output directory: refit from the committed round-0 demos reproduces common_bc.pt."""
    for f in ("round0_demo.json",):
        shutil.copy(DATA0 / f, tmp_path / f)
    shutil.copytree(DATA0 / "scratch_common", tmp_path / "scratch_common")
    S.configure(0, tmp_path)
    try:
        S.stage_demo(argparse.Namespace())
    finally:
        S.configure()
    new = torch.load(tmp_path / "common_bc.pt")["policy"]
    old = torch.load(DATA0 / "common_bc.pt")["policy"]
    assert new.keys() == old.keys()
    for k in old:
        assert torch.equal(new[k], old[k]), k


def test_seed1_differs_in_init():
    S.configure(1)
    from santa import santa_dagger_pilot as sd
    sim, env, _ = S.new_env()
    a = sd.make_bc(env.observation_space, env.action_space, 0).policy.state_dict()
    b = sd.make_bc(env.observation_space, env.action_space, 1).policy.state_dict()
    S.configure()
    assert any(not torch.equal(a[k], b[k]) for k in a)
