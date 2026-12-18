"""Coordinator-owned end-to-end loop: student -> decision -> successor -> expert correction -> rewind.

run_episode  roll the student from the root with fresh menus at every actual state (never a cached incumbent
             window). Every decision is recorded with its full menu.
correct      at a recorded student decision: query the teacher at the pre-decision state and at the actual
             successor (fresh menu there), rewind to the pre-decision state (the parent object), execute the
             teacher's choice, and complete both branches with the same continuation policy.
Both branches are finished with the common allocator and replayed with check_program.
"""
from __future__ import annotations

import time

from . import w5_contract as W


def checked_menu(gen, state: W.State, caps: dict) -> list[W.Plan]:
    menu = gen.propose(state, caps)
    if not menu:
        raise W.ContractError(f"{gen.name}: empty menu at {state.state_key[:12]}")
    base = W.builder_step(state)
    if base.plan_id not in {p.plan_id for p in menu}:
        raise W.ContractError(f"{gen.name}: menu lacks the builder baseline at {state.state_key[:12]}")
    cap = caps.get("menu_max", 8)
    if len(menu) > cap:
        raise W.ContractError(f"{gen.name}: menu of {len(menu)} > cap {cap}")
    for p in menu:
        W.check_plan(state, p)
        if not W.is_alternative_shape(p, state):
            raise W.ContractError(f"{gen.name}: plan {p.plan_id} has an illegal shape ({p.kind}, {len(p.writes)})")
    return menu


def decide(gen, student, state: W.State, caps: dict, *, episode: str, trajectory: str, chooser: str = "student",
           force_index: int | None = None):
    t0 = time.process_time()
    menu = checked_menu(gen, state, caps)
    if force_index is not None:
        i = force_index
    elif chooser == "baseline":
        i = next(k for k, p in enumerate(menu) if p.kind == "baseline")
    else:
        sc = student.scores(state, menu)
        if len(sc) != len(menu):
            raise W.ContractError("student returned the wrong number of scores")
        i = max(range(len(menu)), key=lambda k: (sc[k], -k))
    succ = W.apply(state, menu[i])
    rec = W.make_record("decision", parent=state.parent, episode=episode, trajectory=trajectory,
                        state_key=state.state_key, content_key=state.content_key(), step=state.step,
                        menu=[p.record() for p in menu], chosen=menu[i].plan_id, chooser=chooser,
                        successor_key=succ.state_key, generator=gen.name,
                        student=getattr(student, "name", None), cpu=round(time.process_time() - t0, 4))
    return menu, i, succ, rec


def run_episode(gen, student, root: W.State, caps: dict, *, episode: str, trajectory: str = "student",
                chooser: str = "student", max_steps: int = 10_000):
    states, recs, s = [root], [], root
    while not s.done:
        if len(recs) >= max_steps:
            raise W.ContractError("episode exceeded max_steps")
        _, _, s, rec = decide(gen, student, s, caps, episode=episode, trajectory=trajectory, chooser=chooser)
        states.append(s)
        recs.append(rec)
    return states, recs


def program_record(puzzle, state: W.State, trajectory: str, baseline_len: int) -> tuple[list, dict]:
    prog, info = W.finish(puzzle, state)
    rec = W.make_record("program", parent=state.parent, trajectory=trajectory, state_key=state.state_key,
                        committed_writes=info["committed_writes"], replayed_len=info["replayed_len"],
                        program_sha=info["program_sha"], baseline_len=baseline_len, replay_status="check_program_ok",
                        alloc_used=info["alloc_used"])
    return prog, rec


def correct(puzzle, gen, student, teacher, pre: W.State, chosen: W.Plan, caps: dict, *, episode: str,
            continuation: str = "student", baseline_len: int):
    """Teacher at the pre-decision state and at the actual successor; rewind to ``pre`` and execute the
    teacher's choice; complete both branches with the same continuation chooser."""
    out = {"labels_pre": [], "labels_succ": [], "decisions": [], "programs": []}
    menu_pre = checked_menu(gen, pre, caps)
    lab_pre = teacher.label(pre, menu_pre, caps)
    out["labels_pre"] = lab_pre
    succ = W.apply(pre, chosen)
    if not succ.done:                                   # fresh menu at the student's actual successor
        menu_succ = checked_menu(gen, succ, caps)
        out["labels_succ"] = teacher.label(succ, menu_succ, caps)
        out["menu_succ"] = [p.record() for p in menu_succ]
    best = min(range(len(menu_pre)), key=lambda k: (lab_pre[k]["regret_hi"] if lab_pre[k]["regret_hi"] is not None
                                                    else 1 << 30, menu_pre[k].kind != "baseline", k))
    expert = menu_pre[best]
    branches = {"student_branch": succ, "teacher_branch": W.apply(pre, expert)}
    ends = {}
    for name, s in branches.items():
        states, recs = run_episode(gen, student, s, caps, episode=episode, trajectory=name, chooser=continuation)
        out["decisions"] += recs
        ends[name] = states[-1]
        prog, prec = program_record(puzzle, states[-1], name, baseline_len)
        out["programs"].append(prec)
        out.setdefault("program_lists", {})[name] = [list(i) for i in prog]
    out.update(expert=expert.plan_id, student_choice=chosen.plan_id, menu_pre=[p.record() for p in menu_pre],
               rewound_to=pre.state_key)
    return out
