#!/bin/bash
cd /tmp/claude-0/s/919499637705/scratchpad/a12run
OUT=/home/user/wt3/fwd-impl/docs/plans/fwd_pulse/a1a2
python3 scripts/a1a2_run.py --workers 3 --out $OUT > $OUT/stdout.log 2>&1
echo "exit=$?" >> $OUT/stdout.log
