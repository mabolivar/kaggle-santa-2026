import sys, time, cProfile, pstats, signal
sys.path.insert(0,'src')
from santa.io import *
from santa import split_beam as sb
P={p.id:p for p in load_puzzles('data/puzzles.csv')}
p=P[sys.argv[1]]
def h(*a): raise KeyboardInterrupt
signal.signal(signal.SIGALRM,h); signal.alarm(int(sys.argv[2]))
pr=cProfile.Profile(); pr.enable()
try:
    pool=sb.construct(p)
except KeyboardInterrupt: pass
pr.disable()
pstats.Stats(pr).sort_stats('cumtime').print_stats(18)
