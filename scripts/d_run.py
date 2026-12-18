"""Lane D runner: run a command on core 0 at idle priority with a 3 GiB address-space cap, single
threads and PYTHONHASHSEED=0, and append its process CPU (children user+sys) to D_ledger.jsonl.
Usage: python scripts/d_run.py LABEL -- cmd args..."""
import datetime as dt
import json
import os
import resource
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "docs/plans/frontier/D_ledger.jsonl"


def main():
    label = sys.argv[1]
    cmd = sys.argv[sys.argv.index("--") + 1:]
    env = dict(os.environ, PYTHONHASHSEED="0", PYTHONPATH=str(ROOT / "src"))
    for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS",
              "VECLIB_MAXIMUM_THREADS", "NUMBA_NUM_THREADS", "BLIS_NUM_THREADS"):
        env[k] = "1"
    full = ["taskset", "-c", "0", "chrt", "--idle", "0", "prlimit", "--as=3221225472"] + cmd
    t0 = dt.datetime.now(dt.timezone.utc)
    rc = subprocess.call(full, env=env, cwd=ROOT)
    ru = resource.getrusage(resource.RUSAGE_CHILDREN)
    row = dict(label=label, start=t0.isoformat(timespec="seconds"),
               end=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
               cpu_s=round(ru.ru_utime + ru.ru_stime, 3), rc=rc, cmd=" ".join(cmd)[:300])
    with open(LEDGER, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(json.dumps(row), file=sys.stderr)
    sys.exit(rc)


if __name__ == "__main__":
    main()
