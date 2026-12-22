"""Verified per-puzzle minimum of our file and public files. pub_merge.py PUZZLES OUT IN1 IN2 ..."""
import sys; sys.path.insert(0,'src')
from santa.io import load_puzzles, load_submission, write_submission
from santa.verify import check_program, score_submission
P=load_puzzles(sys.argv[1]); out=sys.argv[2]; files=sys.argv[3:]
subs=[load_submission(f) for f in files]; best={}; L=[]
for p in P:
    c=[check_program(p,s[p.id]) for s in subs]; k=c.index(min(c)); L.append(c); best[p.id]=subs[k][p.id]
for k,f in enumerate(files): print(f, sum(c[k] for c in L))
if len(files)==2: print('A shorter/equal/longer than B:', sum(a<b for a,b in L), sum(a==b for a,b in L), sum(a>b for a,b in L), 'saved over B', sum(max(0,b-a) for a,b in L))
write_submission(out,best); print('merged, replayed from disk:', score_submission(P,load_submission(out)))
