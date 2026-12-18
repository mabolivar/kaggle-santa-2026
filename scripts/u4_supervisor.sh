#!/bin/bash
# U4 step-2 supervisor: one worker per claimed core; polls claim_core every 150 s while unstarted
# parents remain and a parent could still be admitted (15:25 UTC = 15:40 minus 15 min projection).
cd /home/user/wt3/dU
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMBA_NUM_THREADS=1
LOCKS=/home/user/wt3/queue/locks/santa-pr1-dec18-am-v1/parents
PARENTS="0075 0158 0111 0094 0046 0059 0007 0060 0012"
worker() {  # $1 = core
  taskset -c "$1" python3 scripts/u4_larger_cuts.py run --core "$1" >> docs/plans/dec18/U4_run_core$1.log 2>&1
  python3 /home/user/wt3/queue/claim_core.py release "$1"
  echo "$(date -u +%FT%TZ) released core $1" >> docs/plans/dec18/U4_supervisor.log
}
if [ -n "$1" ]; then worker "$1" & fi
while true; do
  sleep 150
  left=0; for p in $PARENTS; do [ -e "$LOCKS/U4_practice_$p.lock" ] || left=$((left+1)); done
  [ "$left" -le 1 ] && break        # remaining parent (if any) is picked up by a running worker
  [ "$(date -u +%H%M)" -ge 1525 ] && break
  c=$(python3 /home/user/wt3/queue/claim_core.py claim U4)
  if [ "$c" != "none" ]; then
    echo "$(date -u +%FT%TZ) claimed core $c" >> docs/plans/dec18/U4_supervisor.log
    worker "$c" &
  fi
done
wait
echo "$(date -u +%FT%TZ) supervisor done" >> docs/plans/dec18/U4_supervisor.log
