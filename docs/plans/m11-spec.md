# M11 implementation spec — live two-frontier Pulse

Scope: the owner's handoff on PR #1 (issue comment 7804542876) and the PR overview items M11a/M11b. This file is the
only brief an implementer needs. Branch base: `docs/pulse-helper-enumeration` at the commit that adds this file.

## Status at this commit

| Part | State | Owner of remaining work |
|---|---|---|
| Tiny exact engine `bidir_exact` (`src/santa/bidir_pulse.py`) | **Implemented and tested**: all 3 arms match the independent BFS on the 5,430 cases, witnesses replay, both arrival regressions are present (`tests/test_bidir_pulse.py`, 8 tests, ~7 s) | Reviewer only; do not change its semantics |
| Tiny benchmark arms `bd_start`, `bd_meet`, `bd_bridge` in `scripts/target_pulse_tiny.py` | Wired | — |
| Large-instance `bidir_construct` (same file) | **Draft, untested** | **Implementer** (section 4) |
| Bench arms in `scripts/bench_pulse.py` | Missing | **Implementer** (section 5) |
| dev30 screen, progress log, PR post | — | Orchestrator after review |

## 1. Files and what not to touch

- Only `src/santa/bidir_pulse.py`, `tests/test_bidir_pulse.py`, and the `bench_pulse.py` arm registry (section 5)
  change.
- Do not modify any of the following: `src/santa/target_pulse.py` (`exact_search`, `SubsetIndex`/M10,
  `Constructor`, `Gen`, `tf_construct`), `src/santa/helper_pulse.py`, `src/santa/bd_mitm.py`, `scripts/improve.py`,
  or any default solver path. Import from them instead.
- Every switch is opt-in. No defaults change, nothing is submitted, and no data or `submissions/` files are
  committed.

## 2. The three arms (shared by both modes)

All three arms use the same reverse generator, the same candidate budget and the same fallback. They differ only
in how a reverse label is closed.

| arm | closes a reverse label D by |
|---|---|
| `start` (control) | start-pool completion only. Tiny mode: an exact U2 join from the starts with total-write budget `join` (k = join − \|D\|, skipped when negative). Large mode: the shared `bd_mitm.complete` fallback on terminal labels, which is exactly tf_beam. |
| `meet` | the start-arm closure, plus **direct meets** against a live forward pool |
| `bridge` | the meet arm, plus a **bounded bridge** for a single (A, D) pair |

**Forward label.** A concrete pool A = starts ∪ {values of one prefix}, with that prefix's recipes and write
count f.

**Reverse label.** A demand set D (values not in the starts), with the reverse steps (last write first) and their
count b.

**Meet rule.** D ⊆ A for **one** prefix A, at cost f + b. Probes run on arrival from both sides:

- a new D is probed against the stored pools, bucketed by its rarest value;
- a new A is probed against the stored labels, bucketed by max(D), which must lie in A.

Each meet records its provenance: `prefix` (sorted A), `f`, `demand` (sorted D), `b`, `kind`
(direct / bridge / start_join), and `arrival` (forward or reverse: the side that arrived last). The witness is the
prefix recipes, then any bridge recipes, then the reversed reverse steps, de-duplicated by result.

**Bridge rule.** For one pair (A, D), let M = D ∖ A and r be the bridge write budget.

- Skip when r < |M|.
- Otherwise call `decide(Query(A, M, M, limit), k = r − |M|)` (U2 from pool A).
- FEASIBLE: a meet of cost f + b + |witness|.
- INFEASIBLE: rules out only this pairing within the relaxed model. Count it as `certified_pair_miss` and
  never use it to exclude D or A.
- UNKNOWN (timeout): counted, proves nothing.
- Never combine values from two different prefixes, and never union labels.

## 3. Tiny exact mode (implemented; the certificate argument)

`bidir_exact(starts, goals, limit, cap, *, arm, join=2, bridge=2, schedule=(), limits=None) -> (writes|None, recipes, stats)`

The engine runs a layered BFS on both sides with complete recipe lists:

- forward: `forward_children`, every legal write;
- reverse: `target_pulse.all_recipes`;
- first-found de-duplication on each side, so every label sits at its minimal depth.

It expands the smaller frontier unless `schedule` forces the first steps.

**Certificate.** Let F and B be the fully expanded depths, and e the closure budget (`join` for start, 0 for meet,
`bridge` for bridge). Every solution of length L ≤ F + B + e is found. Split it as:

