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
