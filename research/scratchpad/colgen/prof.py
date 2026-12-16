import sys, cProfile, pstats
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
from santa import colgen
R='/home/user/kaggle-santa-2026/'
P={p.id:p for p in load_puzzles(R+'data/puzzles.csv')}
i=sys.argv[1]; names=sys.argv[2].split(',')
pool=[load_submission(R+f'submissions/{f}.csv')[i] for f in names]
st={}
cProfile.run('prog=colgen.improve(P[i],pool,30,stats=st,mode="full")','/tmp/claude-0/s/919499637705/scratchpad/colgen/prof.out')
print(len(prog),{k:v for k,v in st.items()})
pstats.Stats('/tmp/claude-0/s/919499637705/scratchpad/colgen/prof.out').sort_stats('cumtime').print_stats(18)
