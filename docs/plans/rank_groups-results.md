# R4 group teacher (rank_groups): results

Status: complete. The predeclared protocol was committed in 5d99aa0 before any continuation ran. Results follow it.

**Gate (Teacher to R6): DEFER / stop this route.** The primary rule (`pairaff`) changes U7's committed action in 1 of 95 states, on 1 of 24 training puzzles, and that change loses 4 verified instructions. The gate needs at least 5 improved puzzles; we have 0.

The gate fails under every reading of "actionable change". The predeclared rule changes the action on 1 puzzle
and wins on 0. Even the hindsight minimum has only 5 puzzles with any alternative action at all, wins on 1, and
saves 0 after its largest win is dropped.

Comparison basis: the matched control is U7's own next-two-by-price group at the same state, with the identical anchor continuation.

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

## Headline numbers
Scope: 24 pilot TRAIN puzzles, 96 sampled states.

| | count |
|---|---|
| States with at least 2 eligible partners (triples enumerated) | 95. In 1 state (practice_0038 @7) i is the only remaining target. |
| Triples evaluated (exact, all `optimal` under the 200k node cap) | 776. Node-capped: 0. |
| Original-triple action equal to the real U7 first commitment (`run_loop(nalt=8, exact, window=3)`), definition for definition | 95 / 95 |
| U7's own action equal to the anchor (slot 0) | 93 / 95 |
| **Distinct first actions per state, counted before any continuation** | 1 action: 90 states. 2 actions: 5 states. 0: 1 state. Total: 100. |
| Puzzles with any alternative first action from any partner group | 5 (0052, 0038, 0127, 0007, 0094) |
| **Alternative groups (all non-U7 triples) that change the committed action** | 15 of 681 |
| Outcome of those 15 groups | improve verified length: 3 (all at 0007 @17, +2); tie: 8; worsen: 4 (all at 0094 @3, −4) |
| Groups that improve and survive the time charge | 0. The charge fails the predeclared criterion (see Time charge). |

