# Dec 18 lane G: SKIP (R0 generalization to unused practice parents)

**R0 generalization: untested**

Owner decision: PR comment 7831049888 (copy: `docs/plans/dec18/owner-comment-7831049888.md`). G is closed with **zero evaluation runs**.
- No puzzle was loaded or solved.
- No manifest freeze or eligible list was produced. No replacement sample or relabeled run was made.
- Validation, sealed and scored IDs were not opened. `data/puzzles.csv`, v19b, reserved, fresh and exposed IDs were not touched. `data/practice_puzzles.csv` was not opened either.

Directive: comment 7829934764, "Next work when capacity frees". It allows only remaining eligible, previously unused practice development parents. It excludes training, held-out/reserved and previously evaluated parents, and says "if eligibility cannot be established, skip".

## Audit method
- Every blob on all 113 refs (`git for-each-ref`, including every `origin/*` branch fetched at about 05:10 UTC) was scanned for `practice_NNNN`. That is 1,370 unique blobs, 454 of which name at least one practice ID.
- Untracked local files were grepped too: the `/home/user/wt3/*` worktrees, `/home/user/kaggle-santa-2026`, `wt`, `wt2`, `pulse-pr` and `ref`. `data/`, `.git` and venvs were excluded.
- Split definitions used:
  - `docs/plans/w5_manifest.json` `parents`: order, dev_split fit/dev_eval and incumbent;
  - `docs/plans/rank_manifest.json` `splits`: train_pool, val_pool and pilot splits;
  - `docs/plans/pilot_manifest.json`, `pilot2_manifest.json`, `pilot3_manifest.json` and `w4_manifest.json`: practice_train and practice_val(_once).

## Reading A: "development parents" as the owner uses the term
The w5 `practice_train` 24 are the development parents. Owner comment 7826263740 defines the 16 fit parents as nine development parents, three debug parents and four sealed internal checks. The nine development parents were used by R2/J/S/P.

**24 of 24 are excluded, so 0 are eligible.**
- **16 are fit parents.** They are training, debug or sealed internal checks: w5 learner fit, the R2/J/S/P/H development pool and the U4 parent locks. The w5 split is in `docs/plans/w5_manifest.json` `parents.dev_split.fit`.
- **3 dev_eval parents (0143, 0180, 0091)** were evaluated in w5 G3 exploratory R0 (`docs/plans/w5_g3/rows.jsonl`).
- **5 dev_eval parents (0188, 0155, 0135, 0023, 0127)** were evaluated in the w6 R0 confirmation (`docs/plans/w6_r0_manifest.json`, `docs/plans/w6_r0/rows.jsonl`).
- **All 24 are also the training split of pilots 1–4.** They appear as `practice_train` / `train` / `pilot_train` in `pilot_manifest.json`, `pilot2_manifest.json`, `pilot3_manifest.json`, `w4_manifest.json` and `rank_manifest.json`.

