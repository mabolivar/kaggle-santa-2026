#!/usr/bin/env bash
# Usage: scripts/w6_t2_ledgered.sh "<label>" cmd args...   Runs cmd pinned to core 3 and appends its process CPU
# (children user+sys) to docs/plans/w6_t2/ledger.jsonl.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LABEL="$1"; shift
export PYTHONPATH="$ROOT/src" OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMBA_NUM_THREADS=1
python3 - "$LABEL" "$ROOT/docs/plans/w6_t2/ledger.jsonl" "$@" <<'PY'
import json, resource, subprocess, sys
label, ledger, cmd = sys.argv[1], sys.argv[2], sys.argv[3:]
rc = subprocess.call(["taskset", "-c", "3"] + cmd)
ru = resource.getrusage(resource.RUSAGE_CHILDREN)
cpu = round(ru.ru_utime + ru.ru_stime, 3)
with open(ledger, "a") as f:
    f.write(json.dumps({"label": label, "cpu_s": cpu, "rc": rc}) + "\n")
print(f"[ledger] {label}: {cpu} CPU-s rc={rc}", file=sys.stderr)
sys.exit(rc)
PY
