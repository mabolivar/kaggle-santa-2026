# Dec18 lane V: value of the openings discarded by J's pair (descriptive)

- **Freeze:** `af9801a` (`docs/plans/dec18/V_manifest.json`), recorded before any outcome on the evaluation parents. `3c572a7` adds the two owner-directive files that the manifest hashes. Smoke tests ran on practice_0038 only.
- **Runner:** `scripts/dec18_v_discarded.py`. It imports J's frozen runner read-only. Source hashes equal F_manifest.
- **Isolation:** core 0, `SCHED_IDLE`, `prlimit --as` 2 GiB, all thread counts 1, `PYTHONHASHSEED=0`. One child per parent, run sequentially.
- **Window:** 04:21–05:03 UTC. All three parents were admitted and completed long before the 15:40 admission deadline.

**What this measures:**
- The opportunity gap with **unequal candidate counts**: 16 inside the pair against 40 or 48 outside.
- Pre-LNS gaps are exact and deterministic.
- Post-LNS gaps come from wall-bounded LNS, so they are not reproducible.
- No policy or score claim.

## F reproduction

All three parents reproduced F exactly, with 0 mismatches:
- the pair (0,2), (0,7) and (0,4);
- the root plans (ids, lengths, successor keys);
- the L1 order, keys and menus;
- every L2 plan id, `succ_key`, `state_key` and `content_key`.

Each completion's own successor key also matched.

## Answer

Gap = best outside minus best inside. Negative means the discarded openings held something shorter.

| parent | pool in / out | verified | best in | best out | **pre gap** | post in (s2, s3, s4) | post out (s2, s3, s4) | **post gap (mean)** | per-seed gap | median in / out |
|---|---|---|---|---|---|---|---|---|---|---|
| practice_0075 | 16 / 40 | 56/56 | 179 | 180 | **+1** | 176, 176, 176 | 177, 175, 175 | **−0.33** ⚠ | +1, −1, −1 | 184 / 185 |
| practice_0158 | 16 / 48 | 64/64 | 208 | 204 | **−4** | 203, 202, 201 | 201, 202, 202 | **−0.33** | −2, 0, +1 | 217.5 / 217 |
| practice_0111 | 16 / 48 | 64/64 | 161 | 161 | **0** | 154, 153, 152 | 155, 157, 154 | **+2.33** | +1, +4, +2 | 166 / 166 |
| **total** | 48 / 136 | 184/184 | | | **−3** | | | **+1.67** | | |

⚠ The 0075 post-LNS row is not matched on CPU (see the caveats). Treat it as descriptive only.

**How to read this:**
- **Before LNS:**
  - Outside is strictly shorter on 1 of 3 parents: 0158, by 4 writes, from first choice 4 and second choice 5.
  - It ties on 0111.
  - It is 1 write longer on 0075.
- **After 30 s of LNS:**
  - The 4-write lead on 0158 shrinks to a 0.33 mean, with mixed signs across seeds.
  - The tie on 0111 becomes +2.33 in favour of **inside**, positive on all three seeds.
  - 0075 shows −0.33, but its runs had unequal CPU.
- **Distributions:** the medians are the same or within one write (184/185, 217.5/217, 166/166). The outside pool's lower tail is longer simply because it has 2.5–3 times as many candidates.

## Length distributions (verified, replayed)

- **0075**
  - Inside: 179 181 183 183 183 183 183 184 184 184 185 185 186 189 189 190
  - Outside: 180 181 182 182 183×4 184×9 185×6 186×6 187×6 188 188 189 189 190
- **0158**
  - Inside: 208 212 212 214 214 215 216 216 219 219 220 221 221 222 223 223
  - Outside: 204 210 211 212 213×5 214×7 215 215 216×3 217×6 218×4 219×5 220 220 221×4 222 222 223 223 224 224
- **0111**
  - Inside: 161 164 165 165 166×5 167×3 168 169 170 170
  - Outside: 161 162 163 163 163 164×6 165×8 166×9 167×9 168×3 169×3 170×3 171 173

