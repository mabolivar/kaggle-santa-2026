"""Per-puzzle min merge: python scripts/merge_min.py OUT.csv IN1.csv [IN2.csv ...] (first input must cover all puzzles). Verifies every program."""
import sys; sys.path.insert(0,'src')
from santa.io import load_puzzles, load_submission, write_submission
from santa.verify import check_program, score_submission
P=load_puzzles('data/puzzles.csv'); out=sys.argv[1]; files=sys.argv[2:]
subs={f:load_submission(f) for f in files}; best={}; wins={f:0 for f in files}
for p in P:
    cand=[]
    for f,s in subs.items():
        if p.id in s:
            try: cand.append((check_program(p,s[p.id]),f,s[p.id]))
            except Exception: pass
    c=min(cand,key=lambda x:x[0]); best[p.id]=c[2]; wins[c[1]]+=1
write_submission(out,best)
print(wins); print('score from disk', score_submission(P,load_submission(out)))