- the pool after its first min(F, L) writes, which is a forward label;
- the demand set after reversing its last min(B, ·) writes, which is a reverse label;
- the remaining ≤ e middle writes, found by U2 from that one pool.

The search therefore stops once best ≤ F + B + e + 1, or once the horizon reaches cap. An exhausted side counts as
horizon cap. The returned length is then the optimum.

**No certificate from an incomplete pool.** The large mode never claims a bound, and interrupted U2 decisions
inside the exact engine raise instead of being treated as misses.

## 4. Large-instance mode (implementer)

Finish, test and harden `bidir_construct` (draft in the file):

```
bidir_construct(p, arm="meet", seconds=2.0, seed=1, theta=4, cap=40, look=2, K=3, width=6,
                fwidth=8, fK=4, fdepth=24, bridge=2, bridge_seconds=0.02, stats=None) -> program | None
```

Requirements:

1. **Reverse side identical to `tf_construct(mode="beam")`.**
   - Same `Constructor(p, theta, cap, look=look, K=K)` and `calibrate()`.
   - Same `_children`, same `f = g + h(D)` ranking, same width doubling, same `complete` fallback on terminal
     labels.
   - With `arm="start"` the result must equal tf_beam's behaviour. Test it: on one real puzzle, run
     `bidir_construct(arm="start")` and `tf_construct(mode="beam")` with a node-equivalent budget. Either expose
     the beam loop's layer count, or compare the first beam run's best length with time stopped after the first
     run. The results must match.
2. **Forward side.**
   - A beam of concrete pools from the starts, expanded one layer per reverse layer, inside the same wall
     budget.
   - Children are writes z = x op y (legal: positive, exact division, ≤ limit) not yet in A, and only values
     demanded by at least one stored reverse label.
   - Children are ranked by how many stored labels demand them. Pools are ranked by covered demand per write.
   - Keep `fwidth` pools per layer, up to `fdepth` writes.
3. **Probing.** As in section 2, on arrival from both sides. Every new reverse label (every kept beam node, not
   only terminals) and every new pool is probed.
4. **Programs.**
   - A meet or bridge becomes `bd_mitm.complete(p, set(), pool_steps + bridge_steps + _fwd(node.steps))`.
   - Every program goes through `check_program` before it can become the incumbent.
   - Count `verified_direct`, `verified_bridge` and `verified_fallback`, plus `improved_by_direct` and
     `improved_by_bridge`: the incumbent got strictly shorter through a meet or bridge.
   - Record `best_source`.
5. **Equal total cost.** Forward expansion, indexing, failed probes, U2 bridge calls, `complete`/allocation and
   verification all run inside `seconds`. There is no work outside the deadline except the first calibration
   rollout, which is shared by all arms.
6. **Determinism.** No randomness beyond `seed`.

## 5. Bench arms (`scripts/bench_pulse.py`)

Add three arms next to `TF_ARMS`, using a factory like `_tf`, with `NEEDS` entries `santa.bidir_pulse`,
`santa.target_pulse` and `santa.bd_mitm`:

| arm | call |
|---|---|
| `bd2_start` | `bidir_construct(p, arm="start", seconds=seconds, seed=seed, stats=c)` |
| `bd2_meet` | `bidir_construct(p, arm="meet", ...)` |
| `bd2_bridge` | `bidir_construct(p, arm="bridge", bridge=2, ...)` |

Copy the stats counters into the bench row (`st.update`). Raise `RuntimeError("no bidirectional program")` when
the result is None. Example CLI:

```
PYTHONPATH=src python3 scripts/bench_pulse.py --set subsets/dev30.csv --arms baseline tf_beam bd2_start bd2_meet bd2_bridge --seconds 2 --workers 1 --seed 1 --out-dir submissions/pulse/m11_dev30
```

## 6. Tests (`tests/test_bidir_pulse.py`)

Existing tests, which must still pass unchanged:

- BFS match for all 3 arms on 5,430 cases;
- replayed witnesses;
- forward-label-arrives-last regression (`{2}→{8}`, schedule r, f) and reverse-arrives-last;
- single prefix, no union (`{2}→{1,4}` takes 2);
- owner regressions (`{4}→{12,16}` at limit 16 takes 2; F2 takes 3);
- bridge provenance;
- an interrupt raises `BudgetExceeded`;
- `forward_children`.

