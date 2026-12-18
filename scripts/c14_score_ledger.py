import json, hashlib, sys
from pathlib import Path
sys.path.insert(0, 'scripts'); sys.path.insert(0, 'src')
from santa import verify
from santa.w4_contract import read_v19b_rows
from night_b_r0_portfolio import read_puzzles_filtered
D = 'docs/plans/night/'
m = json.load(open(D+'B_manifest.json')); base = json.load(open(D+'B_baseline.json'))
IDS = m['ids']['order']
P = read_puzzles_filtered(Path('data/puzzles.csv'), IDS, base['puzzles_csv_sha256'])
V = read_v19b_rows(base['v19b']['path'], IDS, base['v19b']['sha256'])
sha = lambda p: hashlib.sha256(json.dumps([list(i) for i in p], separators=(",",":")).encode()).hexdigest()
def rep(i, p): return verify.check_program(P[i], p)
brow = {r['id']: r for r in base['rows']}
cands = {i: [] for i in IDS}
# v19b
for i in IDS:
    p = V[i]; n = rep(i, p); assert n == brow[i]['v19b_len'] and sha(p) == brow[i]['v19b_sha'], i
    cands[i].append((n, sha(p), 'v19b'))
PROG = {}
# banked
for l in open('artifacts/w4_banked/c14_strict_wins_v1.jsonl'):
    r = json.loads(l); n = rep(r['id'], r['program']); assert n == r['len']
    PROG[sha(r['program'])] = r['program']; cands[r['id']].append((n, sha(r['program']), 'banked c14_strict_wins_v1 (4f43fca)'))
# B programs
ok = 0; L = {}
for l in open(D+'B_eval/programs.jsonl'):
    r = json.loads(l); n = rep(r['parent'], r['program']); s = sha(r['program'])
    assert n == r['len'] and s == r['sha'], (r['parent'], r['arm'], r['stage']); ok += 1
    L[(r['parent'], r['seed'], r['arm'], r['stage'])] = n
    PROG[s] = r['program']; cands[r['parent']].append((n, s, f"night-B seed{r['seed']} {r['arm']} {r['stage']}"))
print('B programs replayed', ok)
w = 0
for l in open(D+'B_winners.jsonl'):
    r = json.loads(l); assert rep(r['id'], r['program']) == r['len'] and sha(r['program']) == r['sha256']; w += 1
print('winners replayed', w)
arms = sorted({k[2] for k in L}); print('arms', arms)
ctrl = [a for a in arms if a != 'R0'][0]
for seed in (0, 1):
    inc = {}
    for i in IDS:
        v = brow[i]['v19b_len']; r0 = L[(i, seed, 'R0', 'post')]; c = L[(i, seed, ctrl, 'post')]
        inc[i] = max(0, v-r0) - max(0, v-c)
    tot = sum(inc.values()); pos = sorted([x for x in inc.values() if x > 0], reverse=True)
    print(f'seed{seed} post inc total {tot}, -largest {tot-pos[0]}, -top2 {tot-sum(pos[:2])}', {k[-4:]: x for k, x in inc.items() if x})
# ledger
rows = []; tv = tb = tbest = 0
for i in IDS:
    pre = min(x for x in cands[i] if not x[2].startswith('night-B'))
    best = min(cands[i], key=lambda x: (x[0], x[2].startswith('night-B'), x[1]))  # ties keep the pre-existing row
    srcs = sorted({x[2] for x in cands[i] if x[0] == best[0] and x[1] == best[1]})
    v = brow[i]['v19b_len']; tv += v; tb += pre[0]; tbest += best[0]
    rows.append(dict(id=i, v19b_len=v, best_preexisting_len=pre[0], best_len=best[0], sha256=best[1],
                     provenance=srcs, saving_vs_v19b=v-best[0], incremental_over_preexisting=pre[0]-best[0], program=None if srcs==['v19b'] else PROG[best[1]]))
json.dump(dict(ids=IDS, rows=rows, totals=dict(v19b=tv, best_preexisting=tb, best=tbest)), open(sys.argv[1], 'w'), indent=1)
for r in rows: print(r['id'][-4:], r['incremental_over_preexisting'], r['v19b_len'], r['best_preexisting_len'], r['best_len'], r['sha256'][:12], r['provenance'][:2])
print('totals v19b', tv, 'preexisting', tb, 'best', tbest, 'saving', tv-tbest, 'incremental over preexisting', tb-tbest)
