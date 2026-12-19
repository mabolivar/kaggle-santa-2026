"""Modified value LNS (square / target-sum repair), owner comment 7859605948 on PR #1."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]

from santa import value_lns_sq as Q  # noqa: E402
from santa.io import Puzzle  # noqa: E402
from santa.recipes_b import run_arm3  # noqa: E402
from santa.verify import check_program  # noqa: E402


def test_improve_valid_never_longer_and_repair_fires():
    p = Puzzle("sq", (3, 5, 7), (1234, 4321, 999, 2026, 10000, 9999), 10**6, registers=48)
    prog, _ = run_arm3(p, "A", 1.0)
    st = {}
    out = Q.improve(p, [prog], time_limit=3.0, seed=1, stats=st)
    assert check_program(p, out) <= len(prog)
    assert st.get("square", 0) > 0
    assert st.get("errors", 0) == 0
