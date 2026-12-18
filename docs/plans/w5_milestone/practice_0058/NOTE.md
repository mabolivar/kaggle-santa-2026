# Reading notes for this G1 run (added after the run; summary.json is unchanged, see SHA256SUMS)

- `expert_certified: false`. The pre-decision labels are 1 BOUNDED [0, 20] (baseline) and 6 UNKNOWN. `w5_loop.correct` picks the lowest `regret_hi`, so the "expert" is the baseline by default, not by certificate. `teacher_branch` is therefore the uncertified fallback branch, not a certified correction.
- The branch lengths (388 student vs 398 teacher) measure plumbing only. Both branches continue with an untrained student that leaves the builder 85 of 86 times.
- Rollout rows (`rollout_labels.jsonl`) are NOT_A_PROOF and hindsight only. The 238 at the root is a best-of-6 alternative against a single baseline (247). It is not distinguished from builder restart variance until G's restart-controlled headroom table exists. The 238 program was not saved here; only its length appears in the row's `reason`.
