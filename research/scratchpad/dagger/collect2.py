"""B-only DAgger collection (rounds 4+): no LNS / hindsight.
usage: collect2.py <round> <pol name|none> <puzzle spec> <part> <nparts> <out.pkl> [nroot=6] [nrand=6] [kmax=6] [kx=2] [H=4]
puzzle spec: 'off:start:end[,off:start:end...]' over TR[off::4] (TR = practice non-tiny, index % 4 != 0).
States per puzzle: nroot root decisions (n == round target) + nrand uniform other decisions.
Candidates per state: policy top kmax + kx random from policy ranks kmax..M-1."""
import sys, time, pickle, random
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.verify import check_program
from santa import dagger
a = sys.argv
rnd, polname, spec, part, nparts, out = int(a[1]), a[2], a[3], int(a[4]), int(a[5]), a[6]
nroot, nrand, kmax, kx, H = [int(x) for x in (a[7:12] + ['6', '6', '6', '2', '4'][len(a[7:12]):])]
pol = None if polname == 'none' else dagger.load_pol(name=polname)
P = load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')
TR = [p for i, p in enumerate(P) if i % 4 != 0 and p.family != 'tiny']
todo = []
for s in spec.split(','):
    off, st, en = (int(x) for x in s.split(':'))
    todo += TR[off::4][st:en]
todo = todo[part::nparts]
MST = 12
recs = []
tot = dict(puzzles=0, B=0, Bstates=0, root=0, len=0)
T0 = time.time()
for p in todo:
    t0 = time.time()
    rng = random.Random(f'{rnd}:{p.id}')
    tr = {}
    prog = dagger.solve_vr(p, pol, trace=tr)
    check_program(p, prog)
    if not tr.get('exact') or not tr['rec']:
        print(p.id, 'skip (not exact fit)', flush=True); continue
    limit = tr['vp'].value_limit
    kc = dagger.fit_ctg(tr)
    roots = [(r, n) for r, R in enumerate(tr['rec']) for n, _ in R['decs'] if n == R['t']]
    other = [(r, n) for r, R in enumerate(tr['rec']) for n, _ in R['decs'] if n != R['t']]
    Bset = [(d, 1) for d in rng.sample(roots, min(nroot, len(roots)))] + \
           [(d, 0) for d in rng.sample(other, min(nrand, len(other)))]
    for (r, n), isroot in Bset:
        R = tr['rec'][r]
        Sl = sorted(R['snap'][1]); rem = R['snap'][4]
        pl = dagger.decision_planner(Sl, rem, limit)
        base = pl.gen(n)[:MST]
        d = dict(pid=p.id, fam=p.family, rnd=rnd, r=r, n=n, root=isroot,
                 base=[c[0] for c in base], X=[pl.phi(n, c) for c in base],
                 keys=[dagger.cand_key(c) for c in base], logbase=pl.logbase)
        ch = [c for nn, c in R['decs'] if nn == n][0]
        d['chosen_key'] = (ch[0], ch[1], ch[2])
        # policy order -> extra candidates from ranks kmax..M-1
        _, _, rank = dagger.lookahead(tr, r, n, pol, kmax=0, H=0, kc=kc) if kx else (None, None, {})
        inv = sorted((j, i) for i, j in rank.items() if i < MST)
        pool = [i for j, i in inv if kmax <= j < (pol or {}).get('M', 10)]
        extra = rng.sample(pool, min(kx, len(pool)))
        bs, Q, rank = dagger.lookahead(tr, r, n, pol, idx=extra, kmax=kmax, H=H, kc=kc)
        Q = {i: q for i, q in Q.items() if i < MST}
        d['B'] = dict(Q=Q, rank=rank)
        tot['B'] += 1; tot['root'] += isroot
        tot['Bstates'] += len(set(Q.values())) > 1
        recs.append(d)
    tot['puzzles'] += 1; tot['len'] += len(prog)
    print(p.id, p.family, 'len', len(prog), 'B', len(Bset), f'{time.time()-t0:.0f}s', 'tot', tot,
          f'{time.time()-T0:.0f}s', flush=True)
    pickle.dump(dict(recs=recs, tot=tot), open(out, 'wb'))
print('DONE', tot, flush=True)
