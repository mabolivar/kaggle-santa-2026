## Branch map

| Branch | Head | Holds |
|---|---|---|
| `docs/pulse-helper-enumeration` (this PR) | `4fd1c3c` | Plans, M1–M12 Pulse code and tests, progress log |
| `pulse/u1-families` … `pulse/u5-join-audit` | `fbbf774`, `4a37eac`, `294a5a9`, `9f41958`, `482f325` | Parallel-wave units (opt-in) |
| `pulse/u6-integration` | `51efb41` | Merge of U1–U5 + U6, consolidated report, **151,941 merge artifact** |
| `pulse/u7-sb-alternatives` | `27d340a` | U7 = **solver base of the R wave** |
| `rank/r0-manifest` | `4b05082` | R0 manifest, shared contract, state pass |
| `rank/r1-baseline` … `rank/r6-fit` | see below | R-wave workers |

R-wave status: R6 phase 1 is done. R1–R5 pilots are running. Results will be posted per unit.

### Ranking wave, final heads

| Branch | Head |
|---|---|
| `rank/r0-manifest` | `728732a` |
| `rank/r1-baseline` | `05fd087` |
| `rank/r2-bounds` | `7dc2bd3` |
| `rank/r3-plans` | `241f6d4` |
| `rank/r4-groups` | `9d89cdf` |
| `rank/r5-physical` | `358b11a` |
| `rank/r6-fit` | `90fbc98` |
| `rank/integration` | R0 + R1–R6 merged; consolidated report and committed exchange copies |

## Pilot wave (issues #5–#8), base `rank/integration` @ `2c0e60a`

| Branch | Final head | Decision |
|---|---|---|
| `pilot/manifest` | `6bb6cb3` | frozen manifest, plan, issues, brief |
| `pilot/d-dagger` | `2937091` | DAgger (#5): defer, replicate |
| `pilot/r8-schedule` | `28224ad` | fixed-DAG allocation (#6): advance to a with-LNS test |
| `pilot/g-generate` | `bf71197` | arithmetic generation (#7): defer |
| `pilot/c-pipeline` | `02cadd8` | portfolio + LNS (#8): defer U7 |
| `pilot/integration` | merges of the four above | `docs/plans/pilot_wave-consolidated-report.md` |

## pilot2 (owner next steps, issuecomment-7817801760), base `pilot/integration` @ `a80daa0`

| Branch | Final head | Result |
|---|---|---|
| `pilot2/manifest` | `1d770db` | frozen manifest, spec copy, brief |
| `pilot2/s-alloc2x2` | `ca4d218` | allocation 2×2: gain only from avoiding the 96 retry (2 IDs), unconfirmed; guards in `rank_schedule` |
| `pilot2/i-incidence` | `0876386` | fresh incidence 1/40 per constructor; R8 0/40 |
| `pilot2/d2-dagger-rep` | `28b5191` | DAgger seed 1 does not replicate |
| `pilot2/integration` | merges of the three above | `docs/plans/pilot2_consolidated-report.md` |

## Pilot 3 (issuecomment-7821674368), base `pilot2/integration` @ `4f6f26a`

| Branch | Final head | Result |
|---|---|---|
| `pilot3/manifest` | `d1e1732` | plan and spec copies, frozen manifest, brief |
| `pilot3/n-retry` | `b4ff76f` | gain is retry avoidance; R8 scheduling alone is within noise; prioritise no-retry |
| `pilot3/d3-labels` | `d659b6f` | 1 of 59 labels reverses under R8; defer |
| `pilot3/g2-generators` | `f6cefe6` | A fails the gate, S is longer; defer |
| `pilot3/integration` | merges of the three above | `docs/plans/pilot3_consolidated-report.md` |

## Wave 4

| Branch | Final head | Result |
|---|---|---|
| `wave4/integration` (contract) | `4f43fca` | shared contract v1, frozen manifest a15d13346d09a76e, banked c14 wins |
| `wave4/teacher` | `60161d8` | exact teacher audited; 4 window corrections at J's coordinates, 0 in own scan; redesign |
| `wave4/joint` | `6fa2828` | joint repair −7 of 4,271 train writes; repeat ceiling 0; redesign or stop |
| `wave4/learning` | `5b8c167` | join fixed; fixtures saturated; practice S/D/R gated, unrun (coverage) |
| `wave4/integration` | merges of the three above | `docs/plans/wave4_consolidated-report.md` |

## Wave 5

| Branch | Final head | Result |
|---|---|---|
| `wave5/integration` (freeze) | `7e53d3d` | contract v1, loop, stubs, frozen manifest and brief |
| `wave5/generate` | `727d459` | group menus; choosers no signal; hindsight headroom on 0058 only |
| `wave5/teacher` | `61b1ad1` | exact labels 18% (mostly singleton-conditional); redesign |
| `wave5/learn` | `4f3a30d` | collector and arms; diagnostic: arms indistinguishable, 8–11 worse than builder on 0058; stop |
| `wave5/integration` | merges of the above + G1 + G3 | `docs/plans/wave5_consolidated-report.md` |
| `parallel/w5-rollout` | (running) | R2.1 lane, from 46f1a47 |
| `parallel/w5-sharing` | (running) | H lane, from 46f1a47 |
