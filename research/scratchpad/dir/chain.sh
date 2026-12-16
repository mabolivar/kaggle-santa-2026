cd /home/user/kaggle-santa-2026
nice -n 19 python3 scripts/decompose.py /tmp/claude-0/s/919499637705/scratchpad/dir/dec30.json /tmp/claude-0/s/919499637705/scratchpad/sb/subset.json v16=submissions/v16.csv sb_raw=/tmp/claude-0/s/919499637705/scratchpad/sb/rL.json.progs sb_lns=/tmp/claude-0/s/919499637705/scratchpad/sb/rL.json.progs:_lns > /tmp/claude-0/s/919499637705/scratchpad/dir/dec30.log 2>&1
nice -n 19 python3 scripts/decompose.py /tmp/claude-0/s/919499637705/scratchpad/dir/dec_other.json /tmp/claude-0/s/919499637705/scratchpad/dir/other40.json v17=submissions/v17.csv > /tmp/claude-0/s/919499637705/scratchpad/dir/dec_other.log 2>&1
nice -n 19 python3 /tmp/claude-0/s/919499637705/scratchpad/dir/sqrtprobe.py 80 > /tmp/claude-0/s/919499637705/scratchpad/dir/sqrt.log 2>&1
