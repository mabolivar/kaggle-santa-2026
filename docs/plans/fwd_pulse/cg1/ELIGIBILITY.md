# CG-1: eligibility of the 24 larger control witnesses (owner comment 7872764699)

**Question:** are at least 12 of the larger unchanged control witnesses retained with hashes and explicitly permitted for development under the frozen exclusions?

**Answer: retained, but not with output hashes, and permission is unclear. So stop here, as the owner instructed.** This answer uses existing records only; nothing was run or regenerated.

## Retained

- **Rows:** `confirm/run/results.jsonl` has 24 `ctrl` rows, one per ID, practice_0002 … practice_0035. Each holds the full output `program`, `before`/`after`, `input_sha` (the hash of the shared A start), seed 1 and worker CPU.
- **Run record:** in-run stops on replay, input and budget failures did not trigger. The VERDICT records 0 breaches.
- **File integrity:** committed at 59b8e28, git blob 2cd5d1677ea5afad57b81e997e6d09051280e68a, unchanged since.
- **Not recorded:** no per-row hash of the output program. Integrity rests on the git blob only.

## Permission for development: not explicit

- **Why the IDs were chosen:** for confirmation only. Owner 7859605948 calls them "eligible nontrivial development practice parents". APPROVAL.md freezes them as rank_manifest `train_pool` − sealed sources − 12-ID panel − family tiny.
- **No reuse permission:** no owner comment or approval record permits reusing the confirmation outputs as parents for new development.
- **Possible U17 conflict:** owner 7867008059 reserves "the 12 longest eligible development IDs outside the triplets … for U17 first … Keep these outcomes sealed". That reservation predates these outputs and is unresolved, since U17 is blocked and the owner has not picked option (a), (b) or (c).
- **Allowlist discrepancy:** `scripts/confirm_run.py eligible()` did not apply the gate manifest allowlist. By a simple parse of `fwd_pulse/manifest.json` `allowed_ids`, only 9 of the 24 IDs appear there. The U14 manifest said the non-triplet allowlisted IDs are 14 tiny ones. I have not reconciled the two readings.

## Correction and owner decision (comment 7872813238)

**My "9 of 24 in the allowlist" was a parsing error.** I stripped the `@` suffix from entries such as `practice_0002@230`. Those entries are Gate 1 certificates, not whole-parent authorizations; the suffix must never be stripped for eligibility.

**Exact matching agrees with the U14 manifest.** The manifest has 26 bare practice IDs. In the range 0002–0035 the only bare entries are 0006 and 0024, and the confirmation protocol excluded both. So **0 of the 24 control parents are whole-parent eligible under the current gate.**

**Decision:**
- Stop at design. The U17 reservation and all exclusions stay in place.
- No substitute panel, regeneration, implementation, tests or scored access. The hybrid recommendation stands.

**Narrowest future option (not dispatched):**
- An explicit owner amendment for a separate CG-1 allowlist covering development-only reuse of archived unchanged controls, with U17 reservations and protected IDs excluded first.
- The screen stays blocked if fewer than 12 eligible large parents remain.
- Before any authorized experiment: pin the archive blob and the exact IDs, hash each serialized control output individually, and require physical replay.
