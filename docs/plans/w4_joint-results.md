# W4 J results: joint arithmetic construction and replayable repairs (`w4_joint`)

Branch `wave4/joint` (from `wave4/integration` 4f43fca), manifest hash `a15d13346d09a76e`, Python 3.13.18, single-thread env. Splits: `practice_train` (24) for every window and splice experiment; the 12 val incumbents and the 14 `c14_scored` programs only enter the J1 audit (descriptive). No GitHub posts, no defaults changed.

## Bottom line
- **Verified full-program gain over the practice incumbent exists, but it is tiny:** 8 strictly shorter whole programs (-1 each, `check_program`-verified before LNS) on 6 train parents; sequentially applied edits give -7 in total over 4,271 writes (0.16%). Nothing on v19b was spliced; no gain over v19b is demonstrated.
- **L release gate (strict pre-LNS gain and not longer after matched 10 s LNS, seeds 0-2 mean) is met by 4 parents**: practice_0012, 0048, 0091, 0120 (details below). It fails on 0106 and 0007.
- **Bottleneck: insufficient savings** (and coverage). Full target needs 15,195 (10.0% of v19b); the best observed rate is ~0.16% pre-LNS, and the J1 ceiling for pure repeat removal is 0.
- Recommendation: **redesign / stop the window-repair line as a route to 136,746**. Continue only as a cheap teacher for L (the exact oracle is the useful part).

## J1 opportunity audit (`audit_rows.jsonl`, `audit_summary.json`)
Practice incumbents (anchor K=128 + squeeze) rebuilt for all 36 practice puzzles; **all 36 reproduce the R1 `program_sha`** of `rank_baseline_controls_v1.jsonl.xz`. The 14 `c14_scored` v19b rows were read only via `w4_contract.read_v19b_rows`.

| set | programs | writes | distinct computed non-start values | removable-repeats ceiling |
|---|---|---|---|---|
| practice_train | 24 | 4,271 | 4,271 | **0** |
| practice_val_once | 12 | 2,179 | 2,157 | 22 (all in practice_0113, the only non-exact-fit program) |
| c14_scored (v19b) | 14 | 2,331 | 2,331 | **0** |

The ceiling is an upper bound on savings from deleting recomputations while keeping every distinct value, not a bound for another DAG. It is zero: all savings must come from different DAGs. Length bands (writes / programs): train 0-99: 129/2, 100-149: 963/7, 150-199: 1,053/6, 200-249: 1,559/7, 250+: 567/2; c14: 161/3, 267/2, 708/4, 692/3, 503/2. By target count (bin 5): 30-34 targets hold 3,045 of 4,271 train writes. Unread non-target writes: 0.
Scenario arithmetic (no projection from c14): saving 15,195 = 10.0% of 151,941. 500 affected puzzles need 30.39 each, 250 need 60.78; a baseline cost share f needs a within-group reduction of 10%/f (f=1: 10%, 0.75: 13.3%, 0.5: 20%, 0.25: 40%).

## Frozen windows and identity splice
Window rule (committed before any outcome, `b5699b0`): per parent the suffix (last 10 writes) and the first 10-write region with start index >= floor(len/3), not overlapping the suffix, each needing >= 2 demands (targets or values read by the untouched suffix). 47 windows on 24 parents; **practice_0028 has no eligible suffix window** (region only). Known beforehand: the incumbents and the audit. Identity splice (window rebuilt from its own definitions, whole-puzzle `schedule_squeeze`): **47/47 identical program sha**, virtual union == window writes. A window is repaired at DAG level (values and definitions), entry operands = entry registers with a future read plus starts; the allocator and `check_program` run on the whole puzzle.

## Interface release (v1, already announced)
`docs/plans/w4_exchange/w4_joint/`: `states_v1.jsonl` (646 `w4.state.v1`, scope `fixed_window`, 47 frozen + 599 exploratory windows, train only), `candidates_v1.jsonl` (wrapper `w4_joint.candidates.v1`: baseline first write plus ready first writes of B/I/J/T/pool plans as `w4.action.v1`, source slots, plan ids, candidate-set hash), `SHA256SUMS`. Candidate operands are required to sit in entry registers (551 relaxed-ready writes needing a dead start were excluded).

