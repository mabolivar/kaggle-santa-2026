# Long programs: shortest of 4 wide builds, 41 s of cooling (equal-time test, RESULTS.md).
# Production queue after the 48-puzzle test (order: writes saved per CPU hour). Safe to restart: finished batches are skipped. dag_prod.sh START.csv DIR
set -e
S=$1; O=$2; W=/home/user/wt3/dag/w_es1; mkdir -p $O; [ -e $O/start.csv ] || cp $S $O/start.csv
python3 scripts/dag_prod.py $O/start.csv $O/a3 $W 135 15 3 190 999; echo "== long, seed 3 done $(date -u +%H:%M)"
python3 scripts/dag_prod.py $O/a3/best.csv $O/a4 $W 41 15 4 190 999 32 24 4; echo "== long, seed 4 done $(date -u +%H:%M)"
python3 scripts/own_run.py $O/a4/best.csv $O/b 300 21 32 130 190; echo "== medium done $(date -u +%H:%M)"
python3 scripts/dag_prod.py $O/b/best.csv $O/c3 $W 135 15 3 60 130; echo "== short, seed 3 done $(date -u +%H:%M)"
python3 scripts/dag_prod.py $O/c3/best.csv $O/c4 $W 135 15 4 60 130; echo "== short, seed 4 done $(date -u +%H:%M)"
python3 scripts/dag_prod.py $O/c4/best.csv $O/a5 $W 41 15 5 190 999 32 24 4; echo "== long, seed 5 done $(date -u +%H:%M)"
