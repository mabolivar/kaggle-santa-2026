#!/bin/bash
cd /tmp/claude-0/s/919499637705/scratchpad/u8run
PYTHONPATH=src python3 scripts/fwd_pulse_gate.py --gate 1 --workers 1 --mem-gb 11 \
  --ids practice_0090@145,practice_0187@188,practice_0032@121,practice_0030@127,practice_0002@230 \
  --out /home/user/wt3/fwd-impl/docs/plans/fwd_pulse/gate1_u8 > /home/user/wt3/fwd-impl/docs/plans/fwd_pulse/gate1_u8/stdout.log 2>&1
echo "exit=$?" >> /home/user/wt3/fwd-impl/docs/plans/fwd_pulse/gate1_u8/stdout.log