## J2/J3 pool, arms and cross-check
Pool: direct a op b; one-helper q*b+-r / h+-d shapes (reverse enumeration, ordered operands, exact division, limit at every intermediate); two-helper chains; two independent helpers; v2 adds the **diamond** `t = (z op g) op g` (helper g used twice). Cap 8 per demand including the original, 2 slots for shared-helper alternatives; discard counts are logged per demand. Arms on the same pool: B original, I cheapest per demand then merge (falls back to original on conflict), J branch-and-bound tuple with cycle/incompatibility checks, T. **B&B equals plain Cartesian on all 1,229 windows** (full product when <= 300k tuples, top-3-pool otherwise: 4 frozen windows).
Pool v2 was added after the pool-v1 scan showed J missing the 0012 window (disclosed; v1 files kept as `*_poolv1.jsonl`; v1 found 2 of 4 T-feasible windows of the first tiling).

T arm = `helper_pulse.decide(Query(starts=entry values, free=goals=demands), k=h_orig-1)`: certified relaxed (`relaxed_full`, unlimited registers) answer to "is any DAG with strictly fewer writes available"; 2 s on frozen windows, 0.6 s on scans. The uncapped-pool B&B T on the 47 frozen windows (<=3-write recipes, 42 complete) also found 0.

## Results by window set (virtual = union of writes)
| set | windows | B | J strictly < B | I < B | exact T: feasible / infeasible (certified) / unknown |
|---|---|---|---|---|---|
| frozen (suffix + region) | 47 | 470 | 0 | 0 | 0 / 15 / 32 (23 suffix windows have 8 helpers: intractable in 2 s) |
| scan, size 6, offset 0 (exploratory) | 599 eligible of 653 | 3,594 | 3 | 2 | 4 / 529 / 66 (54 ineligible) |
| scan3, size 6, offset 3 (exploratory) | 583 eligible of 644 | 3,498 | 4 | 2 | 4 / 511 / 68 (61 ineligible) |

The scan tilings were **not frozen before outcomes** (chosen after the frozen list found nothing; the tiling rule itself was fixed before the first scan ran, offset 3 was added after seeing offset 0). J finds **7 of the 8 T-feasible windows**; the miss is 0048@84 (the saving needs a 4-write recipe, outside the <=3-write pool: a missing-decomposition case). I finds 4 of 8 (0012@48, 0106, 0007@63/@69 per the physical table), J > I in joint cases such as 0091@30 where I falls back to B because the cheapest per-demand recipes use incompatible helpers. 1 window had I worse than B.

## Physical splice, per parent (`phys_trials.jsonl`, `sequential.jsonl`, `lns_matched.jsonl`)
All programs: common allocator `schedule_squeeze` on the whole puzzle, `check_program` verified, exact fit, no rebuilds, peak not binding (`used: squeeze`). Verified before LNS (control = untouched incumbent, length in brackets):

| parent | window | arm(s) that find it | before -> after |
|---|---|---|---|
| practice_0012 | 48-54, 45-51 | T, J, I | 234 -> 233 |
| practice_0048 | 84-90 | T only (J misses) | 117 -> 116 |
| practice_0091 | 30-36 | T, J (I falls back) | 203 -> 202 |
| practice_0106 | 42-48 | T, J, I | 155 -> 154 |
| practice_0007 | 63-69, 69-75 | T, J, I | 93 -> 92; two sequential refreshed edits 93 -> 91 |
| practice_0120 | 135-141 | T, J | 144 -> 143 |

Edits are applied sequentially with a refreshed snapshot (window re-located by value set, decision re-run, splice accepted only if the verified whole length is shorter); overlapping windows (0012@45 vs @48) are alternatives, never added.
Matched 10 s `value_lns.improve`, seeds 0/1/2 (lengths per seed; mean), control vs arm from the same lane:

| parent | control | T arm | J arm | gate |
|---|---|---|---|---|
| 0012 | 234,227,228 (229.67) | 229,228,229 (228.67) | same program as T | **pass** (-1.0) |
| 0048 | 97,99,95 (97.00) | 94,97,98 (96.33) | not found | **pass** (-0.67) |
| 0091 | 203,194,193 (196.67) | 194,194,191 (193.00) | 195,195,195 (195.00) | **pass** (T -3.67, J -1.67) |
| 0120 | 134,134,132 (133.33) | 132,130,132 (131.33) | 132,133,131 (132.00); seq 132.67 | **pass** (T -2.0, J -1.33) |
| 0106 | 148,147,147 (147.33) | 148,148,148 (148.00) | 149,149,147 (148.33) | fail (+0.67, +1.0) |
| 0007 | 82,80,79 (80.33) | 81,80,81 (80.67) | seq 81,80,82 (81.00) | fail (+0.33, +0.67) |

