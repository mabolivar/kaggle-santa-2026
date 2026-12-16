"""Single-process harness: run policy configs on puzzles, verify, JSONL out, + order diagnostics."""
import bisect as bs
import json
import sys
import time

sys.path.insert(0, "/home/user/kaggle-santa-2026/src")
from santa.io import load_puzzles  # noqa: E402
from santa.verify import check_program  # noqa: E402


def segments(puzzle, prog):
    """Replay; split at each first production of a target. Returns list of
    (target, n_instructions, operand_values, built_targets_before)."""
    regs = [None] * puzzle.registers
    for k, v in enumerate(puzzle.starting_values):
        regs[k] = v
    tset = set(puzzle.targets)
    built = sorted(set(puzzle.starting_values) & tset)
    rem = tset - set(puzzle.starting_values)
    out, cnt, ops = [], 0, set()
    F = {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b, "/": lambda a, b: a // b}
    for op, i, j, d in prog:
        a, b = regs[i], regs[j]
        v = F[op](a, b)
        cnt += 1
        ops |= {a, b}
        regs[d] = v
        if v in rem:
            rem.discard(v)
            out.append((v, cnt, ops, list(built)))
            bs.insort(built, v)
            cnt, ops = 0, set()
    return out


def diag(puzzle, prog):
    seg = segments(puzzle, prog)
    T = sorted(set(puzzle.targets) - set(puzzle.starting_values))
    n = len(seg)
    lo_use = hi_use = both = tgt_use = nlo = nhi = 0
    for t, c, ops, built in seg:
        k = bs.bisect_left(built, t)
        lo = built[k - 1] if k > 0 else None
        hi = built[k] if k < len(built) else None
        if lo is not None:
            nlo += 1
            lo_use += lo in ops
        if hi is not None:
            nhi += 1
            hi_use += hi in ops
        tgt_use += bool(ops & set(built))
    big = T[-1] if T else None
    big_cost = next((c for t, c, _, _ in seg if t == big), 0)
    big_pos = next((k for k, (t, *_) in enumerate(seg) if t == big), -1)
    return {"n": n, "lo_use": lo_use, "nlo": nlo, "hi_use": hi_use, "nhi": nhi,
            "tgt_use": tgt_use, "big_cost": big_cost, "big_pos": big_pos,
            "helpers": len(prog) - n}


def run(puzzles, configs, out_path, extra=None):
    with open(out_path, "a") as f:
        for p in puzzles:
            for name, fn in configs:
                t = time.time()
                st = {}
                try:
                    prog = fn(p, st)
                    check_program(p, prog)
                    L = len(prog)
                    d = diag(p, prog)
                except Exception as e:  # noqa
                    L, d = None, {"err": repr(e)[:200]}
                rec = {"id": p.id, "family": p.family, "policy": name, "len": L,
                       "sec": round(time.time() - t, 2), **d}
                for k in ("bisect", "v2", "improvements", "pops", "completions", "prune_bound", "prune_tt",
                          "error", "alpha_hist", "starts"):
                    if k in st:
                        rec[k] = st[k]
                f.write(json.dumps(rec) + "\n")
                f.flush()
