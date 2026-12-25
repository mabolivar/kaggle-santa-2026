# CG-2: dual-priced column generation on practice_0030

The user directed this run on 2026-12-19 at about 22:48 UTC. Stage B was stopped at that point, and this run replaced it. Development only. The run read the control (113) and nothing else: no reference program, recipes, rankings or hints.

## Model (`src/santa/cg2_colgen.py`, commit bb13609)

### Restricted master LP (HiGHS)

- Objective: min Σ y_v.
- Cover rows: Σ_{r→v} z_r ≥ y_v, with dual μ_v.
- Link rows: z_r ≤ y_x for each non-start operand x of recipe r.
- Lazy ground-flow cuts: for each strongly connected set U of the LP support and each u in U, Σ z_r ≥ y_u, summed over the recipes that enter U from outside. These carry duals ρ.
- Targets are fixed: y_t = 1.

### Pricing: hub bundles

A bundle is a hub h, one recipe that produces h from support values, and the consumer recipes c = h∘x. Two kinds of consumer are excluded:
- consumers that are operands or ancestors of the hub's own recipe (no circular inverses);
- consumers already in the master.

The reduced cost is:

rc = [y_h = 0] − Σ_c μ_c − Σ ρ (over the cuts that c enters)

Newly created link rows are priced at zero, which makes the estimate optimistic. Each round adds at most 25 bundles with rc < 0.

### Integer recovery

- Every 4 rounds, plus once at the end: CP-SAT master `cg2_owner.solve_master` over the whole pool, hinted, 1 worker.
- Then `realise` into 48 registers and replay with `check_program`.

## Run (`scripts/cg2_colgen_run.py`, 1 core, cap 1,100 CPU-s, 23:02:48–23:21:04 UTC)

| round | LP | cuts | pool | negative bundles | integer (model / bound) | physical |
|---|---|---|---|---|---|---|
| 1 | 113.0 | 0 | 193 | 246 | | |
| 4 | 96.9 | 1,342 | 390 | 108 | 113 / 113 OPTIMAL | 113 |
| 8 | 85.5 | 5,148 | 631 | 116 | 113 / 113 OPTIMAL | 113 |
| 14 | 77.9 | 16,111 | 929 | 76 | | |
| 19 | 76.7 | 26,177 | 1,074 | 1 | | |
| final | 76.7 | 27,835 | 1,074 | | 113 / 87 FEASIBLE (90 s) | 113 |

- Result: best physical program 113, the same as the control. Nothing at ≤ 112 was found, so no output hash exists.
- CPU: 1,090.4 s. The 290 CPU-s of development smoke runs come on top of that.
- Control hash: `bf845ebf…` (SHA-256 of the JSON dump), the same blob as `d69261b2…` (SHA-256 of the file). Log hash: `b7480047…` (stage_CG.jsonl).
- Shutdown: no CG-2 process remains.

## Findings

1. **The duals do the steering.** The LP fell from 113 to 76.7. By round 19 only one bundle still priced negative (rc −0.32), so pricing within this generator was nearly converged.
2. **The integer optimum over the priced pools is 113.** CP-SAT proved it OPTIMAL on the pools of 390 and 631 recipes. On the final pool of 1,074 recipes it stopped at 113 with a bound of 87 after 90 s. That pool is not proved to lack a 112 solution.
3. **The gap is in the relaxation.** The LP reaches about 77 by sharing hubs fractionally and by using fractional cycles. The ground cuts never converged inside a round: about 2,000 new cuts per round at the end, and each round cost about 60 CPU-s. So the duals priced columns that help the fractional LP, not the integer problem.
4. **Next lever (not run; needs approval):** strengthen the master, not the column count. Options:
   - integer levels in the LP (MTZ ordering);
   - cut convergence plus aggregated subtour cuts;
   - branch-and-price, where pricing runs inside the integer search.

No optimality claim is made: neither 113 nor 112 is proved optimal for practice_0030.
