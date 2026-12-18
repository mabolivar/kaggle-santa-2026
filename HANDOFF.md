# Handoff: Santa 2026 ("The Elf Calculator") — state on 2026-12-16

Branch: `main` (fast-forwarded from `claude/pulse-policies`, which is kept and identical as of 2026-12-17). Start here, then `report/REPORT.md` (results table, rows 1–18).

## 1. Where we are

| | Score |
|---|---:|
| **Our best on Kaggle: v18** (ref 59980405) | **152,146** |
| Public best (merged notebooks) | ≈ 124,400 |
| Leaderboard top | ≈ 119,800 |
| Proven lower bounds | 26,898 trivial, ≈ 28.9–29.7k |

Today: v14 165,638 → v15 161,998 → v16 160,885 → v17 156,882 → v18 152,146.

v18 = per-puzzle minimum of: v17, DAgger π7 + 30 s LNS (`detlns_dagger2_vr128`, alone 160,961),
`split_beam` + 30 s LNS on all 634 puzzles with mean target bits ≥ 30, and 30 s PR + LNS on the other 366.

## 2. Restoring on a new machine

```bash
git clone https://github.com/mabolivar/kaggle-santa-2026 && cd kaggle-santa-2026 && git checkout main
pip install numpy numba kaggle        # plus anything in requirements/pyproject if present
mkdir -p data submissions
kaggle competitions download santa-2026 -p data && unzip data/*.zip -d data   # data/ is gitignored
tar xJf artifacts/submissions_v18_and_pools.tar.xz -C submissions          # v18 + per-policy pools
python scripts/merge_min.py /tmp/check.csv submissions/v18.csv            # re-verifies: 152146
```

- Kaggle credentials: create a **new** API token on the new machine (Kaggle settings). The token pasted earlier in
  chat should be expired. Never commit tokens.
- `data/` and `submissions/` are gitignored; the tarball in `artifacts/` holds what is needed to merge further.

## 3. How things run

