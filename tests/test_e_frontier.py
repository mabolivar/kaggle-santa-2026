"""Lane E driver tests. Searches run only on the debug parent practice_0038 (excluded from E's cohorts)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import e_frontier as E  # noqa: E402
import pulse_scale as ps  # noqa: E402
from santa.io import Puzzle  # noqa: E402
from santa.verify import check_program  # noqa: E402

DEBUG = "practice_0038"


def _debug_inc():
    p = E.load([DEBUG])[DEBUG]
    prog, U = ps.build_incumbent(p)
    return p, prog, U


def test_bands():
    assert [E.band_of(g) for g in (0, 1, 2, 3, 4, 5, 6, 7, 9, 10, 12, 13, 200)] == \
        ["0", "1-2", "1-2", "3-4", "3-4", "5-6", "5-6", "7-9", "7-9", "10-12", "10-12", "13+", "13+"]


def test_replay_sha_separators():
    assert E.replay_sha([("+", 0, 1, 2)]) == E.replay_sha([["+", 0, 1, 2]])
    import hashlib
    assert E.replay_sha([("+", 0, 1, 2)]) == hashlib.sha256(b'[["+",0,1,2]]').hexdigest()


def test_residual_mapping_roundtrip():
    p, prog, U = _debug_inc()
    states = E.replay_regs(p, prog)
    assert not states[-1][1]
    for t in range(1, U):
        regs, rem = states[t]
        if not rem:
            break
        q, s2a = E.residual_puzzle(p, regs, rem, t)
        assert sorted(s2a) == list(range(p.registers))
        suf = E.to_synth(prog[t:], s2a)
        assert E.to_actual(suf, s2a) == prog[t:]
        assert check_program(q, suf) == U - t
        assert check_program(p, prog[:t] + E.to_actual(suf, s2a)) == U


def test_duplicate_live_values_preserved():
    p = Puzzle(id="dup", starting_values=(2, 3), targets=(5, 10), value_limit=100, registers=4)
    prog = [("+", 0, 1, 2), ("+", 0, 0, 1), ("*", 2, 1, 3)]   # regs after 2: [2,4,5,None]; 5*... 
    prog = [("+", 0, 1, 2), ("+", 2, 2, 3)]
    assert check_program(p, prog) == 2
    regs, rem = E.replay_regs(p, prog)[1]
    q, s2a = E.residual_puzzle(p, regs, rem, 1)
    assert q.starting_values == (2, 3, 5) and q.targets == (10,)
    assert check_program(q, E.to_synth(prog[1:], s2a)) == 1


def test_search_on_debug_residual_certifies_or_bounds():
    """A late residual of the debug parent: L <= U always; a proof must replay on the original puzzle."""
    p, prog, U = _debug_inc()
    states = E.replay_regs(p, prog)
    t = max(t for t in range(1, U) if states[t][1])
    regs, rem = states[t]
    q, s2a = E.residual_puzzle(p, regs, rem, t)
    suf = E.to_synth(prog[t:], s2a)
    rows, final, wits = ps.run_one(q, suf, E.replay_sha(suf), cpu_cap=5.0, checkpoints=(5.0,))
    assert final["L"] <= final["U"] <= U - t
    assert final["proved"]                     # a single outstanding goal: trivially or quickly proved
    full = prog[:t] + E.to_actual(suf, s2a)
    assert check_program(p, full) == U


def test_whole_debug_parent_bounds_consistent():
    p, prog, U = _debug_inc()
    rows, final, wits = ps.run_one(p, prog, E.replay_sha(prog), cpu_cap=2.0, checkpoints=(1.0, 2.0))
    assert final["n"] <= final["L"] <= final["U"] == U
    for name, w in wits.items():
        assert check_program(p, [tuple(i) for i in w["program"]]) == w["len"] < U


def test_lock_name_safe():
    assert E.lock_path("practice_0001@12").name == "E_practice_0001_at_12.lock"
