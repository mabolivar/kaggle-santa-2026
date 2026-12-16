import sys,time,faulthandler
sys.path.insert(0,'src')
from santa.io import load_puzzles
from santa.p4_hub_share import solve
from santa.verify import check_program
ps={p.id:p for p in load_puzzles('data/puzzles.csv')}
faulthandler.dump_traceback_later(8,repeat=True)
for i in sys.argv[1:]:
    t=time.time();st={}
    pr=solve(ps['scored_'+i],stats=st);check_program(ps['scored_'+i],pr)
    print(i,round(time.time()-t,1),len(pr),st,flush=True)
