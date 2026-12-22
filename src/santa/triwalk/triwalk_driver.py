"""Driver for the triple-closure walk (triwalk.cpp).

usage: python3 triwalk_driver.py START.csv OUT.csv ID[,ID..] SECONDS [TEMP] [LOGFILE] [BIN]
Lifts each program, runs the C++ engine (CPU-time limit), re-emits with path_relinking.emit,
verifies with check_program and keeps the shorter program."""
import json, os, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from santa.io import load_puzzles, load_submission, write_submission
from santa.verify import check_program
from santa.path_relinking import lift, emit

BIN = "/home/user/wt3/pub/triple/bin/triwalk"
PUZ = "/home/user/kaggle-santa-2026/data/puzzles.csv"


def run_one(puzzle, prog, seconds, temp, seed, binp=BIN, debug=0):
    defs, pos = lift(puzzle, prog)
    starts = list(dict.fromkeys(puzzle.starting_values))
    tg = [t for t in dict.fromkeys(puzzle.targets) if t not in set(starts)]
    vals = sorted(defs, key=lambda v: pos[v])
    inp = f"{len(starts)} {len(tg)} {puzzle.registers} {puzzle.value_limit} {seed} {seconds} {temp} {debug}\n"
    inp += " ".join(map(str, starts)) + "\n" + " ".join(map(str, tg)) + "\n" + f"{len(vals)} " + " ".join(map(str, vals)) + "\n"
    out = tempfile.mktemp(prefix="triwalk_", dir="/tmp/claude-0/s/919499637705/scratchpad")
    r = subprocess.run([binp, out] + ([os.environ["TW_REB"]] if os.environ.get("TW_REB") else []), input=inp, capture_output=True, text=True)
    stats = {}
    try:
        stats = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        stats = {"error": (r.stderr or r.stdout)[-300:]}
    best = prog
    if os.path.exists(out):
        d2, order = {}, []
        for line in open(out):
            v, op, a, b = line.split()
            d2[int(v)] = (op, int(a), int(b)); order.append(int(v))
        p2 = emit(puzzle, d2, order)
        if p2 is None:
            stats["emit_failed"] = True
        else:
            try:
                check_program(puzzle, p2)
                if len(p2) < len(prog):
                    best = p2
            except Exception as e:
                stats["verify_failed"] = str(e)[:100]
        os.remove(out)
    return best, stats


if __name__ == "__main__":
    start, outcsv, ids, secs = sys.argv[1], sys.argv[2], sys.argv[3].split(","), float(sys.argv[4])
    temp = float(sys.argv[5]) if len(sys.argv) > 5 else 0.15
    logf = sys.argv[6] if len(sys.argv) > 6 else None
    binp = sys.argv[7] if len(sys.argv) > 7 else BIN
    P = {p.id: p for p in load_puzzles(PUZ)}
    S = load_submission(start)
    res = dict(load_submission(outcsv)) if os.path.exists(outcsv) else {}
    for i in ids:
        before = check_program(P[i], S[i])
        best, st = run_one(P[i], S[i], secs, temp, 1, binp, int(os.environ.get("TW_DEBUG", "0")))
        after = check_program(P[i], best)
        res[i] = best
        write_submission(outcsv, res)
        rec = {"arm": os.path.basename(start), "id": i, "before": before, "after": after, "cpu": st.get("cpu"), "stats": st}
        print(json.dumps(rec), flush=True)
        if logf:
            open(logf, "a").write(json.dumps(rec) + "\n")
