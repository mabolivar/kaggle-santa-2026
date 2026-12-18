# Night lane F: two-layer frontier on J's G menu (feasibility only)

- **Freeze:** `ad23d7c` (`docs/plans/night/F_manifest.json`), recorded before any outcome on the evaluation parents. Smoke tests ran on practice_0038 only. They match J's committed `J_test/c20` on the root pass, the retained pair (base 0, alt 3) and both second menus, and two runs gave identical records.
- **Runner:** `scripts/night_f_frontier.py`. It imports J's frozen `scripts/night_j_two_stage.py` read-only: `J.Search(p, 360).root_pass()`, the pair-selection lines copied verbatim from `stage2`, and `S.gen.propose(s1, {"menu_max": 8})` at every actual first-layer successor.
- **Isolation:** core 0, `SCHED_IDLE`, `prlimit --as` set to 1 GiB, all thread counts 1, one child process per parent run sequentially. Each process checks its own isolation and aborts if it is not enforced.
- **Scope:** no completions of layer-2 states, no pruning, no scores, no fitting, no matched timing.

## Answer

The question is how many distinct second-layer states are reachable only through openings outside J's retained pair.

The primary identity is `succ_key = sha(state_key, covers)`. Plain `state_key` gives identical numbers. `content_key` is a diagnostic only, because its equivalence is unproven, and it also gives identical numbers: no two paths merged even at the level of the value set.

| parent | root menu | J pair (base, alt) | raw L2 successors | distinct L2 | inside pair | outside pair | shared | **only outside** | coverage | CPU-s (child) | peak RSS | status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| practice_0075 | 7 | (0, 2) | 56 | 56 | 16 | 40 | 0 | **40** | 7/7 first, 7/7 second menus (all saturated at 8) | 56.7 | 557 MiB | complete |
| practice_0158 | 8 | (0, 7) | 64 | 64 | 16 | 48 | 0 | **48** | 8/8, 8/8 (all saturated) | 95.8 | 694 MiB | complete |
| practice_0111 | 8 | (0, 4) | 64 | 64 | 16 | 48 | 0 | **48** | 8/8, 8/8 (all saturated) | 57.6 | 656 MiB | complete |
| **total** | | | 184 | 184 | 48 | 136 | 0 | **136** | 3/3 parents fully enumerated | 210.1 | max 694 MiB | |

**How to read this:**
- Every layer-2 state comes from exactly one opening; `multi_opening_states` is 0 everywhere. The "outside" states are therefore all unique to their opening.
- Under exact identity this is close to structural. `state_key` includes the ordered prefix and the commit boundaries, so different openings can only merge if their writes coincide.
- The `content_key` check is the informative part. Not one second step re-converged onto another opening's value set.
- These counts say nothing about value. Whether any outside state leads to a shorter verified program is untested.

**Other checks:**
- No invalid plans and no menu errors.
- No state_key/covers collisions and no covers flags.
- The pair is not near J's 360 CPU-s ceiling: the last root completion finished at 92 CPU-s at most, so `pair_uncertain = false` on all three parents.

## Decision note

Fully covered menus do add unique successors outside the pair: 40, 48 and 48, out of 56 or 64 per parent. So the rule "shelve wider expansion for those cases" does **not** apply. I am reporting coverage and cost for a later decision after J.

**Coverage:** complete with respect to J's capped menu. Every second menu hit the `menu_max = 8` cap, so this is not coverage of all legal actions.

**Cost** (process CPU, core 0, idle priority):
- Enumerating both layers, which means generating the 7–8 second menus and applying 56–64 plans, took 1.8–3.6 CPU-s per parent.
- Peak RSS was 557–694 MiB per process. RSS was not measured by stage.
- The dominant cost was recomputing J's retained pair: 8 root completions, 54–92 CPU-s per parent, about 7–12 CPU-s per completion.

## CPU, failures, artifacts

- **CPU:**
  - Total ledger: about 219 CPU-s of the 1,800 cap. That covers smoke tests 3.3, eval children 210.1, driver 0.2, plus about 3 s of estimated orientation and analysis entries. Reporting is charged in the ledger.
  - No transfers, no reruns.
- **Failures:** 0. No memory or swap events. MemAvailable was at least 13.5 GiB (about 14.5 GB) in every start and end snapshot, swap use was 0, and no in-run checkpoint tripped the 4 GiB rule.
- **Overlap:**
  - Windows (UTC): 0075 03:46:44–03:47:42, 0158 03:47:42–03:49:19, 0111 03:49:19–03:50:17.
  - Benchmark processes busy over every window (from `/proc` utime+stime, in CPU-s per wall-s): B pid 11481 on core 1 at 0.994–0.999; P child pid 13523 on core 2 (practice_0046) at 0.989–1.000; J pid 12606 on core 3 at 0.995–0.999.
  - No interference was detected.
  - Full `ps -eo psr,pcpu,etime,args` snapshots are in `F_rows.jsonl` under `overlap`.
- **Artifacts:**
  - `docs/plans/night/F_manifest.json`: frozen protocol and hashes.
  - `docs/plans/night/F_rows.jsonl`: per-parent counts, coverage, RSS, CPU and overlap log.
  - `docs/plans/night/F_eval/records/<parent>.jsonl`: provenance. Each L2 record carries the first index and plan id, the second index and plan id, and all three keys.
  - `docs/plans/night/F_eval/child_rows.jsonl` and `docs/plans/night/F_eval/events.jsonl`: raw child rows and events.
  - `docs/plans/night/F_ledger.jsonl`: the ledger.
  - `docs/plans/night/F_test/run{1,2}/`: smoke tests.

## Caveats

- **Smoke run1 stop:** `F_test/run1/events.jsonl` contains a "benchmark throughput below 0.9" stop. It was a false positive: idle wrapper processes (a bash shell and P's idle driver) were judged over a 2-second window. Before the freeze I corrected the rule to count only processes busy at window start (%CPU of 50 or more) over windows of at least 10 s. run1 was produced by the pre-fix script, so only run2 matches the frozen hash. The run1 and run2 records are identical.
- **Hash seed:** both F smoke runs and the eval set `PYTHONHASHSEED=0`, which J's manifest does not set. The match with J's c20 (pair, menus, root lengths) is the only evidence that results do not depend on the hash seed.

## Next bottleneck

Enumeration and memory are not the constraint at depth 2: a few CPU-s, 64 states. The bottleneck is **valuing** the 40–48 outside-only states per parent:
- Each needs a verified completion, with root completions here costing about 7–12 CPU-s each.
- The menu cap of 8 hides any legal actions beyond the generator's shortlist.

Memory headroom is also limited: peak RSS reached 694 MiB against the 1 GiB address-space cap, and peak virtual size was not recorded, so a larger parent could hit the cap.

Any wider-expansion test belongs after J reports, under its own approved budget. No follow-on run was started.
