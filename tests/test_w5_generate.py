"""Wave 5 G: generator legality, baseline presence, determinism/statelessness, no teacher imports."""
import ast
from pathlib import Path

import pytest

from santa import w5_contract as W
from santa import w5_generate as G
from santa import w5_loop as LP
from santa.io import load_puzzles

ROOT = Path(__file__).resolve().parents[1]
PRACTICE = ROOT / "data/practice_puzzles.csv"
needs_data = pytest.mark.skipif(not PRACTICE.exists(), reason="practice data not present")
CAPS = {"menu_max": 8}


def _p(pid):
    return {p.id: p for p in load_puzzles(PRACTICE)}[pid]


def _walk(gen, state, n):
    out = []
    for _ in range(n):
        if state.done:
            break
        m = LP.checked_menu(gen, state, CAPS)       # baseline, legality, shapes, cap
        out.append((state, m))
        state = W.apply(state, m[0])
    return out


@needs_data
def test_menus_legal_and_baseline_first():
    gen = G.GroupGenerator()
    for state, m in _walk(gen, W.root_state(_p("practice_0038")), 9):
        assert m[0].plan_id == W.builder_step(state).plan_id and m[0].kind == "baseline"
        assert m[0] == W.builder_step(state)          # baseline object unchanged (meta untouched)
        assert len(m) <= 8 and len({p.plan_id for p in m}) == len(m)
        for p in m:
            W.check_plan(state, p)
            assert W.is_alternative_shape(p, state)


@needs_data
def test_nonbaseline_options_exist_on_hard_parent():
    gen = G.GroupGenerator()
    state = W.root_state(_p("practice_0058"))
    for _ in range(3):
        state = W.apply(state, W.builder_step(state))
    m = LP.checked_menu(gen, state, CAPS)
    assert len(m) > 1 and any(p.kind in ("joint", "independent") for p in m[1:])
    assert all(2 <= len(p.writes) <= 6 for p in m[1:] if p.kind != "terminal")


@needs_data
def test_deterministic_and_stateless():
    state = W.root_state(_p("practice_0038"))
    for _ in range(3):
        state = W.apply(state, W.builder_step(state))
    a = G.GroupGenerator().propose(state, CAPS)
    g2 = G.GroupGenerator()
    g2.propose(W.root_state(_p("practice_0038")), CAPS)        # unrelated earlier call must not matter
    b = g2.propose(state, CAPS)
    assert [p.plan_id for p in a] == [p.plan_id for p in b] and [p.meta for p in a] == [p.meta for p in b]
    assert [p.plan_id for p in G.GroupGenerator().propose(state, CAPS)] == [p.plan_id for p in a]


@needs_data
def test_choosers_run_without_teacher():
    state = W.root_state(_p("practice_0038"))
    for _ in range(3):
        state = W.apply(state, W.builder_step(state))
    m = G.GroupGenerator().propose(state, CAPS)
    for ch in (G.UnchangedBuilder(), G.IndependentChooser(), G.JointChooser()):
        sc = ch.scores(state, m)
        assert len(sc) == len(m)
    sc = G.UnchangedBuilder().scores(state, m)
    assert max(range(len(m)), key=lambda k: sc[k]) == 0


def test_no_teacher_imports():
    src = (ROOT / "src/santa/w5_generate.py").read_text()
    mods = set()
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.ImportFrom):
            mods.add((n.module or "") + "." + ",".join(a.name for a in n.names))
        elif isinstance(n, ast.Import):
            mods.update(a.name for a in n.names)
    joined = " ".join(sorted(mods)).lower()
    assert "teacher" not in joined and "w5_stubs" not in joined and "w5_learn" not in joined
    assert "Completion" not in src.split('"""', 2)[2].replace("Completion().complete", "")  # no rollouts in G
