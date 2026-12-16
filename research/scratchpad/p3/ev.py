import sys, time, json
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.p3_backward_budget import solve
from santa.verify import check_program
K=int(sys.argv[1]); TL=float(sys.argv[2]); out=sys.argv[3]; lim=int(sys.argv[4]) if len(sys.argv)>4 else 50
ps=load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')[::4][:lim]
with open(out,'w') as f:
    for p in ps:
        st={}; w=time.perf_counter(); c=time.process_time()
        prog=solve(p,K=K,time_limit=TL,adaptive=(len(sys.argv)<=5 or sys.argv[5]=="1"),stats=st)
        n=check_program(p,prog)
        st.update(id=p.id,fam=p.family,final=n,wall=time.perf_counter()-w,cpu=time.process_time()-c)
        f.write(json.dumps(st)+"\n"); f.flush()
