#!/bin/bash
cd /tmp/claude-0/s/919499637705/scratchpad/g2run
OUT=/home/user/wt3/fwd-impl/docs/plans/fwd_pulse/gate2
PYTHONPATH=src python3 scripts/fwd_pulse_gate.py --gate 2 --workers 3 --out $OUT > $OUT/stdout.log 2>&1
echo "exit=$?" >> $OUT/stdout.log
