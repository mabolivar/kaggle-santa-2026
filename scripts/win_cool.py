"""Cool one slice of a program at a time; the rest stays frozen. Own programs only.
win_cool.py BASE.csv OUTPREFIX IDS FRACTION SECS ROUNDS SEED
A slice is a subtask: starts = the puzzle's starts and every value made before the slice, targets = the values of the slice that are targets or are used later.
Writes OUTPREFIX.sets (id and values, for fit48) and OUTPREFIX.sub (one line per subtask: id round position old new | starts | targets | values found), which is training data."""
import os, random, subprocess, sys
sys.path[:0] = ["src"]
from santa.io import load_puzzles, load_submission
from santa.path_relinking import lift
E = "/home/user/wt3/dag/sub/anneal_sub"; CFG = "/home/user/wt3/pub/cool/engine/anneal.cfg"; OP = {"+": int.__add__, "-": int.__sub__, "*": int.__mul__, "/": int.__floordiv__}

def define(have, v, L):   # one derivation of v from the values in have
    for a in have:
        if a < v and v - a in have: return ("+", a, v - a)
        if v % a == 0 and v // a in have: return ("*", a, v // a)
        if v + a in have: return ("-", v + a, a)
        if v * a <= L and v * a in have: return ("/", v * a, a)

def rebuild(p, order, defs):   # keep only what the targets need, check every step
    need = set(p.targets); st = set(p.starting_values); out = []
    for v in reversed(order):
        if v in need and v not in st: out.append(v); need.update(defs[v][1:])
    out.reverse(); have = set(st)
    for v in out: o, a, b = defs[v]; assert a in have and b in have and OP[o](a, b) == v and (o != "/" or a % b == 0) and 0 < v <= p.value_limit, (p.id, v); have.add(v)
    assert have >= set(p.targets), p.id; return out

def subtask(p, order, defs, a, b):
    later = {x for v in order[b:] for x in defs[v][1:]} | set(p.targets); return list(dict.fromkeys(list(p.starting_values) + order[:a])), [v for v in order[a:b] if v in later]

def splice(p, order, defs, a, b, new):   # put the values found in the place of order[a:b]
    have = dict.fromkeys(list(p.starting_values) + order[:a]); left = [v for v in new if v not in have]; d = dict(defs); mid = []
    while left:
        n = len(left)
        for v in list(left):
            q = define(have, v, p.value_limit)
            if q: d[v] = q; have[v] = None; mid.append(v); left.remove(v)
        assert len(left) < n, (p.id, "not closed")
    m = set(mid); o = order[:a] + mid + [v for v in order[b:] if v not in m]; return rebuild(p, o, d), d

def main():
    base, pre, idf, frac, secs, rounds, seed = sys.argv[1:8]; P = {p.id: p for p in load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv")}; B = load_submission(base)
    ids = [l.split()[0] for l in open(idf)]; frac = float(frac); cur = {}; rng = random.Random(int(seed)); log = open(pre + ".sub", "w")
    for i in ids: d, pos = lift(P[i], B[i]); cur[i] = (rebuild(P[i], sorted(d, key=pos.get), d), d)
    ids.sort(key=lambda i: -len(cur[i][0])); s0 = {i: len(cur[i][0]) for i in ids}; print("start", sum(s0.values()), flush=True)
    for r in range(int(rounds)):
        cut = {}; f1, f2, fo = pre + ".puz", pre + ".jobs", pre + ".out"
        if os.path.exists(fo): os.remove(fo)
        with open(f1, "w") as f, open(f2, "w") as g:
            f.write("id,starting_values,targets,value_limit,registers\n")
            for i in ids:
                o, d = cur[i]; w = round(frac * len(o)); a = rng.randrange(-w // 2, len(o) - w // 2); a = max(0, min(a, len(o) - w)); b = a + w; st, tg = subtask(P[i], o, d, a, b); cut[i] = (a, b, st, tg)
                if not tg: continue
                f.write(f'{i},"{st}","{tg}",{P[i].value_limit},48\n'); g.write(f"J {i} {secs} {int(seed) * 100 + r} {b - a}\n"); ix = {v: k for k, v in enumerate(st)}; n = len(ix)
                for v in o[a:b]: q, x, y = d[v]; g.write(f"{q} {ix[x]} {ix[y]} {n}\n"); ix[v] = n; n += 1
        subprocess.run(["unshare", "-rn", E, "--puzzles", f1, "--jobs", f2, "--threads", "4", "--secs", secs, "--cyc", secs, "--rb", "0.5", "--cfg", CFG, "--ref", "1", "--out", fo], env=dict(os.environ, GC_SUB="1"), stdout=open(pre + ".elog", "w"), stderr=subprocess.STDOUT, check=True)
        for l in open(fo):
            w = l.split(); i = w[1]; a, b, st, tg = cut[i]; o, d = cur[i]; new = [v for v in map(int, w[5:]) if v not in set(st)] or o[a:b]
            log.write(f"{i} {r} {a} {b - a} {len(new)} | {' '.join(map(str, st))} | {' '.join(map(str, tg))} | {' '.join(map(str, new))}\n"); log.flush()
            if new != o[a:b]:
                q = splice(P[i], o, d, a, b, new)
                if len(q[0]) <= len(o): cur[i] = q
        print("round", r + 1, sum(len(cur[i][0]) for i in ids), "better", sum(len(cur[i][0]) < s0[i] for i in ids), flush=True)
    with open(pre + ".sets", "w") as f:
        for i in ids: f.write(f"{i} {' '.join(map(str, cur[i][0]))}\n")
    for i in ids: print("P", i, s0[i], len(cur[i][0]))

if __name__ == "__main__": main()
