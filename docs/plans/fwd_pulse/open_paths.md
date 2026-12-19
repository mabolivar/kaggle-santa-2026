# Open paths (updated 2026-12-18)

The objective is unchanged: reduce the verified portfolio from **151,941** (v19b) to **136,746** or less. No path has changed the portfolio yet.

Since 2026-12-18 the work is split into two branches, each with its own PR and its own session. Discussion of origin: PR #9.

| Workstream | Branch | Owns | Start here |
|---|---|---|---|
| **Exact forward Pulse** (engine, gates, ordering hook, warm start) | `feat/fwd-pulse` (PR #10) | `src/santa/fwd_pulse*.py`, `scripts/fwd_pulse_gate.py`, `docs/plans/fwd_pulse/`, forward Pulse plan (U1–U11) | `docs/plans/fwd_pulse/HANDOFF.md` |
| **DAgger with a Pulse expert** (labeller, features, ranker, DAgger loop) | `feat/pulse-dagger` (PR #11, stacked on `feat/fwd-pulse`) | DAgger plan, move-order plan (U2–U5), `docs/plans/pulse_dagger/`, new `src/santa/move_*.py`, `src/santa/relaxed_env.py`, `src/santa/dagger_pulse.py` | `docs/plans/pulse_dagger/HANDOFF.md` (on that branch) |

- **Interface between them:** the forward plan's section "Interface for the DAgger session".
- **Shared findings:** `docs/plans/fwd_pulse/gate1_analysis.md`, and `docs/plans/fwd_pulse/dagger_research.md`, which is read-only for both; the DAgger session copies anything it updates into its own folder.

## Other paths
- **Owner's Anytime Pulse plan** (warm start from saved programs; owner comment 7844216570). Planning only. The warm start is now forward Pulse U10 (`initial_program=`). Decide after gate 2.
- **Closed:**
  - Lane D: frozen DAgger pilot, "no advancement" (PR #1 comment 7845149937).
  - Lane E: Pulse tiers. Its 66 certificates are reused in gate 1.