New tests for the large mode. Use a small synthetic `Puzzle` (e.g. starts (2, 3), targets (1000, 4097, 77777),
limit 100000) and one real puzzle when `data/puzzles.csv` exists (skip otherwise):

1. Each arm returns a program that passes `check_program`.
2. `arm="start"` performs no forward work: `forward_labels == 0`, `probes == 0`, `bridge_queries == 0`.
3. A forced meet test: build a case where a pool of the forward beam must contain a late reverse label. For
   example, targets whose reverse reductions end in values the forward beam produces first, or a unit test of
   the probe helper with hand-made labels. Assert `direct_meets ≥ 1`, `verified_direct ≥ 1` and the recorded
   arrival side.
4. A bridge test: a pair with |M| ≤ r yields `bridge_queries ≥ 1`; with r < |M| no query is made.
5. The deadline is respected within 0.3 s on the synthetic puzzle for `seconds=0.5`.

Run time for the whole file must stay under 60 s. All tests: `PYTHONPATH=src python3 -m pytest -q tests/`.

## 7. Counters and metrics recorded per run

| layer | metrics |
|---|---|
| Tiny | expansions; forward and reverse labels; probes; direct meets by arrival side; bridge/join meets; U2 queries, hits and certified pair misses; F and B; CPU (min of repeats); peak traced memory; definitive decisions per CPU second (`scripts/target_pulse_tiny.py --arms bd_start bd_meet bd_bridge`) |
| Large | the section 4 counters; `forward_labels`; `pools`; `reverse_labels`; `probes`; `direct_meets`; `meets_forward_arrival` / `meets_reverse_arrival`; `bridge_queries` / `hits` / `certified_pair_misses` / `unknown`; `meet_complete_fail`; `first_feasible_s`; `best_source`; plus bench's `cpu_seconds`, `wall_seconds` and `peak_bytes` |

The orchestrator reports:

- raw lengths on the **common valid IDs**, with missing and failed rows listed separately;
- paired W/T/L against `bd2_start` and `tf_beam`;
- unique wins of bridges over direct meets;
- portfolio savings, kept separate from the above;
- proved exclusions per CPU second (tiny mode only).

## 8. Constraints

- Use at most 1 process while the orchestrator develops in parallel. No benchmark runs beyond the unit tests.
- Commit on your own branch with `git -c user.name="Claude" -c user.email="noreply@anthropic.com" commit`.
  Messages end with the two attribution lines used on this branch. Put no model names in code or messages.
- Never push to `main`, merge, submit, use credentials or copy public notebook code.

## Implementer notes (large mode)

- **start arm == tf_beam.** The start arm performs no forward work and no label bookkeeping, calls `c.complete(n)` on
  terminal labels (the same routine and counters as tf_beam) and keeps the same `out_of_time()` call pattern. The test
  replaces `Constructor.out_of_time` by a call counter so both runs stop at the same point; results are identical
  programs (synthetic and `scored_0021`). Live arms add `out_of_time()` calls, so equal wall time is the comparison there.
- **Probe buckets.** A new D is bucketed by its rarest value over stored pools; a new pool A is probed against labels
  bucketed by max(D) with max(D) in A - S (as the spec says). Consequence: on forward arrival the bridge arm only
  considers labels whose max(D) is already in A; pairs with max(D) in M are reached only on reverse arrival.
- **Bridge on reverse arrival** takes the 4 pools covering the most of D, and needs |M| <= r. Pairs with r < |M| are
  skipped with no query; M empty is a direct meet, not a bridge. k = r - |M|.
- **Pruning of meets.** A meet is built into a program only if its distinct write count is below the incumbent
  length (`meet_pruned` counts the rest). It is a lower bound on the program length, so no improving meet is lost.
  `direct_meets` counts all D <= A meets found, `verified_*` only the programs that passed `check_program`.
- A meet program that fails `check_program` is counted (`meet_verify_fail`) and dropped rather than raised.
  `check_program` still guards every incumbent. Fallback programs go through `Constructor.complete`, as in tf_beam.
- `meets=` (optional list) receives the section 2 provenance per verified meet (prefix, f, demand, b = reverse cost
  g, kind, arrival, bridge writes, length). Counters stay plain numbers so `st.update` in bench works.
- `best_source` is the source of the final incumbent; `improved_by_*` counts strict improvements over the incumbent.
- Smoke run needed `--base` (no `submissions/v18.csv` in this worktree); the reviewer's run uses the real baseline.
