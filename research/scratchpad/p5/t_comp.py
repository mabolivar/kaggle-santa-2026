import sys,time;sys.path.insert(0,'src')
from santa.io import load_puzzles
from santa.p5_pulse_order import complete_from, root_machine
from santa.verify import check_program
ps=load_puzzles('data/practice_puzzles.csv')[::4]
ps=ps[int(sys.argv[1])::int(sys.argv[2])]
cfgs=eval(sys.argv[3])
for lazy,sb,b in cfgs:
    T=0;tot=0;mx=0
    for p in ps:
        t=time.time();m=complete_from(root_machine(p),budget=b,score_budget=sb,lazy=lazy);dt=time.time()-t
        check_program(p,m.program)
        T+=dt;mx=max(mx,dt);tot+=len(m.program)
    print(lazy,sb,b,tot,round(T/len(ps),3),round(mx,2),flush=True)
