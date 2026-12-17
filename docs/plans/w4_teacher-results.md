# Wave 4 T: exact Pulse as a correction teacher

Branch `wave4/teacher` (from `wave4/integration` @ 4f43fca), stem `w4_teacher`, manifest_hash `a15d13346d09a76e`. Nothing posted on GitHub; no default, solver or contract changed; no c14, reserved, exposed_no_use or fresh ID touched. Protocol (outcome-blind commit 24f6abc): `docs/plans/w4_teacher-data/protocol.md`; what was already known at freeze is listed there (the practice_0188 probe and J's reported -1 windows).

## Reproduce
```
export OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src ; PY=/home/user/wt3/venv-santa_dagger_pilot/bin/python
$PY -m pytest tests/test_w4_teacher.py tests/test_w4_teacher_window.py      # 18 tests
$PY scripts/w4_teacher.py audit | fixture | episodes                         # T1, release, tiny T3
$PY scripts/w4_teacher_real.py build <ids> ; windows <ids> --tag a|b ; windows ... --tag ext_a|ext_b --hmax 5 --min-h 4 --deadline 8 ; forced ; mistake <pid:suffix:k ...>
```
Code `src/santa/w4_teacher.py` (relaxed wrapper, caches, independent BFS, physical reference), `src/santa/w4_teacher_window.py` (fixed windows, forced Q, rebuild), scripts above, data in `docs/plans/w4_teacher-data/`. Solver version string in every row: `w4t1+bidir<sha8>+helper<sha8>`. Release v1: `docs/plans/w4_exchange/w4_teacher/` (SHA256SUMS sha256 `2be2b0e9042336e4004727b59a05a7e948a979b1c732d9073c099b136c76b47d`).

## T1 results (zero discrepancies)
| check | denominator | discrepancies |
|---|---|---|
| existing suite vs independent BFS, wrapper statuses, 3 arms | 5,430 cases x 3 = 16,290 solves, all EXACT | 0 (0 false certificates) |
| exhaustive tiny domain (limits 2..8, starts {1}, 1-2 goals, 84 parents): V(s) vs BFS | 2,123 reachable states (1,668 are off every optimal prefix: student detours) | 0 |
| Q(s,a)=1+V(next), regret, over every legal write incl. repeats | 77,832 rows | 0; min Q = V at all 1,198 nonterminal states |
| physical reference R=2 / R=3 (ordered registers + seen goals, exhaustive) | 8,842 / 72,734 states | witness through `check_program` fails 0; physical < relaxed 0; physical root = relaxed root on 84/84 |
| reference step function vs `check_program` on random programs | 4,000 | 0 |
Statuses exercised by tests: BOUNDED after a clean failed cap (lower = cap+1, never INFEASIBLE), INFEASIBLE_PROVEN only by the independent value-closure test, UNKNOWN after node-cap cancellation (never cached), corrupt witness and a defective None at a sufficient cap (both counted as false certificates, never exported). Caches are keyed by objective, state, limit, engine, solver version (and cap for BOUNDED); stale-version, changed-limit and cap-keyed tests pass.
Findings used by L: in the relaxed scope regret is **binary** (0 or 1; 3,941 zeros, 73,891 ones): adding a value never raises V, so regret weighting carries no magnitude beyond "wasted write"; repeated writes always have regret 1. Physical regret is not binary; R=2 labels are exported separately (one row per destination slot). Never compare across scopes.

## T3 tiny (84 parents; 5 collection policies, 1,300 KB `episodes_tiny.jsonl`)
| policy | steps | strict-error steps | proposed action optimal | regret mass | top-3 generator misses | sum(regret)=writes-V(root) violations |
|---|---|---|---|---|---|---|
| demo | 235 | 0 | 235 | 0 | 0 | 0 |
| baseline (nearest-goal greedy) | 235 | 0 | 235 | 0 | 0 | 0 |
| student seed 0 / 1 / 2 (beta 0.3) | 318 / 330 / 345 | 84 / 95 / 110 | all proposed | 84 / 95 / 110 | 0 | 0 |
All queries solved EXACT (solve rate 100%, cached solves ~0 CPU). Honest reading: the deterministic baseline is already optimal on the whole tiny domain, so this domain cannot separate students from teachers except through injected mistakes; the single-trajectory identity holds (a single path only; per-step regrets are not summed across paths). Split counts are in the files (`split` field).

## T3 practice_train (development only; 8 of 24 puzzles + 4 J coordinates)
Controls: all 12 incumbents (anchor K=128 + squeeze) reproduce `program_sha` of rank_baseline_controls (12/12). Scope of every row: **fixed_window**, relaxed over the *register values at the entry state* (a valid physical lower-bound projection), conditional on entry registers, required outputs and the suffix; the physical claim comes only from the whole-program rebuild through `schedule_squeeze` + `check_program`.
Windows (protocol tiers A suffix, B internal, C = J's four coordinates), `h` = window writes minus required outputs:
| tier | queried | EXACT incumbent window optimal | EXACT strict correction | unresolved (h > 3, not queried) |
|---|---|---|---|---|
| A suffix (k 3..10, 8 puzzles) | 48 | 17 | 0 | 31 |
| B internal (k 4,6) | 127 | 95 (+25 with h=0 trivially EXACT) | 0 | 7 |
| C (J coordinates, k=6) | 4 | 0 | 3 (0012, 0091, 0106) | 1 (0048, h=4) |
Deviations: (1) 2 windows past the program end (practice_0038) were clipped by a bug and are excluded (rows kept in the files with e > control_len; the bug is fixed for new runs); (2) an extension run for h = 4 and 5 (protocol allowed only h <= 3; added after seeing that main-run CPU was tiny; 8 s cap each, 120 CPU-s per lane, not complete: lane ext_b stopped at the cap on practice_0127) gave 36 windows: 1 EXACT strict (0048 s=84, h=4, 0.2 CPU-s), 1 EXACT optimal, **20 BOUNDED/unresolved at the 8 s cap** (the helper budget 3 to 4 search explodes at 45 register values), 14 still h > 5.
**Unbiased tiers A+B: 0 strict corrections in 142 certified windows (17 + 95 + 25 trivial + ... see counts) and 38 unresolved.** The four corrections all come from J's pre-selected coordinates.

### Corrections (strictly shorter than control, before LNS; verified through the common allocator and `check_program`)
| puzzle | window | helpers | certificate | window saving | end-to-end vs control | vs allocator control |
|---|---|---|---|---|---|---|
| practice_0012 | [48,54) | h=3 | EXACT (5 writes, budgets 0..2 excluded, witness replayed) | 1 | 234 -> 233 | 234 -> 233 |
| practice_0091 | [30,36) | h=2 | EXACT | 1 | 203 -> 202 | 203 -> 202 |
| practice_0106 | [42,48) | h=2 | EXACT | 1 | 155 -> 154 | 155 -> 154 |
| practice_0048 | [84,90) | h=4 (extension) | EXACT | 1 | 117 -> 116 | 117 -> 116 |
These independently confirm four of J's windows (same coordinates, T's own exact certificate and rebuild); **I did not re-derive J's splices and ran no LNS**, so J's matched LNS (0106 fails after LNS; 0120 clean gate row) stands as the gate evidence; mine are pre-LNS rows only. Programs: `prog_practice_*.json`. Sign agreement local saving vs end-to-end saving: 4/4 positive and equal in size (+1 / +1); for the injected mistakes below 5/5 (local regret 1, whole program +1). No sample of disagreement exists, which is weak evidence (n=4, all from one scan family).

### Forced-action costs (episode records, contract schema)
`forced_queries.jsonl` and `episodes_real.jsonl`: 992 rows over 127 windows (window optimum V proved EXACT): proposed = incumbent's first window write; executed = incumbent, the expert's ready first writes (strict windows), or 6 seeded random legal writes; Q = 1 + V(next) with V(next) in {V-1, V}.
| executed | rows | regret 0 | regret 1 (EXACT) | unresolved (BOUNDED) |
|---|---|---|---|---|
| incumbent first write | 141 | 136 | 1 | 4 (strict windows, helper budget interrupted at the 8 s cap) |
| expert witness first write | 5 | 5 | 0 | 0 |
| random legal write | 846 | 3 | 843 | 0 |
Reading: the incumbent's own first write is a certified minimiser in 136/141 windows; randomly perturbed students lose one write in 99.6% of rows, i.e. a recovery signal exists but is trivial to separate on windows already known optimal. The informative rows (strict windows) are where the incumbent's first write cannot be certified (4 BOUNDED). Median query CPU 0.003 s, p95 8.0 s (cap), total query CPU 160.7 s over 215 windows.

### Complete corrected trace and failures
Corrected trace (recovery to control): practice_0188, snapshot s=200 (suffix window k=3, h=2, window optimum 3 EXACT). A student inserts a spurious legal write `x=216` into a dead register (student program valid, 204 writes). Rewind: Q(x) = 4 vs V = 3, regret 1 EXACT (budgets 0..1 excluded after x). Correction removes the write; whole-program rebuild by `schedule_squeeze`, `check_program` = 203, sha `d04727ea...` identical to the control. Same on practice_0052, 0058, 0023, 0135 (4 more, 204/193/248/175/314 -> control length; `mistake_traces.jsonl`). This is recovery to the control, never a gain.
Strict corrected trace: practice_0012 (and 0091, 0106, 0048 above): 234 -> 233 whole program, EXACT window certificate.
Failures kept visible: (a) mistake injection impossible on practice_0188 at s=22 and s=45 (no dead register); (b) 20 extension windows BOUNDED at the 8 s cap (e.g. practice_0188 [198,203) h=4 lb 3 writes+g, practice_0135 [308,313)); (c) 4 incumbent first-write rows BOUNDED; (d) 44 windows with h above the query limit not resolved (all h >= 6 on suffix k=8,10); (e) physical dest slots are not modelled in fixed-window rows (relaxed in register values), so "optimal window" does not imply optimal physical allocation; (f) J's 0106 correction does not survive LNS.

## Costs (CPU-s, process time; ledger `ledger.jsonl`, hard cap 1,800)
Offline teacher: tiny fixture 33, audits ~40 (3 runs), tiny episodes 1, practice builds 114 + 10 + 10 (0188 twice incl. probe), windows main + extension 160.7 (queries) + allocator ~25, forced 59, mistakes ~15, exploratory probe (known at freeze) 72, tests ~10. **Total ledgered ~494 + tests; far below the cap.** Online (generation, inference, allocation, LNS): none by T beyond the rebuild allocator (~0.001 CPU-s each); no LNS run (reserve unused). 18 tests, 0 failures. Aborted attempts: 20 window queries (8 s cap each) + 4 forced queries, all counted as unresolved, none as proofs.

## Evidence on the 15,195 goal
* Mechanism works, magnitude small: exact relaxed windows give certified, replayable, allocator-surviving **-1** whole-program corrections (4 puzzles). Every correction found saves exactly one write; windows of 6 writes at 45 register values are the largest resolved.
* Unbiased scan (my tiers A and B, 8 puzzles, 142 certified windows): **0** strict corrections. All 4 corrections sit in J's chosen coordinates (a windowed scan with k=6), so the hit rate is not estimable from my data.
* Scenario arithmetic: even a -1 on every one of the 1,000 puzzles saves 1,000 = 6.6% of the 15,195 required. Reaching 15,195 needs about 15 saved writes per puzzle on average. The exact teacher certifies single-write gains only; solvable windows (h <= 3, <= 8 s) cannot express multi-write structural changes, and h >= 4 is mostly intractable at 45 register values (20 of 22 queried windows unresolved).
* Whether any verified gain over v19b exists: **none shown by T** (practice_train only, no c14, no v19b rows read; savings are against the practice anchor control, pre-LNS).
* Bottleneck: **insufficient savings per window together with exactness range** (h <= 3). Coverage of windows is not the limit (the CPU used is ~27% of the cap); proof cost grows steeply with helper budget.
* Recommendation: **redesign** as a teacher-only service: use exact windows to label L's (and J's) corrections at h <= 3 and keep the h >= 4 frontier as the research object (bounded queries with partial credit); do not expect the exact teacher alone to approach 15,195. Not a stop: the certificates, forced-action costs and recovery traces are reusable by J (witnesses) and L (labels; regret is binary, so rank by certified preference, not magnitude).

## Join key for practice states
`content_key = sha256(canonical{"values": sorted register values, "remaining": sorted local goals, "limit", "scope"})[:16]`, same formula as the tiny release (`w4_teacher.content_key`); for practice rows scope = `fixed_window` and the values are the entry register values (windows differ by goals, so the key distinguishes them). Present in `solver_config.content_key` of every practice query and in `parent_snapshot` of every episode.
