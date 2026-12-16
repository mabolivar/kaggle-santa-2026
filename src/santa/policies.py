"""Registry of solving policies.

A policy is any function ``Puzzle -> Program``. To add one, write the function
(e.g. in a new module) and register it below; ``scripts/solve.py`` runs every
registered policy on every puzzle, verifies each program, and keeps the
shortest valid one.
"""
from __future__ import annotations

from typing import Callable

from .io import Program, Puzzle
from .backward_demand import solve_best as backward_demand
from .bd_mitm import solve as bd_mitm, SEARCH_CONFIGS
from .bd_dist import solve as bd_dist, BITS_BEAMS
from .cheapest_next import solve as cheapest_next
from .mitm_oracle import solve as mitm_oracle
from .mitm_fast import solve as mitm_fast
from .star_match import solve as star_match
from .grasp import det_lns
from .p3_backward_budget import solve as p3_backward_budget
from .pair_oracle import learned_v2
from .dagger import learned_dagger_vr128, detlns_dagger_vr128
from .p4_hub_share import solve as p4_hub_share
from .p5_pulse_order import solve as p5_pulse_order
from .p6_pulse_target import solve as p6_pulse_target
from .solver import solve as greedy_radix
from .virtual_registers import vr
from .split_beam import solve as split_beam, detlns as split_beam_detlns

Policy = Callable[[Puzzle], Program]

POLICIES: dict[str, Policy] = {
    "v1_greedy_radix": lambda p: greedy_radix(p, budget=1000, beam=3),
    "v2_cheapest_next": lambda p: cheapest_next(p, budget=1000, score_budget=300, beam=3),
    # v2 already runs in the portfolio, so P6 skips its own internal v2 comparison
    "p6_pulse_target": lambda p: p6_pulse_target(p, time_limit=3.0, node_budget=1000, max_c0=8,
                                                 compare_v2=False),
    "p3_backward_budget": lambda p: p3_backward_budget(p, K=4, time_limit=4.0, compare_v2=False),
    # target-order search; its incumbent starts from v2, so it is never worse than v2
    "p5_pulse_order": lambda p: p5_pulse_order(p, time_limit=8.0, table_K=3),
    # ~equal to P3 on practice; registered so it can be run on its own (--policies p4_hub_share)
    "p4_hub_share": lambda p: p4_hub_share(p, K=4, time_limit=4.0, compare_v2=False),
    # backward demand-set search (bidirectional_pulse_analysis.md idea 1)
    "bd_backward_demand": lambda p: backward_demand(p, time_limit=8.0),
    # v2 with a learned candidate-ranking cost model (user's pair-oracle idea; report/pair_oracle.md)
    "learned_v2": learned_v2,
    # meet-in-the-middle oracle over stored level sets (exactness_analysis.md experiment 1)
    "mitm_8s": lambda p: mitm_oracle(p, time_limit=8.0),       # F0-F2 only, ~4 s/puzzle
    "bd_search": lambda p: bd_mitm(p, configs=SEARCH_CONFIGS, time_limit=60.0),  # 13 backward-demand configs, ~1 s/puzzle
    "mitm_f3": lambda p: mitm_oracle(p, time_limit=150.0),     # with F3, ~37 s/puzzle, ~1.1 GB
    "mitm_fast": lambda p: mitm_fast(p, time_limit=30.0, rebuilds=2),  # numba F3 + 2 pool rebuilds, ~6.6 s/puzzle
    "star_match": lambda p: star_match(p, time_limit=8.0),  # forward/backward star + nearest-value residual, ~5 s/puzzle
    # plan with 128 virtual registers, squeeze into 48 (report/public_notebooks.md 4.2); if the 128 plan
    # does not fit exactly, retry at 96, else the shortest of the Belady squeeze and the policy's own program
    "learned_v2_vr128": vr(learned_v2, (128, 96)),                                                   # ~4 s/puzzle
    "v2_vr128": vr(lambda p: cheapest_next(p, budget=1000, score_budget=300, beam=3), (128, 96)),    # ~2 s/puzzle
    "p5_vr128": vr(lambda p: p5_pulse_order(p, time_limit=8.0, table_K=3), (128, 96)),               # ~8-16 s/puzzle
    # learned_v2 with 128 virtual registers, then value-set LNS for the rest of 30 s (grasp.py control (i))
    "detlns_learned_vr128": lambda p: det_lns(p, time_limit=30.0, vr=128, learned=True),
    # bd_search + 4 backward beams over demand sets, f = g + 0.5*H(D) with the distance oracle h and the bits
    # control as cost-to-go (report/distance_oracle.md): -2.9% vs bd_search on scored[::5]; ~10 s/puzzle,
    # stops starting beams after 15 s (use --timeout >= 30). Superset of bd_beam_bits: run one of the two.
    "bd_dist": lambda p: bd_dist(p),
    # same with the bits cost-to-go beams only (-2.3% vs bd_search on scored[::5]), ~1.5 s/puzzle
    "bd_beam_bits": lambda p: bd_dist(p, beams=BITS_BEAMS),
    # learned_v2 ranker retrained with DAgger on look-ahead rollout labels (report/dagger.md);
    # weights in dagger_weights.json ("selected"), 128 virtual registers, ~4 s/puzzle
    "learned_dagger_vr128": learned_dagger_vr128,
    "detlns_dagger_vr128": lambda p: detlns_dagger_vr128(p, time_limit=30.0),
    # same with pi7 (DAgger rounds 4-6, report/dagger.md section 7): held-out -4.3% raw, -3.2% +LNS vs pi4
    "learned_dagger2_vr128": lambda p: learned_dagger_vr128(p, name="pi7"),
    "detlns_dagger2_vr128": lambda p: detlns_dagger_vr128(p, time_limit=30.0, name="pi7"),
    # balanced-split constructor (gap_analysis.md lever 1, report/split_beam.md): BIG = A*B products of cheap
    # pool values finished by +- residual chains; 128-value pool (96 if the squeeze is not exact).
    # ~14 s/puzzle on >=30-bit puzzles, up to ~50 s: use --timeout >= 90 (det-LNS variants: construction + 30 s LNS,
    # --timeout >= 120). Best on >= 40-bit puzzles; scripts/run_split_beam.py runs it on the >= 30-bit subset.
    "split_beam": lambda p: split_beam(p),
    "detlns_split_beam": lambda p: split_beam_detlns(p, lns_time=30.0),
    # same with the learned cost-to-go h(r) (ridge, split_beam_ctg.json) in place of bits(r)/7, ~1.6x slower, neutral
    "split_beam_learned": lambda p: split_beam(p, ctg="learned"),
    "detlns_split_beam_learned": lambda p: split_beam_detlns(p, lns_time=30.0, ctg="learned"),
}
