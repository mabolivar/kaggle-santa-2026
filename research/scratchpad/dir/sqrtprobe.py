"""Root move probe: for targets with private cone >= 5 in split_beam+LNS, try t = s*s +- c with s near isqrt(t).
Count cases where m(s|W) <= 3 and m(c|W) <= 3 (exact, <= 3 new values each) and total m(s)+m(c)+2 < pc."""
import sys, json, math, random
sys.path.insert(0, 'scripts'); sys.path.insert(0, 'src')
import decompose as D
from santa.io import load_puzzles
S='/tmp/claude-0/s/919499637705/scratchpad/'
progs = json.load(open(S+'sb/rL.json.progs')); ids = json.load(open(S+'sb/subset.json'))
P = {p.id: p for p in load_puzzles('data/puzzles.csv')}
c = []
for pid in ids:
    p = P[pid]; rec, order, St, T, curve = D.lift(p, [tuple(i) for i in progs[pid + '_lns']])
    full = D.closure(rec, St, T)
    for t in sorted(T):
        rest = D.closure(rec, St, T - {t})
        if len(full) - len(rest) >= 5: c.append((pid, t, len(full) - len(rest), rest | St))
random.Random(1).shuffle(c)
n = ok_s = win = 0; ms_hist = {}
for pid, t, pc, W in c[:int(sys.argv[1])]:
    L = P[pid].value_limit; s0 = math.isqrt(t); best = None
    for s in (s0, s0 + 1):
        if s * s > L: continue
        ms = D.marginal(s, W, L)
        ms_hist[ms] = ms_hist.get(ms, 0) + 1
        if ms > 3: continue
        mc = D.marginal(abs(t - s * s), W | {s}, L) if t != s * s else 0
        if mc <= 3: best = min(best or 99, ms + mc + 2)
    n += 1; ok_s += best is not None; win += best is not None and best < pc
    print(pid, t.bit_length(), 'pc', pc, 'root cost', best, flush=True)
print('targets', n, 'root plan with both parts <=3:', ok_s, 'cheaper than private cone:', win, 'm(s) histogram', ms_hist)
