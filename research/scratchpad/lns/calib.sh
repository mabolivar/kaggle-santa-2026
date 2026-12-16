cd /home/user/kaggle-santa-2026
for T in 10 30 60; do
  nice python3 scripts/improve.py --inputs submissions/v11_pr.csv --out /tmp/claude-0/s/919499637705/scratchpad/lns/cal_both_$T.csv --time $T --workers 1 --method both --ids scored_0842 scored_0464 scored_0055 scored_0657 scored_0924 scored_0835 scored_0141 scored_0843 scored_0705 scored_0936 scored_0789 scored_0520 scored_0482 scored_0454 scored_0552 scored_0075 > /tmp/claude-0/s/919499637705/scratchpad/lns/cal_both_$T.log 2>&1
done
echo DONE > /tmp/claude-0/s/919499637705/scratchpad/lns/calib.done
