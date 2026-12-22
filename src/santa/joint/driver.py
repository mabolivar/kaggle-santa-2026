"""Python driver for the joint destroy / deep repair operator (C++ binary)."""
import os, subprocess, sys, time, json
sys.path.insert(0, "src")
from santa.io import load_puzzles, load_submission, Program
from santa.verify import check_program
from santa.path_relinking import lift, closure, emit

BIN = "/home/user/wt3/pub/joint/joint"


def run(puzzle, prog, tl, seed=1, plateau=1, deep=0):
    starts = set(puzzle.starting_values)
    defs, pos = lift(puzzle, prog)
    roots = [t for t in puzzle.targets if t not in starts]
    order = closure(defs, roots, starts, pos)
    lines = [f"{puzzle.value_limit} {len(set(starts))} " + " ".join(map(str, sorted(starts))),
             f"{len(roots)} " + " ".join(map(str, roots)), str(len(order))]
    for v in order:
        o, a, b = defs[v]
        lines.append(f"{v} {o} {a} {b}")
    lines.append(f"{seed} {tl} {plateau} {deep}")
    r = subprocess.run([BIN], input="\n".join(lines) + "\n", capture_output=True, text=True)
    out = r.stdout.strip().split("\n")
    n = int(out[0]); nd = {}; od = []
    for l in out[1:1 + n]:
        v, o, a, b = l.split(); v = int(v); nd[v] = (o, int(a), int(b)); od.append(v)
    stats = out[1 + n]
    newprog = emit(puzzle, nd, od)
    if newprog is None or len(newprog) > len(prog):
        return list(prog), stats + " EMITFAIL", r.stderr
    check_program(puzzle, newprog)
    return newprog, stats, r.stderr


if __name__ == "__main__":
    src, ids, tl, outp = sys.argv[1], sys.argv[2].split(","), float(sys.argv[3]), sys.argv[4]
    plateau = int(sys.argv[5]) if len(sys.argv) > 5 else 1
    deep = int(sys.argv[6]) if len(sys.argv) > 6 else 0
    from santa.io import write_submission
    P = {p.id: p for p in load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv")}
    S = load_submission(src)
    res = {}
    for i in ids:
        t0 = sum(os.times()[:4])
        before = check_program(P[i], S[i])
        prog, st, err = run(P[i], S[i], tl, 1, plateau, deep)
        after = check_program(P[i], prog)
        res[i] = prog
        print(json.dumps({"id": i, "before": before, "after": after, "cpu": round(sum(os.times()[:4]) - t0, 1), "stats": st}), flush=True)
        sys.stderr.write(err)
        write_submission(outp, res)
