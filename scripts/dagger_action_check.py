"""Can the DAgger builder's action space express good programs? dagger_action_check.py N_PER_BIN SEED
For each program: values V with every recipe inside V. Replay cheapest-target-first using the program's own values. For each new value n,
given S (values at the start of the round) and the values made earlier in the round, is some recipe of n one the planner can propose
(PolicyPlanner.gen: one operand already in S, or q*a+-r with a in S and Euclidean r, or doubling / +1)? If so, rank under pi7.
Sealed ids are excluded. Reads programs only; analysis, not a solver."""
import collections, json, random, sys
sys.path[:0] = ["src", "scripts"]
from santa.dagger import Ctx, PolicyPlanner, load_pol
from santa.io import load_puzzles, load_submission
import fwd_pulse_gate as g
N, seed = int(sys.argv[1]), int(sys.argv[2]); random.seed(seed)
P = {p.id: p for p in load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv")}
W = "/home/user/wt3/"
sets = {"uncooled": load_submission(W + "fullpass/out/submission.csv"), "cooled": load_submission(W + "own/own_v26.csv"), "public": load_submission(W + "pub/merged_live2.csv")}
bad = set(g.sealed_ids()) | set(json.load(open("subsets/frontier.json"))["holdout"]); pol = load_pol(name="pi7")

def order_values(p, prog):
    r = dict(enumerate(p.starting_values)); out = []; rec = {}
    for op, i, j, d in prog:
        a, b = r[i], r[j]; v = {"+": a + b, "-": a - b, "*": a * b, "/": a // b if b else 0}[op]; r[d] = v
        if v not in rec and v not in p.starting_values: rec[v] = (op, a, b); out.append(v)
    return out, rec

def recipes(V, n, av):
    out = []
    for a in av:
        if a < n and n - a in av and a <= n - a: out.append(("+", n - a, a))
        if n + a in av: out.append(("-", n + a, a))
        if a and n % a == 0 and n // a in av and a <= n // a: out.append(("*", n // a, a))
        if n * a in av and a > 1: out.append(("/", n * a, a))
    return out

def analyse(p, prog):
    vals, rec = order_values(p, prog); T = set(p.targets); anc = {}
    def ancestors(v):
        if v in p.starting_values: return frozenset()
        if v not in anc: anc[v] = frozenset({v}) | ancestors(rec[v][1]) | ancestors(rec[v][2])
        return anc[v]
    sys.setrecursionlimit(10000); [ancestors(v) for v in vals]; pos = {v: k for k, v in enumerate(vals)}
    S = set(p.starting_values); rem = {t for t in T if t not in S}; C = collections.Counter(); ranks = []; multi = 0
    uses = collections.Counter(h for t in T if t in anc for h in anc[t] if h not in T); C["helpers"] = len(uses); C["helpers_2plus_targets"] = sum(u > 1 for u in uses.values())
    while rem:
        t = min(rem, key=lambda x: (len(anc[x] - S), x)); new = sorted(anc[t] - S, key=pos.get); C["rounds"] += 1; C["big_rounds"] += len(new) > 2
        pl = None; made = set(S)
        for n in new:
            C["steps"] += 1; R = recipes(None, n, made)
            if any(a in S and b in S for _, a, b in R): C["one_step"] += 1; made.add(n); continue
            if pl is None: pl = PolicyPlanner(S, p.value_limit, pol=pol, ctx=Ctx(S, rem, p.value_limit))
            c = pl.gen(n); c, _ = pl.order(n, c); hit = None
            for k, (_, kind, a, arg) in enumerate(c):
                kids = [arg] if kind in ("add", "sub", "dbl") else [arg, 1] if kind == "inc" else [x for x in arg if x]
                if all(x in made for x in kids): hit = k; break
            if hit is None:
                kinds = {("one_operand_known" if (a in S) != (b in S) else "both_new") + op for op, a, b in R}
                C["outside"] += 1; C["out:" + sorted(kinds, key=lambda s: s.startswith("both"))[0]] += 1
            else: C["inside"] += 1; ranks.append(hit)
            made.add(n)
        S |= set(new); rem -= S
    return C, ranks

def onestep(S, limit):
    A, out = sorted(S), set()
    for i, x in enumerate(A):
        for y in A[i:]:
            out.update(v for v in (x + y, y - x, x * y, y // x if y % x == 0 else 0) if 0 < v <= limit)
    return out - set(S)

def wide(p, prog):
    """Harder steps by the easiest recipe: A one operand owned at the start of the round (any op), B one operand one step away, C both deeper."""
    vals, rec = order_values(p, prog); anc = {}
    for v in vals: anc[v] = {v} | anc.get(rec[v][1], set()) | anc.get(rec[v][2], set())
    pos = {v: k for k, v in enumerate(vals)}; S = set(p.starting_values); rem = {t for t in p.targets if t not in S}; C = collections.Counter()
    while rem:
        t = min(rem, key=lambda x: (len(anc[x] - S), x)); new = sorted(anc[t] - S, key=pos.get)
        if len(new) > 1:
            Q, made = onestep(S, p.value_limit), set(S)
            for n in new:
                R = recipes(None, n, made); made.add(n)
                if n in Q: continue
                C["ABC"[0 if any(x in S or y in S for _, x, y in R) else 1 if any(x in Q or y in Q for _, x, y in R) else 2]] += 1
        S |= set(new); rem -= S
    return C

if __name__ == "__main__":
  cool = sets["cooled"]
  for lo, hi in ((60, 130), (130, 190), (190, 999)):
      ids = random.sample(sorted(i for i in cool if lo <= len(cool[i]) < hi and i not in bad), N)
      for name, X in sets.items():
          C, R = collections.Counter(), []
          for i in ids: c, r = analyse(P[i], X[i]); C += c; R += r
          D = sum((wide(P[i], X[i]) for i in ids), collections.Counter())
          hard = C["inside"] + C["outside"]; top = lambda k: sum(x < k for x in R) / max(1, hard)
          print(f"{lo:3d}+ {name:8s} steps {C['steps']} one-step {C['one_step']/C['steps']:.0%} | harder steps {hard}: impossible {C['outside']/hard:.0%}, in top3 {top(3):.0%}, top10 {top(10):.0%} | helpers used by 2+ targets {C['helpers_2plus_targets']/C['helpers']:.0%} | "
                + ", ".join(f"{k[4:]} {v/hard:.0%}" for k, v in C.most_common() if k.startswith("out:")) + " | wide " + ", ".join(f"{k} {D[k]/max(1, sum(D.values())):.0%}" for k in "ABC"), flush=True)