Changing i's partners almost never changes i's committed plan. Exact local optima do move: `pairaff` changes
the partner pair in 23 of 95 states, and summed local savings rise from 16 (U7's pairs) to 47 writes. Almost all
of that gain is on the partners' side. It does not change what is committed now, because i's anchor plan stays
optimal inside the better group. Only 16 of 766 triples have `pin_minus_free > 0`, i.e. pinning i to its anchor
costs anything.

Caveat on tie-breaking. The distinct-action count uses U7's own tie-breaking: the exact search starts from the
greedy incumbent, which favours the anchor. The tie-independent figure is the pin diagnostic, 16 of 766 triples
with `pin_minus_free > 0`. That count is what the conclusion rests on.

### Rules against U7 at the same state

Verified physical length under the `anchor_nalt1` continuation. Values are paired per puzzle, summed over its
states.

| rule | states where action changed | puzzles changed | W/T/L (puzzles) | physical saving | virtual saving | alloc-overhead delta | bootstrap 95% (sum over puzzles) | largest win | largest loss | saving after dropping largest win |
|---|---|---|---|---|---|---|---|---|---|---|
| `pairaff` (primary) | 1 | 1 | 0/23/1 | −4 | −4 | 0 | [−12, 0] | none | 0094: −4 | −4 |
| `pairaff_i` | 1 | 1 | 0/23/1 | −4 | −4 | 0 | [−12, 0] | none | 0094: −4 | −4 |
| `teacher` (max local savings) | 1 | 1 | 0/23/1 | −4 | −4 | 0 | [−12, 0] | none | 0094: −4 | −4 |
| `random` (seed 0) | 2 | 2 | 0/23/1 | −4 | −4 | 0 | [−12, 0] | none | 0094: −4 | −4 |
| hindsight min over distinct actions (upper estimate only) | 1 | 1 | 1/23/0 | +2 | +2 | 0 | [0, +6] | 0007: +2 | none | 0 |

Notes on the table:
- `random` also changes the action at 0127 @11, to the anchor. That is a tie: 181 vs 181.
- Physical length equals virtual length in every fork (exact fit). Allocation overhead plays no role here.
- The bootstrap resamples the 24 puzzles.

### Per-state detail: every state with more than one distinct action

| puzzle @ decision | U7 action → length | alternative → length | which groups produce the alternative |
|---|---|---|---|
| 0094 @3 | anchor → 129 | c1fd → **133** | the 4 triples with local savings 1 and pin>0. `pairaff`, `teacher` and `random` all pick it. |
| 0007 @17 | anchor → 93 | 9d99 → **91** | triples (2,3), (3,4), (3,5), each with local savings 1 and pin>0. No predeclared rule picks it: `pairaff` and `teacher` tie-break to (1,3), which keeps the anchor. |
| 0127 @11 | 0efb (U7 deviates) → 181 | anchor d757 → 181 | groups without partner 1 |
| 0052 @26 | anchor → 192 | 8c85 → 192 | (2,3) |
| 0038 @1 | anchor → 36 | 6552 → 36 | (3,5) |

Side information, not a gate comparison. U7's own deviation from the anchor at 0135 @28 gives 312 against the
anchor's 313.

### Time charge
- Measured teacher cost per state: mean 0.132 s, max 0.50 s. Building the 6 lists is 0.121 s of that. All
  singles, pairs and triples together add about 0.01 s.
- Extrapolated to every decision round, the full per-state charge totals 96.5 s against 239.4 s for anchor
  construction, i.e. 40%. That fails the predeclared 25% criterion.
- The marginal cost over U7, which already builds 3 of the 6 lists, is about half of that, roughly 19%.
- Either way, no gain exists to survive the charge: 0 of 1 changed actions improves.

## Correctness validation
- All 96 state hashes match r0_states.jsonl, and the teacher never mutates a snapshot (hash re-checked).
- Original-triple first action equals the real U7 first commitment in 95/95 states. This is checked from the
  snapshot with `run_loop(nalt=8, mode="exact", window=3)`.
- Anchor-action forks reproduce the r0_states lengths in all 15 verified states (0038, 0007, 0127, 0094: 36,
  93, 181, 129). For the remaining anchor actions the r0 lengths are reused, marked `source="r0"` in rows.
- All 6 non-anchor forks pass `squeeze` and `check_program`. Invalid: 0. Missing: 0.
- Tests (`tests/test_rank_groups.py`, 7 tests):
  - synthetic shared vs independent families;
  - equal-cost partners, where the tie goes to price order;
  - pairwise affinity missing three-way reuse: all pair affinities are 0, the triple saves 1, `pairaff` falls
    back to U7's pair and the teacher finds it;
  - the random rule is deterministic, and fewer than 2 partners falls back to the original control;
  - the U7 equivalence on a real puzzle;
  - the online contract: `candidates(dec)` features equal the committed row features at the same state hash,
    and argmin(base) reproduces U7's own commitment definition for definition;
  - the whole program: forcing argmin(base) at every decision round via a `run_loop` hook rebuilds
    `construct_alt(nalt=8, exact, window=3)` definition for definition (2 tiny puzzles and practice_0038). This
    covers the fewer-than-2-partners fallback.
- Join key: for all 6 non-anchor forks, the rollout `action` equals `chash(first-action defs)`, the same
  canonical form as `rank_manifest.action_defs`.

## CPU (pilot budget 1800 s; used 383.8 s, all on bench lanes 2/3)
| part | CPU s | kind |
|---|---|---|
| anchor replays to reach the states (stage A + fork passes) | 267.0 | offline infrastructure |
| teacher: 6 lists + all exact selections, 96 states | 15.1 | offline labeling (per-state online upper charge) |
| U7 equivalence verification | 35.6 | verification |
| continuations: 6 non-anchor forks + 15 anchor verification forks | 66.1 | offline labeling |

Coverage is complete: every distinct action of every state was forked or verified via r0. Nothing is missing.

## Rows, features and the online function
- Rows: `/home/user/wt2/exchange/rank_groups_rows_v1.jsonl`, 976 rows.
  - sha256 `6986f72ca050184d3855b8f4393c97e6a4634671009559c043b90a81bb28656d`, with a `.sha256` sidecar.
  - Copy in `docs/plans/rank_groups-data/`. Manifest `5748e84942a8603d`.
- Row types:
  - 776 `scope=fixed_lists`, `units=joint_minus_standalone_writes` (= −local savings; lower is better), all
    `status=optimal`. These are certified, restricted to the frozen lists.
  - 100 + 100 `scope=rollout` rows, `units=physical_len` / `virtual_len`, `status=observed`, ub only,
    `continuation=anchor_nalt1`. These are empirical, one seed, and deterministic.
- Features: a fixed length of 10, pre-decision, the same order in every row. Sidecar:
  `/home/user/wt2/exchange/rank_groups_features_v1.json`.
  - The names are `aff_ij, aff_ik, aff_jk, rank_j, rank_k, C_i, C_j, C_k, nalt_i, n_partners`.
  - The affinities and C are exact restricted union costs. Their online cost is the row's `cpu_s`, the
    per-state teacher CPU.
  - Rollout rows carry the features of the lowest-index triple that commits that action.
- `base`:
  - fixed_lists rows: the triple index in price-order combinations. 0 is U7's next-two group.
  - rollout rows: 0 for U7's action, else 1 + the lowest triple index committing it.
  - In both, argmin(base) is the control.
- Online: `santa.rank_groups.candidates(dec) -> (actions, phi, base)`. `actions` are forced dicts
  (`{"steps"}` for the anchor slot, else `{"defs"}`).
- `stagea.jsonl` is committed to `docs/plans/rank_groups-data/`. Run logs are gitignored (`*.log`).
- Local outputs (gitignored), with sha256:
  - `submissions/rank_groups/stagea.jsonl` `449099351f64c90a…`
  - `forks.jsonl` `604b99eb061044c6…`
  - `summary.json` `d9465333bd7eb8d5…`

## Reproduce
```
cd <worktree>; E="env OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src"
taskset -c 0-1 $E python3 -m pytest -q tests/test_rank_groups.py
taskset -c 0-1 $E python3 scripts/rank_groups.py smoke
flock /home/user/wt2/bench2.lock taskset -c 2 $E python3 scripts/rank_groups.py stagea --manifest /home/user/wt2/rank_manifest.json
flock /home/user/wt2/bench3.lock taskset -c 3 $E python3 scripts/rank_groups.py forks --verify-anchor --ids practice_0038,practice_0007,practice_0127,practice_0094
flock /home/user/wt2/bench3.lock taskset -c 3 $E python3 scripts/rank_groups.py forks
$E python3 scripts/rank_groups.py report; $E python3 scripts/rank_groups.py rows --publish
```

## Negative results and what we can and cannot conclude
- **Main negative.** Within U7's frozen lists (nalt=8, 5 candidate partners), the first target's committed
  plan is essentially partner-invariant: 90/95 states have one distinct first action across all 10 partner
  pairs. Partner choice reorganises the partners' plans, which U7 regenerates next round anyway. It does not
  change i's commitment. That also explains why U7 itself deviates from the anchor so rarely (2/95 here).
- **The one deployable change hurts.** At 0094 @3 the triple with the highest local savings (+1 write) forces
  i off its anchor. The finished program is 4 instructions longer. Exact local savings did not predict
  downstream length here.
- **The one hindsight win is unreachable by the predeclared rules.** At 0007 @17 (+2) the winning action came
  from groups the tie-break did not select. A post hoc "pick a group with pin_minus_free > 0" rule would have
  taken both the +2 and the −4: net −2 on 2 puzzles. This is not a predeclared result and shows no signal.
- **Cannot conclude:**
  - anything about a policy applying group choice every round (this measures a single intervention with an
    anchor continuation, at 4 states per puzzle);
  - anything about wider lists or more partners;
  - anything about generators that produce more distinct plans for i.
- **Can conclude:** at the U7 list width, a partner-group ranker has almost no decisions to learn. Training one
  would fit labels that are constant in about 95% of states. R6 should not train on R4 rows. They remain
  available as certified fixed-list local labels and as a negative control.
- **Direction.** If the opportunity is worth revisiting, it lies in list diversity for i (plan-generator
  diversity, cf. the plan's deferred extensions), not in partner selection.