Every row with provenance is in `V_rows.jsonl`. Provenance means the first and second indices and plan ids, plus the keys and the full sha256.

## CPU, failures, artifacts

**CPU:** total ledger 2,210.4 CPU-s (process CPU), including about 3 CPU-s of analysis, replay and reporting.

| item | CPU-s |
|---|---|
| smoke tests | 58.9 |
| 0075 child | 565.4 |
| 0158 child | 911.8 |
| 0111 child | 669.3 |
| driver | 2.0 |

Breakdown by stage:

| parent | root pass (F repro) | enumeration | completions in / out | LNS (6 runs) |
|---|---|---|---|---|
| 0075 | 58.6 | 2.0 | 107.3 / 283.5 | 112.4 |
| 0158 | 91.2 | 3.7 | 155.9 / 479.7 | 178.7 |
| 0111 | 60.0 | 1.7 | 104.6 / 320.9 | 179.5 |

- Per-state completion takes up to about 8–12 CPU-s. A few states take about 0 because they reuse a cached continuation (2 inside and 5–6 outside per parent).

**Failures:** none. An independent replay of all 24 programs in `V_programs.jsonl` matched length and sha256 on 24/24.
- 0 failed completions, 0 covers flags, 0 cache reliefs, 0 memory pauses.
- MemAvailable was at least 15 GB at every parent start.
- Peak RSS was 724 MB and VmPeak at most 935 MB, under the 2 GiB cap.
- No reruns. Coverage is 3/3 parents and 184/184 states.

**Artifacts** (all under `docs/plans/dec18/`):
- `V_rows.jsonl`: the 184 states.
- `V_programs.jsonl`: best inside and outside programs, pre-LNS and post-LNS for each seed, with the full programs.
- `V_eval/child_rows.jsonl`: per-parent rows, including pools, LNS stats and the overlap logs.
- `V_eval/events.jsonl` and `V_eval/child_events.jsonl`.
- `V_ledger.jsonl`, `V_manifest.json`, and `V_test/run{1,2}/` (the smoke tests).

## Caveats

- **0075 LNS was CPU-short.**
  - value_lns uses a 30 s wall-clock limit. On 0075, core 0 was shared with something else at the time.
  - Each run was about 30 s of wall time but only got 14.9 to 25.6 CPU-s:
    - inside: 14.9, 14.9, 20.7
    - outside: 14.9, 21.4, 25.6
  - The 0075 completions also took 686 s of wall time for 391 CPU-s.
  - The co-runner on core 0 was not identified: the overlap log covers cores 1–3 only. It was probably coordination or verification work, which idle priority correctly yielded to.
  - So the 0075 post-LNS comparison gave the outside side more CPU. It is descriptive only.
  - On 0158 and 0111 every run got 29.2–29.96 CPU-s, with no flags.
- **Benchmarks on cores 1–3:** they ran at 0.99 or more CPU-s per wall-s in every window, so no interference was detected.
- **Order dependence:**
  - Per-state completion CPU depends on the frozen order, because of J's shared cache. Lengths do not.
  - LNS order alternated: inside first on 0075 and 0111, outside first on 0158.
- **Selection effect:** "best of 40–48" against "best of 16" favours outside before LNS by construction. Even so, outside won the pre-LNS comparison on only 1 of 3 parents.

## Next bottleneck

- **Valuing outside states:** the outside pools cost 283–480 CPU-s per parent to complete, about 3 times the inside cost. Most of the before-LNS advantage they produce (−4 on one parent) did not survive 30 s of LNS here.
- **LNS noise:** per-seed swings of up to 4 writes are as large as the pre-LNS differences. Separating opening value from that noise would need more seeds or CPU-matched LNS budgets, and in particular a re-measured 0075 under CPU-based timing.
- Against the owner's widening gate ("outside wins on ≥2 complete V parents with positive aggregate excluding the best"), these numbers look short of it. That decision belongs to the coordinator and director; no follow-on was started.
