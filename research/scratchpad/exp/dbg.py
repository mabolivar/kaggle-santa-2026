import sys, traceback
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
from dataclasses import replace
from santa.io import load_puzzles
from santa.verify import check_program
from santa import bd_mitm, virtual_registers as vr
from santa.path_relinking import lift, closure, kahn_order, emit
P = {p.id: p for p in load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')}
p = P[sys.argv[1]]; R=int(sys.argv[2])
th, cap, jq, xw, lk = bd_mitm.SEARCH_CONFIGS[0]
vp = replace(p, registers=R)
prog = bd_mitm.solve(vp, configs=[(th, cap+R-48, jq, xw, lk)], time_limit=60)
defs,pos = lift(vp, prog); starts=set(p.starting_values); roots=[t for t in p.targets if t not in starts]
needed = closure(defs, roots, starts, pos); nd={v:defs[v] for v in needed}
order = kahn_order(nd, needed, starts, pos)
# peak width
last={}
for i,v in enumerate(order):
    _,a,b=nd[v]; last[a]=i; last[b]=i
live=0; peak=0; born={}
import collections
ev=collections.Counter()
for i,v in enumerate(order):
    if v in last: ev[i]+=1; ev[last[v]+0]-=0
alive=set(x for x in starts if x in last); pk=0
for i,v in enumerate(order):
    _,a,b=nd[v]
    for x in {a,b}:
        if last[x]==i: alive.discard(x)
    if v in last: alive.add(v)
    pk=max(pk,len(alive)+1)
print('virtual len',len(prog),'needed',len(needed),'peak live',pk)
try:
    n = p.registers
    q = vr.belady(p, nd, order)
    print('belady', None if q is None else len(q))
    if q: check_program(p,q)
except Exception: traceback.print_exc()