| parent | w5 split | role | committed wave-era files naming it | examples |
|---|---|---|---|---|
| practice_0058 | fit | fit: training/debug/sealed check (w5 learner fit; R2/J/S/P/H/U4 development pool) | 118 | docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json, docs/plans/w5_manifest.json |
| practice_0106 | fit | fit: training/debug/sealed check (w5 learner fit; R2/J/S/P/H/U4 development pool) | 89 | docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json, docs/plans/w5_manifest.json |
| practice_0075 | fit | fit: training/debug/sealed check (w5 learner fit; R2/J/S/P/H/U4 development pool) | 131 | docs/plans/night/J_manifest.json, docs/plans/night/P_manifest.json, docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json |
| practice_0158 | fit | fit: training/debug/sealed check (w5 learner fit; R2/J/S/P/H/U4 development pool) | 122 | docs/plans/night/J_manifest.json, docs/plans/night/P_manifest.json, docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json |
| practice_0111 | fit | fit: training/debug/sealed check (w5 learner fit; R2/J/S/P/H/U4 development pool) | 122 | docs/plans/night/J_manifest.json, docs/plans/night/P_manifest.json, docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json |
| practice_0120 | fit | fit: training/debug/sealed check (w5 learner fit; R2/J/S/P/H/U4 development pool) | 59 | docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json, docs/plans/w5_manifest.json |
| practice_0094 | fit | fit: training/debug/sealed check (w5 learner fit; R2/J/S/P/H/U4 development pool) | 104 | docs/plans/night/J_manifest.json, docs/plans/night/P_manifest.json, docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json |
| practice_0046 | fit | fit: training/debug/sealed check (w5 learner fit; R2/J/S/P/H/U4 development pool) | 119 | docs/plans/night/J_manifest.json, docs/plans/night/P_manifest.json, docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json |
| practice_0038 | fit | fit: training/debug/sealed check (w5 learner fit; R2/J/S/P/H/U4 development pool) | 161 | docs/plans/dec18/S_results.md, docs/plans/night/J_manifest.json, docs/plans/night/P_manifest.json, docs/plans/pilot3_manifest.json |
| practice_0059 | fit | fit: training/debug/sealed check (w5 learner fit; R2/J/S/P/H/U4 development pool) | 93 | docs/plans/night/J_manifest.json, docs/plans/night/P_manifest.json, docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json |
| practice_0007 | fit | fit: training/debug/sealed check (w5 learner fit; R2/J/S/P/H/U4 development pool) | 108 | docs/plans/night/J_manifest.json, docs/plans/night/P_manifest.json, docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json |
| practice_0060 | fit | fit: training/debug/sealed check (w5 learner fit; R2/J/S/P/H/U4 development pool) | 118 | docs/plans/night/J_manifest.json, docs/plans/night/P_manifest.json, docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json |
| practice_0052 | fit | fit: training/debug/sealed check (w5 learner fit; R2/J/S/P/H/U4 development pool) | 74 | docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json, docs/plans/w5_manifest.json |
| practice_0048 | fit | fit: training/debug/sealed check (w5 learner fit; R2/J/S/P/H/U4 development pool) | 76 | docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json, docs/plans/w5_manifest.json |
| practice_0143 | dev_eval | dev_eval: evaluated (w5 G3 exploratory R0) | 44 | docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json, docs/plans/w5_g3/programs.jsonl, docs/plans/w5_g3/rows.jsonl |
| practice_0180 | dev_eval | dev_eval: evaluated (w5 G3 exploratory R0) | 58 | docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json, docs/plans/w5_g3/programs.jsonl, docs/plans/w5_g3/rows.jsonl |
| practice_0091 | dev_eval | dev_eval: evaluated (w5 G3 exploratory R0) | 56 | docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json, docs/plans/w5_g3/programs.jsonl, docs/plans/w5_g3/rows.jsonl |
| practice_0188 | dev_eval | dev_eval: evaluated (w6 R0 confirmation) | 67 | docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json, docs/plans/w5_manifest.json, docs/plans/w6_r0_manifest.json |
| practice_0155 | dev_eval | dev_eval: evaluated (w6 R0 confirmation) | 47 | docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json, docs/plans/w5_manifest.json, docs/plans/w6_r0_manifest.json |
| practice_0135 | dev_eval | dev_eval: evaluated (w6 R0 confirmation) | 73 | docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json, docs/plans/w5_manifest.json, docs/plans/w6_r0_manifest.json |
| practice_0012 | fit | fit: training/debug/sealed check (w5 learner fit; R2/J/S/P/H/U4 development pool) | 131 | docs/plans/night/J_manifest.json, docs/plans/night/P_manifest.json, docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json |
| practice_0028 | fit | fit: training/debug/sealed check (w5 learner fit; R2/J/S/P/H/U4 development pool) | 63 | docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json, docs/plans/w5_manifest.json |
| practice_0023 | dev_eval | dev_eval: evaluated (w6 R0 confirmation) | 73 | docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json, docs/plans/w5_manifest.json, docs/plans/w6_r0_manifest.json |
| practice_0127 | dev_eval | dev_eval: evaluated (w6 R0 confirmation) | 70 | docs/plans/pilot3_manifest.json, docs/plans/w4_manifest.json, docs/plans/w5_manifest.json, docs/plans/w6_r0_manifest.json |

The last two columns count committed files, outside `research/scratchpad` and `rank_manifest.json`, on any ref that name the parent, with example paths.

