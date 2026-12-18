"""Reference stubs for the Wave 5 roles. They exist so the end-to-end loop runs before the workers deliver;
each worker replaces its stub and keeps tests/test_w5_loop.py green. Stubs make no research claims.

StubGenerator  baseline plan + the builder's own plans for the next-cheapest other targets (2..6 writes)
StubStudent    targets produced per committed write, baseline wins ties (no teacher calls)
RolloutTeacher builder completion after each plan, replayed with the common allocator: scope 'rollout',
               NOT_A_PROOF. Never a certificate.
"""
from __future__ import annotations

import time

from . import w5_contract as W


class StubGenerator:
    name = "stub_generator_v1"

    def __init__(self, n_alt: int = 3):
        self.n_alt = n_alt

    def propose(self, state: W.State, caps: dict) -> list[W.Plan]:
        base = W.builder_step(state)
        menu, seen = [base], {base.plan_id}
        pool, prices = W.builder_options(state)
        for c, t, steps in prices:
            if len(menu) > self.n_alt or steps is None or t in base.covers:
                continue
            d0, p0 = dict(pool.defs), dict(pool.pos)
            try:
                alt = W._materialise_plan(state, pool, t, steps, "independent", "stub.next_target")
            finally:
                pool.defs, pool.pos = d0, p0
            if alt.plan_id in seen:
                continue
            try:
                ok = W.is_alternative_shape(alt, state)
            except W.ContractError:
                ok = False
            if ok:
                menu.append(alt)
                seen.add(alt.plan_id)
        return menu


class StubStudent:
    name = "stub_student_v1"

    def scores(self, state: W.State, plans) -> list[float]:
        rem = set(state.remaining)
        out = []
        for p in plans:
            hit = sum(1 for w in p.writes if w[3] in rem)
            out.append(hit / len(p.writes) + (1e-6 if p.kind == "baseline" else 0.0))
        return out


class RolloutTeacher:
    name = "rollout_teacher_v1"

    def __init__(self, puzzle, completion: W.Completion | None = None):
        self.puzzle = puzzle
        self.completion = completion or W.Completion()

    def rollout_len(self, state: W.State) -> tuple[int, int]:
        end = self.completion.complete(state)
        _, rec = W.finish(self.puzzle, end)
        return len(end.prefix), rec["replayed_len"]

    def label(self, state: W.State, plans, caps: dict) -> list[dict]:
        t0 = time.process_time()
        vp, rp = self.rollout_len(state)
        rows = []
        for p in plans:
            t1 = time.process_time()
            succ = W.apply(state, p)
            vs, rs = self.rollout_len(succ)
            # rollout 'V' counts writes after the state; the plan's own writes are inside vs's prefix
            v_parent = vp - len(state.prefix)
            v_succ = vs - len(succ.prefix)
            reg = len(p.writes) + v_succ - v_parent
            rows.append(W.make_record("label", state_key=state.state_key, content_key=state.content_key(),
                                      plan_id=p.plan_id, k=len(p.writes), scope="rollout",
                                      proof_status="NOT_A_PROOF", regret_lo=reg, regret_hi=reg, v_parent=v_parent,
                                      v_successor=v_succ, teacher=self.name,
                                      cpu=round(time.process_time() - t1, 4),
                                      reason=f"builder K{self.completion.K} completion; replayed {rs} vs {rp}",
                                      replayed_parent=rp, replayed_successor=rs))
        _ = t0
        return rows
