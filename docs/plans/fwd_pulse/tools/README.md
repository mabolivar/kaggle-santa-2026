# Verification and run scripts used for forward Pulse

Run them from the repo root unless a script says otherwise. They put `src/`, `tests/` or `scripts/` on `sys.path` themselves.

| Script | What it does | Result so far |
|---|---|---|
| `stress.py` | 240 s of random relaxed instances (limit 12–40) against brute force (`tests/pulse_reference.py`) under 4 engine settings, uncapped and with a 0.002 s cap | 7,052 checks, 0 bad (pre-U8 engine) |
| `forced.py` | BFS check that a write producing a missing target keeps the optimum, V*(S) = 1 + V*(S ∪ {t}), over the tiny universe (values 1..10) | 16,694 checks, 0 bad |
| `memdiag.py` | Memory diagnostic on practice_0076@297: engine structure sizes and RSS at 10, 30 and 60 s | Growth came from heap pushes, not the dominance store or LB table |
| `memcmp.py` | Bytes per queued state, pre-U8 against U8 engine, on a synthetic case with 30 starts. Usage: `python3 memcmp.py <path to old fwd_pulse.py>` (from `git show 3eb060e:src/santa/fwd_pulse.py`) | About 2,010 B against 383 B |
| `rerun.sh` | Gate 1 rerun of the 10 certificates lost to the out-of-memory kill, one at a time under `ulimit -v 12000000` | `../gate1_rerun/` |
| `rerun_u8.sh` | U8 rerun of the 5 unfinished certificates | `../gate1_u8/` |

**Lesson: run long jobs from a frozen export.**
- Make the export with `git archive <sha> | tar -x -C <dir>`, then copy in `data/practice_puzzles.csv`.
- The first rerun read the working tree. A harness edit made mid-run broke its last 2 jobs.
- `rerun_u8.sh` runs from an export of f67bd99. Its paths point at the original session's scratchpad, so edit them before reuse.
