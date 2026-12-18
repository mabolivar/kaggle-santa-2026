"""Wave 5 contract and end-to-end loop. Must stay green at every merge into wave5/integration."""
import dataclasses
import json
import lzma
from pathlib import Path

import pytest

from santa import w5_contract as W
from santa import w5_loop as LP
from santa import w5_stubs as S
from santa.io import Puzzle, load_puzzles

ROOT = Path(__file__).resolve().parents[1]
PRACTICE = ROOT / "data/practice_puzzles.csv"
needs_data = pytest.mark.skipif(not PRACTICE.exists(), reason="practice data not present")

TINY = Puzzle(id="tiny", starting_values=(1,), targets=(3, 4), value_limit=8)


def _p38():
    return {p.id: p for p in load_puzzles(PRACTICE)}["practice_0038"]


def test_root_and_plan_validation():
    s = W.root_state(TINY)
    assert s.remaining == (3, 4) and s.values == frozenset({1}) and not s.done
    ok = W.make_plan([("+", 1, 1, 2), ("+", 2, 1, 3)], "independent", "t", covers=(3,))
    s2 = W.apply(s, ok)
    assert s2.remaining == (4,) and s2.commits == (2,) and s2.covers == ((3,),)
    assert s.prefix == () and s.state_key != s2.state_key          # parent untouched: rewind = keep parent
    for bad in ([("+", 1, 2, 3)],                                  # operand 2 not available
                [("+", 1, 1, 3)],                                  # wrong result
                [("+", 1, 1, 2), ("-", 2, 1, 1)],                  # duplicate value 1
                [("*", 1, 1, 1)]):                                 # duplicate
        with pytest.raises(W.ContractError):
            W.apply(s, W.make_plan(bad, "independent", "t"))
    big = Puzzle(id="b", starting_values=(5,), targets=(7,), value_limit=8)
    with pytest.raises(W.ContractError):
        W.apply(W.root_state(big), W.make_plan([("*", 5, 5, 25)], "stress", "t"))


def test_shape_rule():
    s = W.root_state(TINY)
    one = W.make_plan([("+", 1, 1, 2)], "independent", "t")
    assert not W.is_alternative_shape(one, s)
    assert W.is_alternative_shape(W.make_plan([("+", 1, 1, 2)], "baseline", "t"), s)
    s2 = W.apply(s, W.make_plan([("+", 1, 1, 2), ("+", 2, 1, 3)], "independent", "t"))
    assert W.is_alternative_shape(W.make_plan([("+", 2, 2, 4)], "terminal", "t"), s2)
    assert not W.is_alternative_shape(W.make_plan([("+", 1, 1, 2)] * 1 + [("+", 2, 1, 3), ("+", 3, 1, 4),
                                                  ("+", 4, 1, 5), ("+", 5, 1, 6), ("+", 6, 1, 7),
                                                  ("+", 7, 1, 8)], "joint", "t"), s)


def test_plan_id_order_free_but_writes_kept():
    a = None
    p1 = W.make_plan([("+", 1, 1, 2), ("+", 2, 1, 3)], "independent", "t")
    p2 = W.make_plan([("+", 1, 1, 2), ("+", 1, 2, 3)], "independent", "t")
    assert p1.plan_id == p2.plan_id and p1.writes != p2.writes and a is None


def test_content_key_is_the_wave4_formula():
    from santa.w4_teacher import content_key as tk
    s = W.root_state(TINY)
    assert s.content_key() == tk(s.values, s.remaining, s.limit, "relaxed_full")


def test_records():
    base = dict(state_key="s", content_key="c", plan_id="p", k=2, v_parent=None, v_successor=None,
                teacher="t", cpu=0.0, reason="r")
    with pytest.raises(W.ContractError):
        W.make_record("label", scope="rollout", proof_status="EXACT", regret_lo=0, regret_hi=0, **base)
    with pytest.raises(W.ContractError):
        W.make_record("label", scope="relaxed_full", proof_status="EXACT", regret_lo=0, regret_hi=1, **base)
    with pytest.raises(W.ContractError):
        W.make_record("label", scope="nowhere", proof_status="UNKNOWN", regret_lo=None, regret_hi=None, **base)
    r = W.make_record("label", scope="relaxed_group", proof_status="BOUNDED", regret_lo=0, regret_hi=2, **base)
    line = W.dumps(r)
    assert W.loads(line)["row_hash"] == r["row_hash"]
    with pytest.raises(W.ContractError):
        W.loads(line.replace('"BOUNDED"', '"EXACT"'))
    with pytest.raises(W.ContractError):
        W.make_record("decision", parent="x")


@needs_data
def test_stepwise_baseline_reproduces_incumbent_sha():
    p = _p38()
    inc = None
    for line in lzma.open(ROOT / "docs/plans/rank_exchange/rank_baseline_controls_v1.jsonl.xz", "rt"):
        r = json.loads(line)
        if r["puzzle"] == p.id and r["arm"] == "anchor" and r["rule"] == "k128":
            inc = r
    s = W.root_state(p)
    while not s.done:
        s = W.apply(s, W.builder_step(s))
    prog, rec = W.finish(p, s)
    assert rec["program_sha"] == inc["program_sha"] and rec["replayed_len"] == inc["physical"]
    again = W.state_from_record(s.record(), p)
    assert again.state_key == s.state_key


@needs_data
def test_completion_cache_matches_stepwise():
    p = _p38()
    comp = W.Completion()
    s = W.root_state(p)
    end = comp.complete(s)
    mid = W.apply(s, W.builder_step(s))
    assert comp.complete(mid).state_key == end.state_key


@needs_data
def test_end_to_end_loop_with_stubs():
    """student -> decision -> successor -> teacher -> rewind -> two replayed programs (forced = plumbing)."""
    p = _p38()
    gen, stu, caps = S.StubGenerator(), S.StubStudent(), {"menu_max": 8}
    states, recs = LP.run_episode(gen, stu, W.root_state(p), caps, episode="t0")
    assert states[-1].done and all(r["kind"] == "decision" for r in recs)
    pre = states[2]
    menu, i, succ, rec = LP.decide(gen, stu, pre, caps, episode="t0f", trajectory="stress",
                                   chooser="forced_stress", force_index=1)
    assert menu[1].kind != "baseline" and rec["chooser"] == "forced_stress"
    out = LP.correct(p, gen, stu, S.RolloutTeacher(p), pre, menu[1], caps, episode="t0c", baseline_len=36)
    assert out["rewound_to"] == pre.state_key
    assert {l["state_key"] for l in out["labels_succ"]} == {succ.state_key}      # fresh labels at the actual successor
    assert all(l["proof_status"] == "NOT_A_PROOF" for l in out["labels_pre"])
    progs = {r["trajectory"]: r for r in out["programs"]}
    assert set(progs) == {"student_branch", "teacher_branch"}
    assert all(r["replay_status"] == "check_program_ok" for r in progs.values())


def test_menu_must_contain_baseline():
    class Bad:
        name = "bad"

        def propose(self, state, caps):
            base = W.builder_step(state)
            alts = [W.make_plan(w, "independent", "bad") for w in ([("+", 1, 1, 2), ("+", 2, 1, 3)],
                                                                   [("+", 1, 1, 2), ("*", 2, 2, 4)])]
            return [a for a in alts if a.plan_id != base.plan_id][:1]

    with pytest.raises(W.ContractError):
        LP.checked_menu(Bad(), W.root_state(TINY), {"menu_max": 8})
