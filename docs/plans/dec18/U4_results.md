# Dec 18 lane U4: larger cuts (k = 3, 4) on the nine J practice parents, final results

Lock santa-pr1-dec18-am-v1/U4. Branch dec18/u4-larger-cuts (base 945acc7). Directive: PR #1 comment 7829956939 (steps 1–4), with 7827972857, 7808483215, 7829934764, 7830270214 (core release) and 7830390450 (reporting requirements).
- Freeze commit `698150e`, made before any outcome on the nine parents; tests and fixtures ran on debug parents 0038/0058/0106 only.
- Step 1 commit `3acffa6`.
- Step 2 ran 04:38–05:18 UTC, one parent per core on cores 1, 2 and 3 (claimed via claim_core.py and released afterwards), single-threaded.
- All nine parents completed in frozen order. No reruns, no stops.
- Scope: practice development only. No scored or portfolio claim.

## Decision: not a primary 10% candidate. Retire this budgeted strategy and stop scaling.

| gate | required | observed |
|---|---|---|
| replayed net savings (repair arm) | ≥ 153 of 1528 (10%) | **0** (0.0%) |
| wins over matched LNS | ≥ 3 parents | **0** (0 wins / 5 ties / 4 losses) |
| advantage excluding the largest win | > 0 | **−9** (no win to exclude; total −9) |

Coverage is thin: 0 of 433 k = 3/4 cut attempts were resolved. The remaining cuts are **not** claimed infeasible.

## Per parent (300 process CPU-s per arm, identical start; LNS = value_lns.improve seed 2)

| parent | start | repair | LNS | adv (LNS−repair) | repair CPU | LNS CPU | queries k4/k3/low |
|---|---|---|---|---|---|---|---|
| 0075 | 173 | 173 | 173 | 0 | 300.0 | 297.9 | 14/13/13 |
| 0158 | 197 | 197 | 193 | −4 | 300.0 | 297.4 | 12/12/12 |
| 0111 | 151 | 151 | 151 | 0 | 300.0 | 299.2 | 14/14/13 |
| 0094 | 121 | 121 | 118 | −3 | 300.0 | 298.4 | 15/15/14 |
| 0046 | 251 | 251 | 250 | −1 | 300.0 | 299.6 | 11/11/10 |
| 0059 | 109 | 109 | 109 | 0 | 300.0 | 299.4 | 15/14/14 |
| 0007 | 78 | 78 | 78 | 0 | 300.0 | 299.3 | 15/15/14 |
| 0060 | 226 | 226 | 226 | 0 | 300.0 | 299.4 | 12/12/11 |
| 0012 | 222 | 222 | 221 | −1 | 300.0 | 299.3 | 12/12/12 |
| **total** | 1528 | 1528 | 1519 | **−9** | 2700.2 | 2690.0 | 120/118/113 |

**Savings and CPU per saved write**
- Retained repair savings: 0. CPU per saved write is undefined (2700 CPU-s for 0 writes).
- Matched LNS savings: 9 writes, 298.9 CPU-s per saved write.

**Saved programs**
- The 4 improved programs are all from the LNS arm, in `U4_programs.jsonl`. Each is replayed with check_program and has a full sha256 (0 mismatches).
- They are useful rows only, since they come from the control arm.

## Step 1 ceiling (fixed family 0 ≤ k ≤ 4, cap 12, |∪(N∖D)|, overlaps counted once)

Combined over the nine parents:
- All strata: 1102 of 1528 (72.1%).
- k3+k4 only: 904 (59.2%).

The gate passed, so step 2 ran. Per-parent values are in `U4_ceiling.json`. This is an optimistic bound only.

## Coverage and query counts (owner comment 7830390450, from existing logs)

**How instructions were traced**
- Original instruction IDs come from regenerating the frozen family on each frozen start program. This is deterministic and makes no oracle calls.
- Logged cut IDs were mapped to N∖D. All queries were on regeneration 1, because no repair was ever accepted. 0 were untraced and 0 were on later regenerations.

