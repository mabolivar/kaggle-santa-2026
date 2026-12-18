# Wave 5 brief (shared by G, T and L)

Directive: `docs/plans/wave5/owner-comment-7825425961.md` (and the regret note 7825185199). Frozen manifest:
`docs/plans/w5_manifest.json`. Base: `wave5/integration`. Objective, fixed: 151,941 -> <= 136,746.

## Shared interface (do not reimplement)
`src/santa/w5_contract.py` (coordinator-owned, v1):
- `State` (immutable, value-level; `rewind` = keep the parent object), `root_state`, `apply`, `check_plan`,
  `is_alternative_shape`, `content_key` (THE join key), `state_key`.
- `Plan` / `make_plan(writes, kind, source, covers, meta)`. Kinds: baseline, joint, independent, fallback,
  terminal, stress.
- `builder_step(state)`: the unchanged builder's next commitment (one `split_beam.construct(K=128)` iteration).
  Looping it from the root reproduces every frozen incumbent sha.
- `Completion().complete(state)`: builder completion. `finish(puzzle, state)`: common allocator plus
  `check_program`.
- `make_record('decision' | 'label' | 'program', ...)`, `dumps`, `loads`.
- Role protocols: `Generator.propose(state, caps)`, `Teacher.label(state, plans, caps)`,
  `Student.scores(state, plans)`.

`src/santa/w5_loop.py` (coordinator-owned):
- `checked_menu` enforces: baseline present, legal plans, shapes, `menu_max`.
- `decide`, `run_episode`, `correct` (teacher at the pre-decision state and at the actual successor, rewind,
  both branches completed and replayed).

`src/santa/w5_stubs.py`: StubGenerator, StubStudent, RolloutTeacher. Replace them through the same interfaces.
`tests/test_w5_contract.py` must stay green on your branch.

Need a contract change? Message the coordinator. Do not edit `w5_contract.py`, `w5_loop.py` or `w5_stubs.py`
yourself.

## Ownership and stems
| Worker | Branch | Worktree | Stem | Lane |
|---|---|---|---|---|
| G | `wave5/generate` | `/home/user/wt3/w5g` | `w5_generate` | `taskset -c 1` |
| T | `wave5/teacher` | `/home/user/wt3/w5t` | `w5_teacher` | `taskset -c 2` (+ `flock -n /home/user/wt3/bench2.lock` for timed runs) |
| L | `wave5/learn` | `/home/user/wt3/w5l` | `w5_learn` | `taskset -c 3` (+ `flock -n /home/user/wt3/bench3.lock`) |

Each worker owns only:
- `src/santa/<stem>*.py`, `scripts/<stem>*.py`, `tests/test_<stem>*.py`;
- `docs/plans/<stem>-results.md`, `docs/plans/<stem>-data/`, `docs/plans/w5_exchange/<stem>/`.

## Data rules
- Train only on the 24 practice_train parents of `w4_manifest.json`. Split: fit (16) and dev_eval (8) from
  `w5_manifest.json`. Fit models on fit parents only.
- Synthetic fixtures must come from the train fraction of `w4_contract.synthetic_split`. Wave 4 T tiny release
  v1 is also allowed.
- **Sealed:** practice_val_once, every scored puzzle (do not open `data/puzzles.csv`), v19b and anything derived
  from it, reserved IDs, the 40 exposed IDs, fresh IDs.
- Never substitute a cached incumbent window for a student state. Menus come from the actual state, every step.

## CPU
- Use `OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src`. Run one process at a
  time on your lane.
- Hard cap 1,800 process-CPU s per worker, with 15% held back for verification. No transfers or extensions.
- Ledger every run, including failures and warm-ups, in `docs/plans/<stem>-data/ledger.jsonl`.
- Measured costs:
  - builder full construct: 3–10 CPU-s on hard parents;
  - stepwise baseline loop with menus: about 13 CPU-s (0120);
  - one rollout: about 4–6 CPU-s;
  - stub correction (8 rollouts + 2 branches): about 50 CPU-s (0120).
- Plan within these costs. Prefer exact proofs on tractable groups and cache by `state_key` / `content_key`.

## Git
- Commit and push to your branch only. Never push to main, never merge the PR, never post on GitHub.
- To pick up interface updates, merge `origin/wave5/integration`; never merge other workers' branches.
- Each commit message ends with your session's attribution trailer.
- No default changes, no submissions, no Kaggle calls, no paid LLM calls. Do not overwrite existing weights
  files.

## Communication
Message the coordinator (SendMessage to `main`) when any of these happens:
1. your first interface release (branch, commit, how to import);
2. any blocker (an interface mismatch is an engineering blocker, never a result);
3. completion.

## Final report must contain
- Branch and head.
- Commands run, tests run, CPU ledger total.
- Results with denominators, failures by stage, proof scope, negative evidence.
- A continue / redesign / stop recommendation for your mechanism.
