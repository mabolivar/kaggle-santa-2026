# R4 group teacher (rank_groups): results

Status: PREDECLARATION. Committed before any continuation (fork) was run. Results are added below later.

## Predeclared protocol (frozen before outcomes)
- States: the 4 sampled anchor states of each of the 24 pilot TRAIN puzzles (manifest 5748e84942a8603d,
  r0_states.jsonl). Each state hash is re-checked.
- Lists: first target i = the target run_loop prices first. Partners are the next eligible targets in U7's
  price order (same width-8 re-plan and eligibility filter as `pulse_sbalt.construct_alt`), up to 5 of them.
  Each list is generated once (`alternatives`, nalt=8, U7 parameters).
- Exact costs: `select_window(fixture_for(...), price order, "exact", 200k nodes)` gives singles, all pairs and
  up to 10 triples (i, j, k). Pair affinity is A(g,h) = C(g)+C(h)-C(g,h). Local savings are
  C(i)+C(j)+C(k)-C(i,j,k).
- Rules. Ties go to price order, i.e. the lexicographically smallest partner ranks.
  - `u7` (control): partners 1 and 2.
  - `random`: two partners from `random.Random("0:<state>")`.
  - **`pairaff` (PRIMARY deployable rule)**: maximise A(i,j)+A(i,k)+A(j,k). It includes A(j,k).
  - `pairaff_i` (secondary diagnostic): maximise A(i,j)+A(i,k).
  - `teacher`: the exhaustive sampled-triple teacher, i.e. maximum local savings.
- First actions: i's selected plan. Duplicates are removed by the hash of the canonical defs. Distinct actions
  are counted before any continuation. We fork once per distinct action with ONE continuation,
  `anchor_nalt1` (`rank_manifest.continue_from`, nalt=1). The anchor-slot action is forced with the
  anchor's own steps (as U7 does); other actions with `{"defs": ...}`. For the anchor action we reuse the
  r0_states lengths, after verifying a sample of anchor forks reproduces them.
- Outcome: verified physical length (squeeze + check_program) and virtual length (len(pool.defs)).
  Comparison is paired against the `u7` action at the same state. Per puzzle we sum the deltas over its
  states before W/T/L, the bootstrap and drop-largest-win.
- Gate (Teacher to R6), judged on `pairaff` against `u7`:
  - at least 5 training puzzles whose net verified physical length improves where the rule changed the
    committed action;
  - and a positive total physical saving after dropping the largest winning puzzle.
  - The hindsight minimum over all distinct actions is reported as an upper estimate only.
- Time charge: the rule's online cost per state is all 6 lists plus all exact selections, which is an upper
  bound. A gain "survives the time charge" when the rule's cost, extrapolated to all D decision rounds, is
  at most 25% of the anchor construction CPU for that puzzle. This is a single-state intervention with an
  anchor continuation, not a policy applied every round.
