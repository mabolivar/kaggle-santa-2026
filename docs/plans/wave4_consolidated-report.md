# Wave 4 consolidated report: exact teacher (T), joint construction (J), DAgger and ranking (L)

Date: 2026-12-17. Integration branch: `wave4/integration`.
- Base: `pilot3/integration` @ 2040f59.
- Plans: docs commit 6f7a806, copied to `docs/plans/wave4/`.
- Frozen manifest: `docs/plans/w4_manifest.json` (hash a15d13346d09a76e), committed before any worker ran.
- Shared contract: `src/santa/w4_contract.py` (v1).

## Goal and baseline
- Owner goal: a fully replayed portfolio of at most **136,746**, against the frozen v19b at **151,941** (sha256 1165276f…8a41). This is a saving of at least **15,195** (10.0%).
- v19b was read only through `w4_contract.read_v19b_rows`, with sha checking. Only the c14 rows were read, by J's audit; the coordinator also decompressed the whole file once, which is disclosed.
- The owner question on reading dev30/dev80 v19b rows got no answer, so the c14-only default applied.
- Nothing was spliced into v19b. There were no submissions, no default changes, no reserved or fresh IDs, and none of the 40 exposed IDs was used.

## Protocol (frozen before results)
- Splits: practice_train (24 parents), practice_val_once (12), c14 (descriptive or audit only). Seeds 0–2.
- Common allocator: `rank_schedule.schedule_squeeze`. A program counts only if a full `check_program` replay accepts it.
- Matched LNS: `value_lns.improve`, 10 s, seeds 0–2, compared on the seed mean.
- **L release gate:** at least one practice_train intervention must give a verified full program strictly shorter than its untouched control before LNS, and must not be longer after matched LNS.
- Budgets: T, J and L 1,800 CPU-s each; integration 1,200.
- Starting protocol post: issuecomment-7823552713.

## Decision table
Comparison basis: each parent's own untouched practice incumbent (R1 anchor K=128 + squeeze), under the same allocator. v18 is not used.

| Row | Status | Evidence ([C] = re-derived by the coordinator from committed rows; [W] = worker-reported) | Savings vs own control | Decision |
|---|---|---|---|---|
| Baseline (practice incumbents) | run | [W] All 36 reproduce their R1 program_sha. [W] J1 removable-repeat ceiling = 0 on train (4,271 writes) and on c14 v19b (2,331 writes) | 0 (by definition) | — |
| Direct teacher T (exact window correction) | run | [C] 4 corrections, each a check_program-verified program with an EXACT fixed-window certificate [W]: 0012, 0048, 0091, 0106 (each −1 before LNS). [C] **Matched LNS was not run on T's own programs.** Their shas differ from every program J ran through LNS; J's LNS rows labelled "T" are J's in-branch helper_pulse reference. [W] Own unbiased scan: 0 of 137 resolved windows; incumbent first write is a minimiser in 136 of 141 | −1 on 4 parents before LNS only; **hit rate not estimable** (all 4 at J's coordinates) | **Redesign.** Keep as a label and witness source |
| Independent repair I (cheapest per demand, then merge) | run | [W] 4 of 8 improvable windows | subset of J | **Stop**: dominated by J |
| Joint repair J (joint tuple selection) | run | [W] 7 of 8 improvable windows; frozen 47 windows: 0; branch-and-bound = Cartesian on 1,229 windows. [C] 30 pre-LNS programs and 51 post-LNS programs pass check_program (`w4_integration-data/j_lns_programs.tar.xz`) | **Pre-LNS:** −7 of 4,271 train writes (0.16%), summed over 0007 (−2 sequential), 0012, 0048, 0091, 0106, 0120. This includes 0048, which only J's reference arm finds, and 0106 and 0007, which are not shorter after LNS. **After matched LNS (seed mean):** J0 is not longer than control on 0091 and 0120 only. v19b: 0 | **Mechanism works; goal fails. Redesign or stop window repair as a route to the target** |
| Joint vs independent | run | [W] Joint finds 3 windows independent misses; independent finds none that joint misses | +3 windows for joint | Joint dominates |
| L release gate | **passed (weak)** | [C] 0120 J0: 144→143; LNS 132/133/131 vs control 134/134/132 | — | Released L |
| Static (S) vs DAgger (D) vs regret (R): synthetic and T fixtures | run | All arms and H optimal on every heldout parent (17 synthetic; 63/63 on T fixtures); T relaxed regret binary | null | Fixtures saturated; uninformative |
| S vs D vs R on practice_train | **gated, unrun: coverage** (second blocker: insufficient savings) | No stepwise pool or labels for visited successor states. Probe: 226 of 646 windows labelled, 1 strictly better write | — | **Stop** unless a stepwise pool generator exists |
| Combined (T+J+L portfolio) | not run | [W] All sources hit the same windows: T's corrections sit at J's coordinates, and L's probe uses J's windows | No independent addition | — |
| Banked c14 strict wins (stored LNS outputs, before this wave) | banked, not replayed in a portfolio | 6 IDs verified by check_program (`artifacts/w4_banked/`) | −20 on v19b by arithmetic (151,921) | Keep banked; this is not a Wave 4 result |

