# U14–U17 handoff: eligible artifacts, operator coverage, proposed manifest

**Source and scope.**
- Owner comment 7867008059 on #1, saved in `../owner_comments/`.
- Planning only. No compute was run for this document. Donors were replayed with `check_program`, a few CPU-s of verification.
- The frozen production pass and its closeout are untouched.

## 1. Eligible IDs
| Set | Count | Note |
|---|---|---|
| Practice puzzles | 200 | `data/practice_puzzles.csv` |
| Sealed (val_once, val_pool, reserved and other protected sources in the manifest) | 48 | excluded |
| Not sealed | 152 | |
| Not sealed **and** in the gate manifest allowlist (`fwd_pulse/manifest`) | **26** | the only IDs the current harnesses accept |

The other 126 non-sealed practice IDs have no archived whole-program donors on any branch. The only exception is one row, `practice_0038` (not allowlisted), on `night/r0-portfolio`.

## 2. Archived donors (all replayed, 0 invalid)
Donors are distinct whole-program artifacts per ID, deduplicated by program hash. Sources: gate 1/2, A1/A2, early join, three-arm, LNS screen and E_certified, all on `feat/fwd-pulse`.

| Cohort | IDs | Distinct donors | B (shortest valid donor) |
|---|---|---|---|
| **12 archived triplets** (gate 2 parents) | 0006, 0024, 0114, 0116, 0118, 0136, 0146, 0159, 0166, 0170, 0186, 0198 | 10–13 each | 21, 25, 37, 56, 29, 38, 33, 24, 31, 23, 104, 30 (Σ 451) |
| Other eligible IDs | 14 tiny gate 1 IDs (0039, 0051, 0072, 0103, 0056, 0175, 0050, 0047, 0123, 0128, 0172, 0174, 0098, 0140) | 1–2 each | 1–6 writes each |

## 3. Shortages, reported without substitution
- **Larger development cohort (U14 step 1):** none available. All 14 non-triplet eligible IDs have B ≤ 6, so none is larger than the triplets.
- **U17 reservation** (12 longest eligible development IDs outside the triplets, with a common valid start and ≥ 2 distinct donors): only 9 IDs have 2 donors, and all have B ≤ 6. **U17 is blocked as specified.**
- **Ways to unblock, each needing an owner decision:**
  - (a) allowlist more of the 126 non-sealed practice IDs and create donors online, with the cost charged or the result labeled archive-only;
  - (b) accept a U17 cohort drawn from the triplets, which the plan currently forbids;
  - (c) run U14–U16 on the 12 triplets only and leave U17 blocked.

## 4. Operator coverage today (what current repair can already generate)
| Operator | What it changes | Shared producer with ≥ 2 consumers? |
|---|---|---|
| `value_lns` | cuts 1–2 nodes plus their private cone; regrows each lost value from D with ≤ 3 new values (b0 x∘d; b1 P1∘d; b2 chain or meet-in-the-middle; b3) | **No.** The cut covers only private cones, so a hub with several users is never cut. Each consumer is re-derived separately; joint changes to producer and consumers are not proposed. |
| `value_lns_sq` | adds nearby-square and target-sum repairs inside regrow | same limit |
| `hub_fix` | re-roots an over-built hub prefix and rebuilds greedily | yes, but rebuilds the whole remainder, not a local joint change |
| `p4_hub_share`, `shared_helpers` (U4), `recipes_b`, `early_join` | construction-time shared helpers, joins and recipes | construction only, not repair of a donor |
| `w4_joint`, `pulse_union`, `rank_groups` | exact union selection over fixed alternative lists in a window, with replayable splices | closest to DJ/GJ; windows are contiguous blocks |
| `path_relinking` | recombines definitions between programs of the same puzzle | donor operations (DG supply) |
| `polish` | dead-write removal and peephole | no |
| `rank_physical`, `virtual_registers` | peak-live and allocation diagnostics | measures P vs V |

**Gap relevant to U14 step 3:** nothing in production repair changes a multi-consumer producer *and* its consumers together. `w4_joint` and `pulse_union` select jointly, but only over fixed alternative lists inside contiguous windows.

## 5. Proposed manifest (frozen before any outcome)
- **IDs:** the 12 triplets only, as the sole cohort; the larger cohort is empty (§3).
- **Inputs:**
  - the `practice_puzzles.csv` sha256 checked by `fwd_pulse_gate.check_inputs`;
  - a donor manifest of (id, program hash, source file, B), produced at freeze time from the files in §2;
  - B = the shortest replay-valid donor.
- **Exclusions:** all sealed sources; no held-out, teacher-evaluation or scored data.
- **Seed:** 1. **Commit:** the freeze commit, recorded at launch.
- **Budgets** (separately authorized practice window): U14 at 10 CPU-s per ID, 120 CPU-s; U15–U16 at 60 CPU-s per ID in 4 × 15 s cells, 720 CPU-s. U17 is blocked (§3).
- **Local stop and reporting:** as in 7867008059.
