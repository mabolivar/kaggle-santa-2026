# D input digest vs sealed E handoff (owner 7841592672)

Lane D (frozen 1acecb8, `scripts/frontier_d.py`) started D_main at 13:19:12 UTC and ingested at 13:19:13 UTC.

What `read_e()` / `ingest()` reads:
- **Training labels** come only from `E_certified.jsonl` (train-split certificates, each re-replayed).
- **Split** comes from `E_split.json`.
- `E_transitions.jsonl` is opened only to count rows by split. No row is used for fitting.

The D log does not record a sha. The digest of the bytes D loaded is established by file identity in E's worktree:

| file | last modified (UTC) | sha256 now | sealed sha256 (E_handoff_seal.json @52a1d1c) | match |
|---|---|---|---|---|
| E_certified.jsonl (fitting input) | 12:28:44, before D's load | 9274df17…719762 | 9274df17…719762 | yes |
| E_split.json (parent split) | 11:31:49, before D's load | 89bbb887…f64736 | 89bbb887…f64736 | yes |
| E_transitions.jsonl (counts only) | 13:20:15, after D's load: rewritten with identical bytes | 78a23fb8…9782a2 | 78a23fb8…9782a2 | yes: the pre-drain commit 717f3e2 (12:40) already had sha 78a23fb8 |

- D logged 148 train / 47 eval transition rows. The sealed file has the same counts: train 28+120 = 148, eval 16+31 = 47.
- D also logged 66 certificates seen, 44 train-verified, 8 overlapping dropped, 0 rejected, and 148 train writes from certificates.
- **Verdict: MATCH.** All three files D read are identical to the sealed handoff and the original parent split. The 13:20:15 rewrite of E_transitions.jsonl produced the same sha as commit 717f3e2, which I checked with `git show 717f3e2:… | sha256sum`. Lane E's own record agrees: `E_D_input_check.json` @ frontier/e-pulse-tiers 333fa5a. Limitation: D did not hash its inputs at load, so this match rests on E-side hashes and mtimes plus D's logged counts. No claims are quarantined, and nothing was restarted.