## Reading B: the broad non-tiny practice train pool (audit only, rejected by the owner)
- **Pool:** `rank_manifest.json` `train_pool` has **136** parents (practice, non-tiny, row index % 4 != 0). It excludes `val_pool` (48: held out, contains practice_val_once, used to tune pi4..pi7) and the 16 tiny puzzles.
- **Committed artifacts:** 89 of the 136 appear in committed artifacts on some ref. The two files not counted are the pool definition (`docs/plans/rank_manifest.json`) and the all-200 feature table (`research/scratchpad/gap/feat_practice_puzzles.csv`, sha256 `ecc0e24509f5b833946bde7dab291a3e8c4ba70345f875b67c5895a498f8729a`). That leaves **47** that are not in committed artifacts.
- **Chat-era logs:** **all 47** appear in untracked chat-era logs under `/home/user/kaggle-santa-2026/research/scratchpad/`. These record DAgger pi-policy training collection (dagger/r*), DARP training (darp/train.log) and distance-model calibration and tuning (dist/*).
- **Owner ruling (7831049888):** the loaded arms did not load those models' weights, but that does not establish that the 47 were unused in development. Reading B would answer a different question, about exposed practice data. **0 eligible.**

sha256 of each chat-era log cited (untracked, not committed):

| log | sha256 |
|---|---|
| `research/scratchpad/dagger/r0.log` | `f0c3e41d7c52973fb2933cb0892f1e1b888236c9135cdd84bd288191952d72e3` |
| `research/scratchpad/dagger/r1.log` | `fca9a67eadde4477716092931419d524ffd815671c88de45fa30def8f1793930` |
| `research/scratchpad/dagger/r2.log` | `e2b20b145317835411bd4446bc5d874d8a09e6279af590ecdf8168a1750e6986` |
| `research/scratchpad/dagger/r3_p0.log` | `b4f2752a440bcc8f274dc31320a11bfaf8b81664947acadf3e95e042531ecc6f` |
| `research/scratchpad/dagger/r3_p1.log` | `ce8c55198cffde4b37fc767adbab1cf14c10a00f6761510ede0924408827239c` |
| `research/scratchpad/dagger/r4_p0.log` | `e120b57e13d7ec59037e72aac29cd260f63b2e1d0be3da9595bdafec7ff2a007` |
| `research/scratchpad/dagger/r4_p1.log` | `4eb9f6136ffbfe0ba3140fe3de5170a7282f6ccafee71184b00eeb21b752d6f9` |
| `research/scratchpad/dagger/r5_p0.log` | `99c1fd7b0bfbf190704a6d64db5c283af9060ad6da56e7a4047e993d5075f452` |
| `research/scratchpad/dagger/r5_p1.log` | `a56d3fbe25a27d46c15847a7f64c3dbc5bd016640919bfd16b73d74a67730280` |
| `research/scratchpad/darp/train.log` | `2bbdbaaa0467abae192c33e569976cf19460564a3ffc432f8af2b40d97bda065` |
| `research/scratchpad/dist/calib.log` | `f49ac89b2815c6b71548cb2f1d58c2994a0302f7d553400fb90a2abab36cbc05` |
| `research/scratchpad/dist/tbeam.log` | `624796e537b73b22fce2258645462b05f54a3dec3f3aae6df02b79b5e7c8f29d` |
| `research/scratchpad/dist/tbeam2.log` | `3587f3d95eae2b690703cbf1c51e3f4e89b8ce14589d63b68e97df1edd9837f2` |
| `research/scratchpad/dist/tshare.log` | `a7e7666c7b483c2ab92cca0da2bb6b5dad93333d84b0d1b75f97ee14fbcf9cff` |
| `research/scratchpad/dist/tshare2.log` | `859fd3a37cd6801d6c881de7e2402a42d4dd5a1321fd0304ea2b5e5e7d576689` |
| `research/scratchpad/dist/tune_phi_tie.log` | `c4c3886e8bc0f27292cf26ea8f02c4c63fa4bf55977d19d5c290e49841f49ac2` |
| `research/scratchpad/dist/tune_phi_tie_hclip_ratio.log` | `03fa10485b25d4c9ffc56757f27d5fdafda5209fac309506ee089b922cda44f4` |

Per-ID mapping of the 47 (reading B), showing which logs name each:

| parent | chat-era logs naming it (research/scratchpad/, untracked) | committed scratch |
|---|---|---|
| practice_0011 | dagger/r3_p1.log, darp/train.log, dist/calib.log, dist/tbeam.log, dist/tbeam2.log, dist/tshare.log, dist/tune_phi_tie.log | feature table only |
| practice_0020 | dagger/r2.log | feature table only |
| practice_0024 | dagger/r1.log, dagger/r5_p0.log | feature table only |
| practice_0027 | dagger/r3_p0.log, darp/train.log, dist/calib.log, dist/tbeam.log, dist/tbeam2.log, dist/tshare.log, dist/tune_phi_tie.log | feature table only |
| practice_0032 | dagger/r3_p1.log | feature table only |
| practice_0036 | dagger/r2.log | feature table only |
| practice_0043 | dagger/r2.log, darp/train.log, dist/calib.log, dist/tbeam.log, dist/tbeam2.log, dist/tshare.log, dist/tune_phi_tie.log | feature table only |
| practice_0044 | dagger/r3_p1.log | feature table only |
| practice_0063 | dagger/r1.log, dagger/r5_p0.log, darp/train.log, dist/calib.log, dist/tbeam.log, dist/tbeam2.log, dist/tshare.log, dist/tune_phi_tie.log | feature table only |
| practice_0064 | dagger/r2.log | feature table only |
| practice_0068 | dagger/r1.log, dagger/r5_p1.log | feature table only |
| practice_0071 | dagger/r3_p1.log, darp/train.log | feature table only |
| practice_0076 | dagger/r2.log | feature table only |
| practice_0079 | dagger/r0.log, dagger/r4_p1.log, darp/train.log | feature table only |
| practice_0080 | dagger/r1.log, dagger/r5_p1.log | feature table only |
| practice_0083 | dagger/r3_p1.log, darp/train.log | feature table only |
| practice_0084 | dagger/r0.log, dagger/r4_p0.log | feature table only |
| practice_0092 | dagger/r2.log | feature table only |
| practice_0095 | dagger/r0.log, dagger/r4_p0.log, darp/train.log | feature table only |
| practice_0099 | dagger/r2.log, darp/train.log | feature table only |
| practice_0100 | dagger/r3_p0.log | feature table only |
| practice_0104 | dagger/r1.log, dagger/r5_p1.log | feature table only |
| practice_0107 | dagger/r3_p1.log, darp/train.log | feature table only |
| practice_0108 | dagger/r0.log, dagger/r4_p0.log | feature table only |
| practice_0112 | dagger/r3_p0.log | feature table only |
| practice_0115 | dagger/r1.log, dagger/r5_p1.log, darp/train.log | feature table only |
| practice_0116 | dagger/r2.log | feature table only |
| practice_0119 | dagger/r0.log, dagger/r4_p0.log, darp/train.log, dist/calib.log, dist/tbeam.log, dist/tbeam2.log, dist/tshare.log, dist/tshare2.log, dist/tune_phi_tie.log, dist/tune_phi_tie_hclip_ratio.log | feature table only |
| practice_0131 | dagger/r3_p1.log, darp/train.log | feature table only |
| practice_0132 | dagger/r0.log, dagger/r4_p0.log | feature table only |
| practice_0136 | dagger/r3_p0.log | feature table only |
| practice_0144 | dagger/r0.log, dagger/r4_p0.log | feature table only |
| practice_0147 | dagger/r3_p0.log, darp/train.log | feature table only |
| practice_0148 | dagger/r3_p0.log | feature table only |
| practice_0152 | dagger/r3_p1.log | feature table only |
| practice_0156 | dagger/r1.log, dagger/r5_p0.log | feature table only |
| practice_0159 | dagger/r3_p0.log, darp/train.log | feature table only |
| practice_0163 | dagger/r3_p1.log, darp/train.log | feature table only |
| practice_0167 | dagger/r1.log, dagger/r5_p0.log, darp/train.log | feature table only |
| practice_0168 | dagger/r3_p0.log | feature table only |
| practice_0171 | dagger/r0.log, dagger/r4_p1.log, darp/train.log | feature table only |
| practice_0184 | dagger/r3_p0.log | feature table only |
| practice_0187 | dagger/r5_p1.log, darp/train.log | feature table only |
| practice_0191 | dagger/r4_p0.log, darp/train.log | feature table only |
| practice_0192 | dagger/r5_p0.log | feature table only |
| practice_0195 | dagger/r3_p0.log, darp/train.log | feature table only |
| practice_0199 | darp/train.log | feature table only |

## CPU
G used no evaluation CPU. Audit CPU went to git blob scans and greps only; the ledger entry `docs/plans/dec18/G_ledger.jsonl` is an upper-bound estimate, since the audit was not instrumented. No runner was committed and no smoke test was run.

## Claims
- Practice: none. R0 generalization beyond the eight w5 dev_eval parents is **untested**.
- Portfolio: none.
- No submission was made, no solver default was changed, and nothing was merged.