Caveat: LNS seed noise (up to +-5 on 0012/0091) is far larger than the 1-write edit; the gate pass is a weak, partly noise-level statement, not evidence of a gain. Programs (pre-LNS verified, 30 rows, base/new sha): `programs_verified_preLNS.jsonl.xz`. The 4 gate parents with their saved program: 0012, 0048, 0091, 0120 (arms T and J0 as listed there). LNS-after programs were kept only in the helper dir (lengths and shas in `lns_matched.jsonl`). The gate evidence is from exact-T and J windows of the exploratory tilings; the J arm alone satisfies it on 0012, 0091 and 0120.

## One complete trace and one obstruction
Trace (practice_0012, window 48-54, entry 36 values; demands 49071111547, 2335, 1158160). Original: 8=1+7; **785137784880 = X+X** (X=392568892440); 49071111555 = 785137784880/16; 49071111547 = 49071111555-8; 2335 = 31+2304; 1158160 = 496*2335 (6 writes). Joint recipe (J tuple (1,0,0), cost 5): 8=1+7, 2335, 1158160, **49071111555 = X/8**, 49071111547 = 49071111555-8: the diamond shape shares helper 8 as divisor and subtrahend, and drops the doubling. Physical: original instructions at 49-50 `+ r36 r36 -> r37; / r37 r1 -> r37` become `/ r36 r16 -> r37`; whole program 234 -> 233, exact fit, `check_program` ok, sha `123a3a27...`. After 10 s LNS: 229,228,229 versus 234,227,228 for the control.
Minimal obstruction (practice_0048, window 84-90): the exact T witness shares helper 13009=13010-1 between two demands and builds 11524779 as 13027 + 11511752 with 13027 = 18+13009, a **4-write** recipe for one demand. The pool is limited to <=3 writes per recipe, so J reports 6 (= B) while T reports 5.

## Coverage limits and unknowns
- Frozen windows: 0/47 have a virtual gain in the pool; T proves infeasible on 15, unknown on 32 (suffix windows: lower bound 3-4 helpers vs 8 used).
- Only size-6 windows, two tilings, entry set = live registers + starts (relaxed: a dead start may be re-held), 2/0.6 s oracle caps (134 + 66 unknowns left unexplored), no 8-10 write regions beyond the frozen list, no joint multi-window moves, no val and no c14 splice.
- Yield is ~1% of eligible windows (8 of 1,182 eligible-decided), roughly 1 write per 4,271 on practice after sequential application (7 writes / 4,271 = 0.16%); this is a measured train rate, not a forecast.
- Savings still required for 136,746: **15,195 instructions** (10.0%). Demonstrated by J here: 7 on practice train, 0 on v19b. At the measured rate, a 0.16% reduction of v19b would be ~250, about 1.6% of the requirement; extrapolation is untested.
- Overlap with other workers: T's labels are the same exact oracle; no overlap measured here. Costs: all online (no offline fit).

## CPU ledger (`cpu_ledger.jsonl`; hard cap 1,800, 15% = 270 reserved)
Rebuild of the 36 incumbents 290.2 (includes the 0.1 s warm-up on practice_0038); enumerate runs 128.6 (frozen v1 + v2, scan, scan3, pool B&B, Cartesian cross-checks); **killed run 130 (estimate; slow first diamond implementation, no ledger row written)**; T oracle 66.9 + 55.8 + 57.0 = 179.7; export 29.5; identity/phys/seq/audit/windows ~1.5; matched LNS 512.7 (6 parents x arms x 3 seeds x 10 s, two lanes via `flock`/`taskset -c 2/3`). Ledger total 1,272.3 plus ~40 unledgered (diagnostic scripts, tests) = **about 1,310 CPU-s**; verification (`check_program` on every spliced program, identity, sequential) is inside these numbers and the remaining headroom is ~490.

## Commands
```
export OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src
python3 scripts/w4_joint.py rebuild <ids>   # incumbents (taskset -c 0-1)
python3 scripts/w4_joint.py audit | windows | identity
python3 scripts/w4_joint.py enumerate --source frozen|scan|scan3 --no-T
python3 scripts/w4_joint.py tref --source frozen|scan|scan3 --sec 2|0.6 --size 6
python3 scripts/w4_joint.py export | phys | seq
flock -n /home/user/wt3/bench2.lock taskset -c 2 python3 scripts/w4_joint.py lns practice_0012 practice_0048
python3 -m pytest tests/test_w4_joint.py   # 9 tests
```
Tests cover shared-helper savings vs independent selection, cycles, incompatible definitions, B&B = Cartesian on random pools, interrupted enumeration, repeated values/last uses, the overwrite fixture, identity splice fixed point, illegal/missing-demand splices and ready-write filtering. Not separately tested: lost transient targets and overlapping repairs beyond the sequential driver.
