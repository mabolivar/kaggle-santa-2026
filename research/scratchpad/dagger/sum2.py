import json
D='/tmp/claude-0/s/919499637705/scratchpad/dagger/'
R={}
for k in (0,1): R.update(json.load(open(D+f'test2_p{k}.json')))
P=sorted(R)
def tot(c): return sum(R[p][c] for p in P)
print('n', len(P))
cols=['pi4','pi7','pi4_lns0','pi7_lns0','pi4_lns1','pi7_lns1']
for c in cols: print(c, tot(c))
for a,b in (('pi4','pi7'),('pi4_lns0','pi7_lns0'),('pi4_lns1','pi7_lns1')):
    W=sum(R[p][b]<R[p][a] for p in P); L=sum(R[p][b]>R[p][a] for p in P)
    print(b,'vs',a, f'{(tot(b)/tot(a)-1)*100:+.2f}%', f'W/L {W}/{L}')
m4=sum((R[p]['pi4_lns0']+R[p]['pi4_lns1'])/2 for p in P); m7=sum((R[p]['pi7_lns0']+R[p]['pi7_lns1'])/2 for p in P)
W=sum(R[p]['pi7_lns0']+R[p]['pi7_lns1']<R[p]['pi4_lns0']+R[p]['pi4_lns1'] for p in P); L=sum(R[p]['pi7_lns0']+R[p]['pi7_lns1']>R[p]['pi4_lns0']+R[p]['pi4_lns1'] for p in P)
print('mean lns pi4 %.1f pi7 %.1f %+.2f%% W/L %d/%d'%(m4,m7,(m7/m4-1)*100,W,L))
print('pi4 seed spread %+.2f%%'%((tot('pi4_lns1')/tot('pi4_lns0')-1)*100), 'pi7 seed spread %+.2f%%'%((tot('pi7_lns1')/tot('pi7_lns0')-1)*100))
print('per-puzzle min(pi4,pi7) lns0', sum(min(R[p]['pi4_lns0'],R[p]['pi7_lns0']) for p in P), 'best of 4', sum(min(R[p][c] for c in cols[2:]) for p in P))
for p in P: print('|', p, '|', ' | '.join(str(R[p][c]) for c in cols), '|')
