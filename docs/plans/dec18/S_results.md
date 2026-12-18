# Dec18 lane S: select for response to LNS, results

Lock `santa-pr1-dec18-am-v1/S`. Branch `dec18/select-lns`, based on J's final head 945acc7. Freeze commit **055ac12**: `docs/plans/dec18/S_manifest.json` was pushed and the coordinator was notified before any of the nine parents ran. Only debug parent practice_0038 was smoke-tested.

The eval ran on core 3, single-threaded. Per S_events.jsonl, parent 0075 started at 04:19:37 UTC and parent 0012 ended at 04:48:08 UTC. All nine J practice parents completed in frozen order, with seeds 2, 3 and 4 and no stops.

Scope: this is a conditional selection test on a common pool that already existed. It is a practice development screen and makes **no end-to-end speedup, score or portfolio claim**.

## Compact summary

| item | value |
|---|---|
| S process CPU (ledger) | **1,747.2 CPU-s**: 39.1 smoke tests, 1,707.9 eval (warm-up, pool replay, all LNS, bookkeeping), 0.1 report. There is no cap; the estimate was about 2,430. |
| Common pool construction cost (J's recorded CPU, **not** charged to S) | 2,190.3 CPU-s union (A + B − R0). Components: R0 484.9; A incl. R0 1,364.6; B incl. R0 1,310.6 |
| Coverage | 9/9 complete and valid; missing none; not admitted none |
| Failures | 0 failed arm/seeds, 0 engine errors, 0 LNS CPU/wall/limit flags (>10%), 0 replay mismatches over 120 saved programs |
| Gate vs (a) shortest initial | W/T/L 4/3/2; sum +7.33; excluding largest win +2.67; excluding top two +0.33 → **pass** |
| Gate vs (b) matched restart | W/T/L 5/3/1; sum +15.00; excluding largest win +9.67; excluding top two +5.00 → **pass** |
| Decision | **ADVANCE** under the frozen rule: complete coverage, at least 3 wins and a positive total excluding the largest win, against each control. The margin against (a) is thin (see the caveats). |
| Artifacts | `docs/plans/dec18/S_rows.jsonl`, `S_programs.jsonl`, `S_events.jsonl`, `S_ledger.jsonl`, `S_report_tables.md`, `S_eval.log`, `S_manifest.json`, `S_test/` (smoke tests). Runner `scripts/dec18_s_select.py`; report `scripts/dec18_s_report.py` |
| Next bottleneck | Separating selection from the probe/restart structure of (c), and handling LNS seed noise (see below) |

## Per-parent table

Values are post-LNS replayed lengths for seeds 2/3/4, with the mean in brackets. Savings are the control mean minus the (c) mean; positive means (c) is better.

| parent | pool | pool lens (sources) | a in | b in | (a) s2/s3/s4 (mean) | (b) s2/s3/s4 (mean) | (c) s2/s3/s4 (mean) | (c) selected / final from | c vs a | c vs b | flags |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0075 | 3 | 179 (B), 183 (plain_R0), 180 (A) | 179 | 180 | 176/176/176 (176.00) | 175/175/176 (175.33) | 177/176/176 (176.33) | 180:pf1ecf0be2211/179:continuation/179:continuation | -0.33 | -1.00 | - |
| 0158 | 2 | 212 (plain_R0/A), 208 (B) | 208 | 212 | 202/203/200 (201.67) | 207/206/206 (206.33) | 201/204/198 (201.00) | 208:continuation/208:continuation/208:continuation | +0.67 | +5.33 | - |
| 0111 | 2 | 161 (plain_R0/B), 158 (A) | 158 | 158 | 153/153/153 (153.00) | 153/153/153 (153.00) | 154/150/154 (152.67) | 158:pdceb94f92c20/161:continuation/158:continuation | +0.33 | +0.33 | a=b shared |
| 0094 | 1 | 128 (plain_R0/A/B) | 128 | 128 | 117/118/120 (118.33) | 117/118/120 (118.33) | 117/118/120 (118.33) | 128:a (shared)/128:a (shared)/128:a (shared) | +0.00 | +0.00 | a=b shared; c=a singleton |
| 0046 | 1 | 254 (plain_R0/A/B) | 254 | 254 | 252/252/249 (251.00) | 252/252/249 (251.00) | 252/252/249 (251.00) | 254:a (shared)/254:a (shared)/254:a (shared) | +0.00 | +0.00 | a=b shared; c=a singleton |
| 0059 | 3 | 129 (A), 132 (plain_R0), 129 (B) | 129 | 129 | 112/116/114 (114.00) | 112/116/114 (114.00) | 112/105/111 (109.33) | 129:continuation/132:continuation/129:continuation | +4.67 | +4.67 | a=b shared |
| 0007 | 3 | 91 (B), 93 (plain_R0), 91 (A) | 91 | 91 | 82/81/78 (80.33) | 78/81/80 (79.67) | 79/77/78 (78.00) | 91:continuation/91:continuation/91:continuation | +2.33 | +1.67 | - |
| 0060 | 1 | 229 (plain_R0/A/B) | 229 | 229 | 226/226/226 (226.00) | 226/226/226 (226.00) | 226/226/226 (226.00) | 229:a (shared)/229:a (shared)/229:a (shared) | +0.00 | +0.00 | a=b shared; c=a singleton |
| 0012 | 2 | 228 (plain_R0/A), 226 (B) | 226 | 228 | 221/221/222 (221.33) | 226/226/225 (225.67) | 222/222/221 (221.67) | 226:p837ae3521f8f/226:continuation/226:continuation | -0.33 | +4.00 | - |

- (c) vs (a): W/T/L 4/3/2; sum +7.33; excl. largest win +2.67; excl. top two +0.33; gate (>=3 wins and excl-largest > 0): True
- (c) vs (b): W/T/L 5/3/1; sum +15.00; excl. largest win +9.67; excl. top two +5.00; gate (>=3 wins and excl-largest > 0): True
- Complete valid parents: 9/9; missing/invalid: []; non-start events: []
- Totals of seed means: (a) 1541.67, (b) 1549.33, (c) 1534.33
- LNS CPU/wall/limit flags (>10%): 0; replayed programs: 120; replay mismatches: 0 []
- Common pool construction cost (from J rows, NOT charged to S): r0 484.9, A incl r0 1364.6, B incl r0 1310.6, union (A+B-r0) 2190.3 CPU-s; per parent union: 0075 275, 0158 420, 0111 267, 0094 189, 0046 52, 0059 197, 0007 55, 0060 368, 0012 368
- Advance rule (complete valid coverage AND gate vs (a) AND gate vs (b)): ADVANCE
- S ledger total process CPU (before this report): 1747.0 CPU-s; report CPU 0.0

The "(c) selected / final from" column shows, for each seed, the pool length of the selected candidate and where the final program came from. "pXXXX" means a probe output was retained because it was better than the continuation.

## Protocol as run (frozen)

- **Pool.** J's saved pre-LNS programs: plain_R0, A (matched restart) and B (two-stage). All 27 were replayed with check_program, and their sha matched both J programs.jsonl and J rows.jsonl. Plain R0 did not need regenerating. Programs were deduplicated by full sha256. Pool sizes: 3 (0075, 0059, 0007), 2 (0158, 0111, 0012) and 1 (0094, 0046, 0060).
- **(a)** The shortest program, with ties broken by the smallest sha256, given value_lns.improve for 30 s with seed s.
- **(b)** J's arm A program, given value_lns.improve for 30 s with seed s.
- **(c)** A 3 s probe per candidate with seed s. The best probe output is chosen by (len, candidate sha).
  - The continuation runs from that probe's **output** program for 30 minus the measured probe CPU, with the fresh seed `int(sha256("S|s|parent|cand_sha")[:8],16)`.
  - value_lns.improve exposes no resumable state, so this is a fresh seed, **not a resume**.
  - The final program is the best seen across all probes and the continuation.
  - On a singleton pool, (c) is (a).
- **Shared runs.** Identical runs were run once and charged once: (a)=(b) on 0111 and 0059 and on the three singleton pools. (c) measured 29.8–30.0 CPU-s per seed.

## Caveats (post hoc, not part of the gate)

- **The margin against (a) is fragile.** Excluding the top two wins it is +0.33, and two of the four wins against (a) are below one write per seed (0111 +0.33, 0158 +0.67).
- **Where the gain against (a) comes from (post hoc).** There are 18 seed-runs on multi-candidate pools.
  - In 13 of them, (c) selected (a)'s own input. In those runs the 3 s + 27 s split is roughly neutral against (a): the net is +2 writes, and the per-run values are 0, 0, +1, −1, +2, −1, −1, 0, +3, 0, −1, −1, +1.
  - In the other 5, (c) selected a different candidate, and the net is +20 writes: 0075 s2 −1, 0111 s3 +3, 0059 s3 +11, 0007 s2 +3, 0007 s3 +4. One run, 0059 s3, contributes 11 of those: (c) selected the longer plain R0 (132) and reached 105.
  - So the gain sits almost entirely in the few seeds where selection changed the pick, and it is dominated by a single run.
- **The large wins against (b) come from the pool, not from probing.** On 0158 and 0012, (b) is the R0/A program and the pool also contains B's shorter two-stage program. Arm (a) captures that same gain without probing.
- **Run-to-run noise.** LNS is time-limited by wall clock, so runs are not bit-reproducible. Within one arm, the spread between seeds reaches 7 writes (0059 (c): 112/105/111). With three seeds, parent-level differences under about 2 writes are within noise.
- Three of the nine parents are singleton ties by construction.

## Process notes

- The freeze message went to the coordinator after the commit and push, and immediately before launch. The eval launched right after.
- `scripts/dec18_s_report.py` was written while the eval ran, before the outcomes were read, and is not in the frozen hashes. It implements only the manifest's scoring and replays every saved program.
- Uncharged CPU:
  - The `--mode freeze` run (pool replay and manifest write, a few CPU-s) wrote before the ledger existed in eval form and has no ledger line. Estimate: under 5 CPU-s.
  - The freeze and report commands ran pinned to core 3, but without the four thread variables set. Neither uses multithreaded numerics.
- The manifest's source_hashes cover the runner, the value_lns/verify/w5_contract/io modules and J's inputs. Freeze commit 055ac12 pins every other file.
- No reruns. No J_* file was modified. Only practice IDs and the debug parent 0038 were opened.
