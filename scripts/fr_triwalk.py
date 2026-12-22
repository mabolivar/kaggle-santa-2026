"""Run the public triwalk engine (goodpjw2008, Apache 2.0; binary kept outside git) with no network, verify every result.
fr_triwalk.py START.csv OUT.csv CPUSECS SEED ID[,ID..] [extra engine flags]"""
import json, subprocess, sys
sys.path.insert(0, "src")
from santa.io import load_puzzles, load_submission, write_submission
from santa.verify import check_program
B = "/home/user/wt3/pub/tri_ext/triwalk"
start, out, secs, seed, ids, extra = *sys.argv[1:5], sys.argv[5].split(","), sys.argv[6:]
P = {p.id: p for p in load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv")}; S = load_submission(start); R = {}
for i in ids:
    p = P[i]; L0 = check_program(p, S[i])
    txt = f"P {i} {len(p.starting_values)} {' '.join(map(str, p.starting_values))} {len(p.targets)} {' '.join(map(str, p.targets))} {p.value_limit} {p.registers} {L0}\n"
    txt += "".join(f"{o} {a} {b} {d}\n" for o, a, b, d in S[i])
    r = subprocess.run(["unshare", "-rn", B, "--time", secs, "--seed", seed, "--cpu", *extra], input=txt, capture_output=True, text=True, timeout=float(secs) * 3 + 60)
    best = S[i]; kind = "-"; ln = r.stdout.splitlines()
    if ln:
        kind = ln[0].split()[0]; pr = [[a[0], int(a[1]), int(a[2]), int(a[3])] for a in (x.split() for x in ln[1:])]
        if check_program(p, pr) <= L0: best = pr      # raises if invalid
    R[i] = best; write_submission(out, R)
    print(json.dumps(dict(id=i, before=L0, after=len(best), kind=kind, rc=r.returncode, err=r.stderr.strip()[-120:])), flush=True)
