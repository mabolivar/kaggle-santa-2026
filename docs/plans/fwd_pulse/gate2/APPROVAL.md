# Gate 2 run record

- **Approved** by the user in chat on 2026-12-18 ("Go for gate 2").
- **Scope:** the 12 practice parents in `manifest.json` × arms P, B and B+L × 300 s CPU each. Ceiling 3.0 CPU-h.
- **Code:** frozen export of `feat/fwd-pulse` at fb9a10e (U8 engine), run with `--workers 3` on 4 cores.
- **Known limit:** the beam and LNS arms budget by wall-clock time, so running 3 workers on 4 cores can cost them a little CPU.
