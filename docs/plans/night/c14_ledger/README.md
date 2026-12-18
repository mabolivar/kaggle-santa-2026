# c14 score ledger (exposed subset only)

The 14 exposed c14 IDs, consolidated per ID across the permitted artifacts:
- v19b, read through the sha-checked `read_v19b_rows`;
- the six banked rows (`artifacts/w4_banked/c14_strict_wins_v1.jsonl`, 4f43fca);
- night B, both seeds, both arms (R0 and the matched restart control), pre- and post-LNS.

For each ID the ledger keeps the shortest program that replays with `check_program`. If a new row only ties a pre-existing row, the pre-existing row is kept. Each entry records the program's sha256 and its provenance. Programs are stored for non-v19b rows; v19b rows are referenced by sha only.

Reproduce from the repo root, with `PYTHONPATH=src` and data present:

    python3 scripts/c14_score_ledger.py docs/plans/night/c14_ledger/c14_score_ledger.json

Totals: v19b 2,331; best pre-existing 2,311; best now 2,275.
- Saving vs v19b: 56.
- Incremental over pre-existing: 36. R0 rows contribute 26 (0494, 0968, 0447, 0759, 0996, 0275); restart-control rows contribute 10 (0751, 0516).
- No saving is counted twice.

This subtotal is selection over up to four runs per ID. It is not a method effect, a portfolio estimate or a verified full-portfolio claim. The other 986 rows were not opened.
