#!/bin/bash
cd /home/user/wt3/fwd-impl
for id in practice_0010@124 practice_0200@122 practice_0103 practice_0118@33 practice_0076@297 practice_0090@145 practice_0187@188 practice_0032@121 practice_0030@127 practice_0002@230; do
  safe=${id//@/_}
  ( ulimit -v 12000000; PYTHONPATH=src python3 scripts/fwd_pulse_gate.py --gate 1 --workers 1 --ids "$id" --out docs/plans/fwd_pulse/gate1_rerun/$safe ) > docs/plans/fwd_pulse/gate1_rerun/$safe.log 2>&1
  echo "$id exit=$?" >> docs/plans/fwd_pulse/gate1_rerun/exits.txt
done
echo done >> docs/plans/fwd_pulse/gate1_rerun/exits.txt