| parent | ceiling | attempted | resolved | attempted k3/4 | resolved k3/4 | queries | feasible | infeasible (refuted) | unknown | unknown at 10 s cap |
|---|---|---|---|---|---|---|---|---|---|---|
| 0075 | 126 | 61 | 27 | 58 | 0 | 40 | 0 | 13 | 27 | 26 |
| 0158 | 143 | 65 | 22 | 59 | 0 | 36 | 0 | 10 | 26 | 25 |
| 0111 | 105 | 46 | 20 | 40 | 0 | 41 | 0 | 13 | 28 | 27 |
| 0094 | 79 | 47 | 23 | 41 | 0 | 44 | 0 | 14 | 30 | 29 |
| 0046 | 198 | 68 | 9 | 59 | 0 | 32 | 0 | 4 | 28 | 27 |
| 0059 | 62 | 43 | 21 | 40 | 0 | 43 | 0 | 14 | 29 | 28 |
| 0007 | 41 | 30 | 20 | 27 | 0 | 44 | 0 | 14 | 30 | 29 |
| 0060 | 174 | 61 | 15 | 56 | 0 | 35 | 0 | 8 | 27 | 26 |
| 0012 | 174 | 63 | 22 | 53 | 0 | 36 | 0 | 10 | 26 | 25 |
| **total** | 1102 | 484 | 179 | 433 | **0** | 351 | **0** | 100 | 251 | 242 |

Column meanings:
- **Attempted / resolved:** removable original instructions touched by attempted cuts, and by conclusively decided cuts. "Conclusively decided" means a feasible witness was found or every budget 0..k was excluded.
- **Unknown not at the cap:** 9 unknowns ended below the 10 s cap because the arm's remaining budget cut them short, one per parent.

What the decisions show:
- **No feasible cuts.** 0 of 351 queries were feasible, in every stratum. All 100 refutations are k ≤ 2. There were 0 cache hits, because no state changed.
- **No k=3/4 cut was decided.** All 238 k=3/4 queries hit the cap with budgets 0..2 completely excluded (215 of them) or 0..1 (23). So none of these cuts has a replacement with at most 2 helpers. Budget 3 or 4 was never exhausted, so this is **not** a refutation at their k.
- **k=2 unknowns.** 13 k = 2 cuts ended unknown, with budget 0..1 excluded.

## Costs, safeguards and failures

**CPU and wall time**
- Process CPU for step 2 was 5390 CPU-s: 2700.2 repair and 2690.0 LNS. Total parent CPU was 5390.9.
- Each parent took about 600 s of wall time.
- Step 1 used 4.3 CPU-s on core 0 at idle priority. It finished before the coordinator asked for core 1 and was not rerun.
- Debug fixtures used about 126 CPU-s on core 0 at idle priority; those ledger lines carry debug parent IDs.

**Oracle and arm budgets**
- Query CPU by stratum: k4 1195.5 s, k3 1150.4 s, low 349.8 s.
- LNS ran with time_limit = 300 minus the warm-up (0.001–0.21 s; numba cache warm). LNS CPU vs wall was within 1% on every parent, so 0 flags were raised for CPU/wall or arm budget.

**Memory and cache**
- Aggregate peak RSS was 206 MiB per process, with 0 cache evictions and 0 memory pauses. MemAvailable stayed at or above about 15 GB.

**Failures and validity**
- Failures: 0 arm errors, 0 invalid cuts, 0 witness/cyclic/allocation/replay failures.
- No-op squeeze equals the start length on all nine parents (defs = length, exact fit), so there is no squeeze-only slack.

## Artifacts (docs/plans/dec18/)

- `U4_manifest.json`: the freeze, with commands, source sha256s, env, order, caps, cache key, acceptance and decision rules.
- `U4_sources.json`: starting programs (shortest J programs, tie-break smallest sha256), with full sha256 and replay.
- `U4_ceiling.json`: step 1 results.
- `U4_rows.jsonl`: per-parent rows with both arms, funnel, cache and no-op data.
- `U4_programs.jsonl`: the 4 improved programs, all from the LNS arm.
- `U4_events.jsonl`: every query, with stratum, k, status, CPU and exhausted depth.
- `U4_ledger.jsonl`: the CPU and event ledger; its first line is the lane start.
- `U4_report_tables.md`: output of `scripts/u4_report.py`.
- Runner and tests: `scripts/u4_larger_cuts.py` and `tests/test_u4_larger_cuts.py`. There are 26 tests including test_pulse_overlap, among them a k=3/4 brute-force reference and tight squaring chains.
- `scripts/u4_supervisor.sh`, the worker logs `U4_run_core{1,2,3}.log` and `U4_debug/`.
- `scripts/u4_report.py` was written after the freeze. It only implements the frozen definitions and the owner's coverage request.

## Next bottleneck

Each k=3/4 query has a 10 CPU-s cap. Within that cap, the exact relaxed helper search does not get past budget 2. On these LNS-polished programs it completes the ≤2-helper levels and finds no replacement, so it never reaches budget 3 or 4.

The boundary pools here include every kept value, roughly 100–250 values. Deciding k=3/4 on them would need a different search, for example a much smaller pool or a bounded/heuristic helper search, plus a new protocol and authorization. None is proposed here.

Meanwhile, continued LNS at the same CPU found 9 writes against 0.
