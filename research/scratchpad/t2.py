import signal,time,sys
from santa.io import load_puzzles
from santa.solver import solve
from santa.verify import check_program
signal.signal(signal.SIGALRM, lambda *a: (_ for _ in ()).throw(TimeoutError()))
P=load_puzzles(sys.argv[1]); seen={}
for p in P[int(sys.argv[2]):int(sys.argv[3])]:
    signal.alarm(20); t=time.time()
    try: r=f"ok {check_program(p,solve(p))} lb={len(set(p.targets)-set(p.starting_values))}"
    except BaseException as e: r=f"FAIL {type(e).__name__} {str(e)[:80]}"
    signal.alarm(0); print(p.id,p.family,r,f"{time.time()-t:.1f}s",flush=True)
