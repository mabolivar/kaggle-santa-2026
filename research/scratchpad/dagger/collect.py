"""DAgger data collection for one round.
usage: collect.py <round> <pol: none|path:name> <puzzle offset> <n puzzles> <out.pkl> [nB_extra=2] [lns_s=5]
Training puzzles = practice non-tiny with index % 4 != 0, taken [offset::stride]."""
import sys, time, pickle, random
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.value_lns import improve, warmup
from santa.verify import check_program
from santa import dagger
rnd, polname, off, npz, out = int(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
nB_extra = int(sys.argv[6]) if len(sys.argv) > 6 else 2
lns_s = float(sys.argv[7]) if len(sys.argv) > 7 else 5.0
pol = None if polname == 'none' else dagger.load_pol(*polname.split(':'))
P = load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')
TR = [p for i, p in enumerate(P) if i % 4 != 0 and p.family != 'tiny']
todo = TR[off::max(1, len(TR) // npz)][:npz]
rng = random.Random(1000 * rnd + off)
MST = 12
recs = []
tot = dict(puzzles=0, A=0, B=0, Bstates=0, agree=0, disagree=0, tie=0, len=0, lns=0)
T0 = time.time()


def store(R, n, limit):
    S = sorted(R['snap'][1]); rem = R['snap'][4]
    pl = dagger.decision_planner(S, rem, limit)
    base = pl.gen(n)[:MST]
    X = [pl.phi(n, c) for c in base]
    return dict(base=[c[0] for c in base], X=X, keys=[dagger.cand_key(c) for c in base], logbase=pl.logbase)


for p in todo:
    t0 = time.time()
    tr = {}
    prog = dagger.solve_vr(p, pol, trace=tr)
    check_program(p, prog)
    if not tr.get('exact') or not tr['rec']:
        print(p.id, 'skip (not exact fit)', flush=True); continue
    warmup(p, prog)
    labs = {}
    imps = []
    for seed in (1, 2):
        imp = improve(p, prog, time_limit=lns_s, seed=seed)
        imps.append(len(imp))
        if len(imp) >= len(prog):
            continue
        lab, st = dagger.hindsight(p, tr, prog, imp)
        for L in lab:
            k = (L['r'], L['n'], L['chosen'])
            if k in labs:
                labs[k]['seeds'] += 1
                labs[k]['better'] = sorted(set(labs[k]['better']) & set(L['better'])) or labs[k]['better']
            else:
                L['seeds'] = 1; labs[k] = L
    A = [L for L in labs.values() if L['seeds'] == 2] or []
    limit = tr['vp'].value_limit
    kc = dagger.fit_ctg(tr)
    # B states: A-flagged decisions (<= 3) + random controls
    alld = [(r, n) for r, R in enumerate(tr['rec']) for n, _ in R['decs']]
    Bset = [(L['r'], L['n']) for L in A[:3]]
    ctrl = [d for d in alld if d not in Bset]
    Bset += rng.sample(ctrl, min(nB_extra, len(ctrl)))
    Akey = {(L['r'], L['n']): L for L in A}
    for r, n in set(Bset) | set(Akey):
        R = tr['rec'][r]
        d = dict(pid=p.id, fam=p.family, rnd=rnd, r=r, n=n, **store(R, n, limit))
        ch = [c for nn, c in R['decs'] if nn == n][0]
        d['chosen_key'] = (ch[0], ch[1], ch[2])
        if (r, n) in Akey:
            L = Akey[(r, n)]
            d['A'] = dict(chosen=L['chosen'], better=L['better'], w=L['w'], exact=L['exact'])
            tot['A'] += 1
        if (r, n) in Bset:
            extra = []
            if 'A' in d:
                extra = [d['A']['chosen']] + d['A']['better']
            base, Q, rank = dagger.lookahead(tr, r, n, pol, idx=extra, kmax=6, H=4, kc=kc)
            Q = {i: q for i, q in Q.items() if i < MST}
            d['B'] = dict(Q=Q, rank=rank)
            tot['B'] += 1
            tot['Bstates'] += len(set(Q.values())) > 1
            if 'A' in d and d['A']['chosen'] in Q:
                qc = Q[d['A']['chosen']]
                qb = [Q[i] for i in d['A']['better'] if i in Q]
                if qb:
                    m = min(qb)
                    tot['agree' if m < qc else 'disagree' if m > qc else 'tie'] += 1
        recs.append(d)
    tot['puzzles'] += 1; tot['len'] += len(prog); tot['lns'] += min(imps)
    print(p.id, p.family, 'len', len(prog), 'lns', imps, 'A', len(A), 'B', len(Bset), f'{time.time()-t0:.0f}s',
          'tot', tot, f'{time.time()-T0:.0f}s', flush=True)
    pickle.dump(dict(recs=recs, tot=tot), open(out, 'wb'))
print('DONE', tot, flush=True)
