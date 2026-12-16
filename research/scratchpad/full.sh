cd /home/user/kaggle-santa-2026
for s in 0 250 500 750; do
  nice python3 scripts/solve.py --puzzles data/puzzles.csv --policies learned_v2_vr128,p5_vr128 --workers 1 --timeout 180 --start $s --limit 250 --out submissions/vr128_c$s.csv > submissions/vr128_c$s.log 2>&1
done
echo ALLDONE > submissions/vr128_done.flag
