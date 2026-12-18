# G1 milestone run rule (fixed 2026-12-18 before the milestone run; addendum to w5_manifest.json G1)

- Parent: practice_0058. If no ordinary nonbaseline decision occurs with any of the seeds below, fall back to
  the next hard fit parent in frozen order (practice_0106). Disclose any fallback.
- Student: `santa.w5_learn:make_student` with no checkpoint. Seeds are tried in manifest order 0, 1, 2; the run
  uses the first seed whose own student makes a nonbaseline decision anywhere in its episode.
  - L reported a first-6-steps probe of seeds 0–5. It is not used to pick a seed.
- Decision: the FIRST ordinary student decision (chooser='student') that is nonbaseline. Never forced.
- Generator: `santa.w5_generate:GroupGenerator` (integration version).
- Teacher: T's `label()` (proof rows). The expert is the plan with the lowest regret_hi among its rows.
  - Rollout rows (NOT_A_PROOF) are emitted separately and saved.
  - If T's rows certify nothing at the state, that is reported as the result, not replaced by rollouts.
- Continuation for both branches: the same student.
- Runner: `scripts/w5_milestone.py`. Outputs: `docs/plans/w5_milestone/<parent>/` with SHA256SUMS.