- `scripts/solve.py --policies a,b --workers N --timeout T --out X.csv` (comma-separated policies; prints only at
  the end; `--timeout` must exceed the policy's own time, e.g. 75 for 30 s LNS policies, 90–120 for split_beam).
- `scripts/improve.py --inputs FULL.csv pool1.csv ... --method both --time 30 --workers N [--ids ...]` path
  relinking + value-set LNS from a pool; first input must cover every puzzle.
- `scripts/run_split_beam.py --lns 30 --shard k/4 --out submissions/split_beam_sk.csv` (resumable, per-shard
  `.jsonl`); merge with `--merge 'submissions/split_beam_s*.csv.jsonl'`.
- `scripts/merge_min.py OUT.csv IN1.csv IN2.csv ...` per-puzzle min, verifies every program, prints the score.
- Submit: `kaggle competitions submit santa-2026 -f submissions/vNN.csv -m "..."`; poll
  `kaggle competitions submissions santa-2026`. Always verify from disk first (one bad program rejects all).
- Policies are pluggable in `src/santa/policies.py` (`POLICIES` dict).
- LNS stops on wall-clock time: don't run more workers than free cores.

## 3a. Next version on hold: v19 candidate (not submitted)

`artifacts/v19_candidate.csv.xz` = per-puzzle min of v18 and the verified dev80 programs from the split_beam
portfolio (+30 s LNS) and from split_beam `ctg="h"` (+30 s LNS): **151,994** (−152 vs v18, 16 puzzles changed,
every program verified). Kept on hold by decision of 2026-12-17: no full runs for the portfolio or `ctg="h"`.
dev80 estimates of what full runs would add: portfolio −0.49% (≈ −0.7k), `ctg="h"` −0.52% (≈ −0.75k); see
`report/dev_subset.md` and `report/oracle_fixes.md`. The `ctg="h"` option is in `src/santa/split_beam.py`
(off by default).

## 3b. Evaluation set (main)

**dev80** (`subsets/dev80.csv`, 85 stratified puzzles with weights) is the main evaluation set for new
approaches: `scripts/eval_dev.py` gives an estimate of the full 1000-puzzle total (validated within 0.5% on 8
existing methods), the change vs v18, W/T/L and per-class changes. Protocol and results log:
`report/dev_subset.md`. Full runs only for methods that win on dev80.

## 4. What we learned (the reports, in reading order)

| Report | One-line takeaway |
|---|---|
| `report/REPORT.md` | All versions and scores |
| `report/public_notebooks.md` | How the public 124k was built (relay of methods over 4 weeks); ideas only, no public code/outputs used |
| `report/gap_analysis.md` | Our 30% gap is structural: Horner/radix chains vs balanced products of shared half-size helpers; registers ≤ 0.3% |
| `report/split_beam.md` | Balanced-split builder (lever 1): −10% vs v16 on 30 hard puzzles; pool size K = 128 is the lever; learned cost-to-go no gain |
| `report/direction_review.md` | Expert review: remaining gap is in the *basis* (which shared helpers exist); per-target moves exhausted; ≥ 20% unlikely with current direction alone |
| `report/dev_subset.md` | Stratified dev subsets (`subsets/dev80.csv`, `dev30.csv`) with weights; estimate full totals within 0.5% / 0.6%: use them to screen new approaches |
| `report/oracle_tests.md` | Witness-based behavioural test set for oracles: new oracle misses squaring and balanced splits from sparse pools |
| `report/oracle_fixes.md` | The four oracle fixes as split_beam options: tests fixed; dev80 best is `ctg="h"`, −1.05% raw (≥ 30 bits), −0.50% net vs v18 after LNS |
| `report/split_beam_lookahead.md` | Look-ahead across targets: neutral (−0.32%), likely because the pricing oracle is weak |
| `report/split_beam_portfolio.md` | Settings portfolio: −3.0% raw (min of 10) vs default; 3 settings chosen, full run not yet done |
| `report/dagger.md` | DAgger imitation learning: π7 −3.2% vs π4 after LNS; paused until a better teacher (split_beam cost) exists |
| `report/hub_fix.md` | Shortening the prefix before the first target: negative; big shared bases are good |
| `report/column_generation.md` | Dantzig–Wolfe by target: −0.12%, not worth a full run |
| `report/distance_oracle.md` | Radix oracle h: not better than bits as a beam guide; ranks well in the oracle tests with rich pools |
| `report/path_relinking.md`, `report/star_match.md`, `report/bisect_order.md`, `report/darp_imitation.md` | Earlier explorations |

## 5. Open ideas, ranked (most were on hold at handoff)

1. **Oracle fixes in split_beam — done (2026-12-17, `report/oracle_fixes.md`).**
   - Options `sq`, `ladder`, `sparse` and `ctg="h"|"minh"` (defaults unchanged) fix every targeted oracle-test
     failure: squaring 0 → 100%, sparse bal2 8 → 96%, rank agreement 0.64 → 0.94.
   - On dev80, only `ctg="h"` clears the 1% bar vs raw default split_beam, and narrowly: −1.05% raw on the ≥ 30-bit
     puzzles, −0.99% on all 85. The combination sq+ladder+h does not clear it (−0.96%).
   - h + 30 s LNS on the 10 changed puzzles gives −0.52% vs v18 (control −0.02%), ≈ −0.75k on the full set.
   - A full run with `--ctg h` costs ≈ 2.5 CPU-h; it is not started, and the command is in the report.
   - Keep h as the pricing for look-ahead (idea 2).
2. **Retry look-ahead across targets** once the oracle prices other targets well (public got −2.8% from it).
3. **split_beam settings portfolio — DROPPED (2026-12-17)**: on dev80 it gave only −0.49% vs v18 (control −0.02%), ≈ −0.7k on the full set, not worth ≈ 10 CPU-h. Original notes: (`report/split_beam_portfolio.md`): min over 10 raw runs
   −3.0% vs default on 30 hard puzzles; chosen extra settings `learned`, `w16_p4`, `K112_b5` (≈ −2.8% raw;
   expect ≈ −1% to −2% vs v18 after LNS, i.e. ≈ −1.3k to −2.6k). About 10–15 CPU-h raw for 634 puzzles:
   ```
   export NUMBA_NUM_THREADS=1 OMP_NUM_THREADS=1   # one process per shard k = 0..3
   python scripts/run_split_beam.py --lns 0 --ctg learned --shard $k/4 --out submissions/sb_learned_s$k.csv
   python scripts/run_split_beam.py --lns 0 --kw 'width=16,pwidth=4' --shard $k/4 --out submissions/sb_w16_s$k.csv
   python scripts/run_split_beam.py --lns 0 --kw 'K=(112,96),beta=5.0' --shard $k/4 --out submissions/sb_k112_s$k.csv
   python scripts/run_split_beam.py --merge 'submissions/sb_learned_s*.csv.jsonl' --out submissions/sb_learned.csv  # etc.
   ```
   Then per-puzzle min against v18 (`scripts/merge_min.py`), 30 s LNS on the puzzles that changed
   (`scripts/improve.py --ids ...`), merge again, verify, submit if < 152,146.
4. **Multi-target ruin & recreate** with split_beam as repair (3–6 targets jointly); 1–4% expected.
5. **Deliberate shared helpers** in split_beam (choose a helper by how many remaining targets it brings within
   half their bits).
6. **Relation-first construction** for shared/mixed puzzles (planted `q·t − p·u = small` relations; 28% of
   non-independent targets).
7. **Recombination across programs** (CP-SAT/MILP over the union of recipes) — a large part of the public ladder.
8. **DAgger with split_beam cost as teacher.**

User's preferences: keep things simple; pluggable policies; use an advisor; orchestrate sub-agents in parallel;
submit whenever a verified merge beats the current best; report intermediate results.

## 6. Archived working files

`research/scratchpad/` holds the analysis and experiment scripts plus small result files from the session's
scratchpad (gap analysis, DAgger rounds, split_beam runs, direction review probes, hub fix, colgen, distance
oracle, MITM, pulse prototypes…). Paths inside them may still point at `/tmp/claude-0/.../scratchpad/`; adjust
when re-running. Deliberately **not** archived: public notebook sources/text and the decoded public solution
file (ground rule: ideas only), paper text extracts, and large intermediate data (> 1 MB).

## 7. Pending: the split_beam portfolio full run

**What it is.** `split_beam` (the balanced-split builder) is a deterministic search whose result depends on its
settings. Different settings find different programs for the same puzzle, and no setting wins everywhere: on 30
hard test puzzles the default setting was the best of 10 settings on only 2 puzzles. A *portfolio* runs several
settings and keeps, per puzzle, the shortest verified program. The "full run" is that portfolio applied to all
634 puzzles with mean target bits ≥ 30 (the ones where split_beam beats our other methods), not just the 30 test
puzzles.

**Settings in the portfolio** (chosen greedily by how much each lowers the per-puzzle minimum on the test set;
the default setting is already in v18):

| setting | change from default | raw vs default (30 puzzles) |
|---|---|---:|
| `w16_p4` | beam width 16, pricing width 4 | −1.4% |
| `learned` | learned cost-to-go instead of bits(r)/β | −1.1% |
| `K112_b5` | pool K = 112 (96 fallback), β = 5 | −0.7% |
| default + these three, per-puzzle min | | −2.8% |

**Expected effect.** About −1% to −2% on those puzzles once compared with v18 (which already has 30 s LNS on top
of default split_beam): roughly −1.3k to −2.6k on 152,146. The −2.8% is optimistic because the settings were
selected on the same 30 puzzles.

**Status: dropped 2026-12-17** after the dev80 check (−0.49% vs v18; see `report/dev_subset.md`). Partial full-run outputs `submissions/sb_*` (≈ 25%) were not merged.

**Cost.** About 10–15 CPU-hours raw (≈ 28 + 40 + 18 s per puzzle), plus ≈ 0.5 CPU-hour of LNS per 60 changed
puzzles. Not started (as of 2026-12-17).

**Procedure** (commands in §5, item 3): run the three settings without LNS in 4 shards each
(`scripts/run_split_beam.py`, resumable); merge each setting's shards; per-puzzle min against v18
(`scripts/merge_min.py`); 30 s LNS (`scripts/improve.py --ids ...`) on the puzzles whose program changed; merge
again, verify every program, submit if the total is below 152,146, add a row to `report/REPORT.md`.
