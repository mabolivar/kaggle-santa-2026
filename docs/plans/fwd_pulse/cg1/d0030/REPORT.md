# CG diagnostic on practice_0030 (owner comment 7874889145): unsuccessful, blocked at generation

**Result: no independently generated CG program reached ≤ 112. practice_0030 stays at 113.**
- The narrowest evidenced blocker is **block generation**.
- The known saving is representable, schedulable and selectable once a witness supplies the block. Within the windows and limits tried, the Pulse oracle cannot produce such a block.
- This is a development diagnostic only. There is no portfolio or optimality claim, and no new LNS run.

## Inputs (verified first)

- **Control:** archived ctrl output, SHA-256 `d69261b20872ced71877e3ab4eb9a6dc093d61fe198989bac904d9632f515cd5`. It matches the frozen CG-1 config and replays at 113.
- **LNS witness:** SHA-256 `af12740322b962df29121df78d39e2b4115ace3689e4e9fde0aac8518ae20e71`. It matches the archive and replays at 112. It was used for diagnosis only and never seeded into any search pool.

## 1. Where the saving is (dependency diff)

- The programs share the first 7 instructions.
- The control has 13 values the witness lacks, for example 41, 97088, 12857363840 and 86874080.
- The witness has 12 values the control lacks, for example 26896 = 27044 − 148, which feeds 3980608 = 26896·148, 12910080 = 26896·480 and 189959.
- 22 shared values are re-derived differently. No value is written twice in either program.
- The changed producers span control positions 7–95 and touch **all 8** CG-1 tiles.

**Representability:**

| Window | Expresses the saving? |
|---|---|
| The original 8 disjoint windows (≤ 20 writes, exact live-out slots) | **No.** Every tile's live-out values would have to change. |
| [7, 96) | Would need 16 changed slots plus 24 hits (n = 40); not tested further. |
| [7, 113) | **Yes.** H = 106, 31 hit obligations, 0 slots, 11 protected inputs, 37 scratch registers. This is the smallest window found to express it. |

## 2. First point of failure, stage by stage

| Stage | Status | Evidence |
|---|---|---|
| Representability | pass, for [7,113) only | as above |
| Generation, independent | **fail** | The block must cover 31 hits with 105 writes, so 74 helper writes. The Pulse oracle (`helper_pulse.decide`) builds \|goals\| + ≤ 3 helpers. The sweep below found no shorter block in any window it could handle. |
| Selection, witness-assisted | LP pass; mask DP fail | The cover LP over the witness block plus the incumbent cones gives 105, and the witness block's reduced cost is 0. The exhaustive mask DP runs out of memory at 2^31 masks, so recovery for n = 31 needs the LP or an integer solver instead of the DP. |
| Scheduling, witness-assisted | pass | Re-allocated inside the 37 scratch registers, passes the isolation simulation, and `control[:7] + block + control[113:]` replays at **112**. This is diagnostic, not discovery. |

**Decisive witness-assisted block:** the witness tail re-expressed as one 105-write block for the full mask. Its reduced cost is 0 at the LP optimum (value 105, Σπ = 105), against the incumbent full-mask cone of 106.

## 3. Independent sweep (control only)

**Windows:** 57 overlapping windows. Starts every 3 positions; nominal lengths 12/20/30/40, giving 2–32 writes after the obligation filter; 1–12 obligations. Adaptive cover-LP duals with Pulse blocks, ≤ 3 helpers, ≤ 16 hub proposals. All feasible masks archived. Four workers.

| Pass | Limit per call | Windows | Improved | Oracle calls | Feasible / infeasible / unknown | Masks archived | CPU-s |
|---|---|---|---|---|---|---|---|
| 1 | 0.25 s, ≤ 400 calls per window | 57 | 0 | 14,939 | 1,311 / 190 / 13,438 | 25,367 | 3,557.5 |
| 2 (deepening) | 2 s, ≤ 60 calls per window | 57 | 0 | 3,083 | 539 / 93 / 2,451 | 25,276 | 5,066.9 |

Allocation and isolation failures: 0. Total compute: 8,624 CPU-s across both passes, 21:20–22:02 UTC. All workers have exited.

**Unresolved search.**
- 90% of pass-1 calls and 80% of pass-2 calls ended unknown.
- Windows with more than 12 obligations were not attempted, because the mask DP does not scale to them.
- Blocks needing more than 3 helpers are outside the oracle's scope.

## Narrowest blocker

The generator, not the master.
- The only window that expresses the known saving needs a single 105-write joint block over 31 targets.
- Exact U2/Pulse blocks reach |goals| + 3 helpers, and most deeper calls stay unresolved even at 2 s.
- The mask DP also caps recovery at about n ≤ 12–20.

A future design would need a generator that proposes long-range hub replacements. Here the decisive change is the hub 26896, reused by three consumers across the program. That generator would also need LP- or IP-based recovery for large obligation sets. Neither was built or tested here.

## Addendum: owner comment 7874930235 (posted 21:22 UTC, delivered to this session at 22:03)

**Dense DP.** No sweep window exceeded 12 obligations, so the dense DP never ran past 4,096 states in the sweep. The 2^31 out-of-memory came only from the witness-assisted check. The binary set-cover fallback for large windows was not implemented, because no generated block in a large window existed to recover.

**Boundary limits and generator limits are separate causes:**
- **Boundary limit, for the reference saving.** The sweep windows are 2–32 writes, so none can contain [7,113), the 106-write interval that expresses the reference rewrite. The sweep could not have rediscovered that saving at any oracle depth.
- **Generator limit, for any saving inside a sweep window.** All 57 windows had valid boundaries, but 90% (0.25 s) and 80% (2 s) of oracle calls stayed unknown, and blocks needing more than 3 helpers are out of scope. A different one-write saving inside one tile or window is therefore **not ruled out**. Its status is unknown.

**Process disclosure.** The comment said "Keep the existing sweep and deadline, no restart or extra workers." I had not seen it when I started the deepening pass at 21:39, after the first pass had finished. That pass deepened unresolved searches on the same 57 windows, as 7874889145 asked. It used 2 s calls on the same four cores, with no more than four workers at once, and finished at 22:02, before the 22:12 stop. It was still a second launch of the four workers, which goes against the later instruction.

## Closed (owner comment 7875522427)

- **Outcome:** CG retained 113. The 112 replay used the archived LNS reference for diagnosis only. There is no independent saving, optimality proof or scored gain.
- **First obstacle for the reference rewrite: window selection.** The sweep admitted at most 32 writes and 12 obligations; the reference replacement spans 106 writes and 31 obligations. Its 74 non-goal writes describe that one block, not a lower bound for every solution.
- **Open:** a different local improvement inside the 57 smaller windows.
- **Future design:** select a shared producer and its consumers by dependency, keep unaffected computations, and charge only the writes actually removed and added after rescheduling. A valid test must discover the producer from control data alone.
- **Execution exception:** the second worker launch (21:39–22:02 UTC, 4 cores maximum) conflicted with the no-restart instruction in 7874930235, which reached this session after compute had ended. Future rule: check the current PR instructions before any phase transition that requires a launch.
- Workers stay stopped and the records are preserved. No additional runs, implementation or expansion are authorized.