## The gate and its caveats
The frozen rule passed on the 0120 J0 joint repair, and L was released. The pass is weak:
- LNS seed noise reaches ±7, which is much more than a 1-write edit.
- The winning windows came from two exploratory size-6 tilings. The offset-3 tiling was chosen after seeing the first. J's frozen 47 windows gave 0. The gate wording does not require frozen windows.
- Pool v2 (the diamond recipe) was added after v1 missed 0012. The v1 rows are kept.
- On 0012 and 0091, control seed 0 returned its start unchanged, with about 11.8 CPU-s instead of about 10.0. A cold start is possible but not established: 0120's control seed 0 was also first in its own process and behaved normally (144→134, 9.95 CPU-s).
- Robustness check on seeds 1–2 only [C]: 0120 J0 passes (132.0 against 133.0), 0120 T-ref passes (131.0 against 133.0), and 0091 T-ref passes (192.5 against 193.5). 0091 J0 (195.0 against 193.5), 0012 (228.5 against 227.5) and 0048 (97.5 against 97.0) fail. The gate verdict does not change.

## Traces
- **Complete corrected trace (T).** practice_0188 at s=200 (suffix window k=3).
  - An injected spurious write makes the program 204 writes.
  - The rewind certifies regret 1 (Q=4, V=3), and the rebuilt program is 203, sha-identical to control (`d04727ea…74f1f4`).
  - The same recovery works on 0052, 0058, 0023 and 0135. This is recovery to control, not a gain.
- **Failure trace (J/T).** practice_0106.
  - The window repair verifies at 155→154 before LNS.
  - After matched LNS it is longer than control on the seed mean: J0 149/149/147 vs 148/147/147, so +1.00. The local gain does not survive global improvement.
- **More failures, kept:**
  - 20 BOUNDED or unresolved extension windows (h=4–5).
  - Mistake injection was impossible at two 0188 snapshots because there was no dead register.
  - L's join key originally matched 0 of 200 of T's keys. It was fixed before training and now matches 200 of 200.

## Scope of proofs
- T and J certificates: fixed window, relaxed over entry-register values only, h ≤ 3 (h = 4–5 in T's labelled extension run).
- T fixtures: relaxed_full and physical (R=2, R=3) on tiny parents only.
- Every physical claim rests on whole-program `check_program` replay. No claim of global optimality is made.

## Costs (CPU-s, process time)
| Worker | Ledger | Notes |
|---|---|---|
| T | 493.6 | of 1,800 |
| J | 1,272.3 | of 1,800. Includes an estimated 130 for a killed run. About 40 of diagnostics and tests are unledgered |
| L | about 330 | of 1,800. About 1,470 unspent because no frozen-plan experiment was runnable |
| Integration (coordinator) | about 520 (estimate) | of 1,200. Full test-suite runs, venv tests, verification replays. No LNS by the coordinator. Ledger: `w4_integration-data/ledger.json` |

## Savings still required
**15,195** to reach 136,746. Wave 4 verified **0** on v19b; the 6 banked c14 wins (−20) predate it. On practice_train, measured repair gains are 7 of 4,271 writes before LNS, and fewer after LNS (see the J row). Nothing is projected from c14 or practice.

practice_val_once and the c14 finalist checks were **not consumed**, because no arm produced a predeclared finalist.

## Bottleneck
- **Insufficient savings** per window, then **coverage**.
- The incumbent is locally near-optimal at window size ≤ 6:
  - its first write is a certified minimiser in 136 of 141 windows;
  - the frozen windows give 0 savings;
  - L's probe finds 1 strictly better first write in 226 windows.
- The fixed-DAG ceiling is 0 (J1). The 10% has to come from globally different DAGs, not from local repair or rescheduling.
- Exactness is a secondary limit: h ≥ 4 windows over about 45 values mostly stay unresolved within 8 s.

## Mechanism vs goal
- **Mechanism.** T's exact teacher works: it is audited with 0 discrepancies. J's joint repair works and dominates independent repair. L's join and pipeline work on fixtures.
- **Goal.** Nothing in this wave approaches it. On the pre-LNS practice_train rate, the window-repair family is about 50 times short: about 15 writes per puzzle are needed, against about 0.3 measured. This is a measured train rate, not a projection.

## Next discriminating experiment (not run; the wave stops here)
Measure whether the 10% is available at all.
- Pick a few of the smallest practice_train parents.
- Compute a certified whole-puzzle lower bound, or an exact optimum, in relaxed_full scope.
- Compare it with the incumbent length.

How to read the outcome:
- If the incumbent is within 10% of the bound, the goal is out of reach for any method on those puzzles. Stop pursuing it there.
- If the gap is large, it shows how far a global DAG search would have to go, and it would justify a whole-DAG redesign instead of window repair.

This tells "the goal is unreachable" apart from "our mechanisms are too local", which no Wave 4 row can do.

## Branches
| Branch | Head | Report |
|---|---|---|
| `wave4/teacher` | 60161d8 | `docs/plans/w4_teacher-results.md` |
| `wave4/joint` | 6fa2828 | `docs/plans/w4_joint-results.md` |
| `wave4/learning` | 5b8c167 | `docs/plans/w4_rank-results.md` |
| `wave4/integration` | merges of the three above | this file |

Suites on integration (after the L merge): 323 passed and 4 skipped under the system Python; 39 passed for the DAgger and w4_rank tests in the venv.

PR posts: T issuecomment-7824301307, J issuecomment-7824176437, L issuecomment-7824356703.
