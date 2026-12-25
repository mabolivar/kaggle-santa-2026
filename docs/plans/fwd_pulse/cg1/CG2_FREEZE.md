# CG-2 on practice_0030: frozen before stage A (owner comment 7875831193)

**Code (this commit):**
- `src/santa/cg2_owner.py`: the owner-piece master, decode and control-only generator. Its docstring is the specification.
- `scripts/cg2_run.py`: one stage per process.

**Settings:** `cg2_freeze.json`.
- Control: SHA-256 from the archive blob 2cd5d167… at 59b8e28; 113 writes.
- CP-SAT: seed 1, 1 worker, hinted with the incumbent.
- Hubs added in batches of 150; 60 s per master solve.
- Hub production: ≤ 2 helpers, 0.05 s per oracle call.
- Stop at ≤ 111 or the cap.

**Tie-breaks:**
- fixed (B): hubs by number of consumers descending, then value ascending.
- adaptive (C): sum of LP cover duals descending, then value ascending.

**CPU caps:** A 600 s, B 1,200 s, C 1,200 s. Process CPU is enforced by the code, with a setrlimit backstop. Each stage runs single-threaded in its own process.

**Isolation:**
- Stage A alone reads the reference (archived LNS output, hash-checked).
- B and C load only the puzzle and the control. No reference-derived constant, recipe, ranking, hint, cache or output flows into them.
- C runs only if B succeeds.

**Deadline:** compute ends by 00:15 UTC Dec 20; report by 00:30.
