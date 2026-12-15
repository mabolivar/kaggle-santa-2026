# kaggle-santa-2026

Solver for the Kaggle [Santa 2026](https://www.kaggle.com/competitions/santa-2026) competition (Elf Calculator: build the target numbers with as few `+ - * /` instructions as possible).

See [`report/REPORT.md`](report/REPORT.md) for the problem summary, method and results log.

## Quick start

```bash
pip install "kaggle>=1.8.0" pandas numpy numba
# Kaggle API token: https://www.kaggle.com/settings -> API Tokens
#   export KAGGLE_API_TOKEN=KGAT_...   (or save it to ~/.kaggle/access_token)
kaggle competitions download santa-2026 -p data && unzip -o data/santa-2026.zip -d data

# evaluate on the labelled practice set
python scripts/solve.py --puzzles data/practice_puzzles.csv

# build + verify a submission for the scored puzzles
python scripts/solve.py --puzzles data/puzzles.csv --keep-best data/sample_submission.csv --out submissions/v1.csv

# submit
kaggle competitions submit santa-2026 -f submissions/v1.csv -m "v1 greedy mixed-radix"
```

## Adding a policy

A policy is a function `Puzzle -> Program`. Register it in `src/santa/policies.py`.
`scripts/solve.py` runs every registered policy on each puzzle (or the ones named with `--policies a,b`), keeps the shortest valid program, and reports how many puzzles each policy won.

`scripts/solve.py` replays every program with `src/santa/verify.py` before writing, so a written CSV is valid.
