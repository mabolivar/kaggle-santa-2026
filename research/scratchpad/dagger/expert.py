"""Expert check: rollout-argmin at each round's root decision vs pi (learned_v2), 128 virtual regs."""
import sys, time
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
from dataclasses import replace
from santa.io import load_puzzles
from santa import dagger
from santa.pair_oracle import IncrementalP
from santa.path_relinking import lift
from santa.virtual_registers import squeeze
from santa.verify import check_program
H, K = int(sys.argv[1]), int(sys.argv[2])
P = load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')
ids = [1, 5, 9, 13, 17, 21]
tot = [0, 0]
for i in ids:
    p = P[i]; t0 = time.time()
    tr = {}; base = dagger.solve_vr(p, None, (128,), trace=tr)
    kc = dagger.fit_ctg(tr)
    vp = replace(p, registers=128)
    m = dagger.Machine(vp)
    if max(vp.starting_values) < 2:
        m.emit('+', vp.starting_values[0], vp.starting_values[0], set())
    inc = IncrementalP(vp.value_limit)
    changed = 0
    while m.remaining:
        snap = dagger._snap(m); progsofar = list(m.program)
        rec = []
        mc = dagger.restore(vp, snap, progsofar)
        inc2 = IncrementalP(vp.value_limit); inc2.S, inc2.P = set(inc.S), dict(inc.P)
        dagger.step(mc, None, inc2, rec=rec, record=True)
        R = rec[0]
        tree = R['tree']
        if any(n == R['t'] for n, _ in R['decs']):
            trc = dict(vp=vp, rec=rec, vprog=progsofar)
            base_c, Q, rank = dagger.lookahead(trc, 0, R['t'], None, kmax=K, H=H, kc=kc)
            if Q:
                bi = min(Q, key=lambda j: (Q[j], rank[j]))
                ci = [j for j in Q if rank[j] == 0]
                if ci and Q[bi] < Q[ci[0]]:
                    fp = dagger.PolicyPlanner(m.values, vp.value_limit, budget=1000, P=inc.update(m.values))
                    _, sub = fp.expand(R['t'], base_c[bi])
                    tree = dagger.subst(tree, R['t'], sub); changed += 1
        inc.update(m.values)
        m.emit_tree(tree)
    defs, pos = lift(vp, m.program)
    ex = squeeze(p, defs, pos)
    check_program(p, ex)
    bl = len(base); el = len(ex)
    tot[0] += bl; tot[1] += el
    print(p.id, p.family, 'pi', bl, 'expert', el, 'raw', len(tr['vprog']), len(m.program), 'changed', changed, f'{time.time()-t0:.0f}s tot', tot, flush=True)
