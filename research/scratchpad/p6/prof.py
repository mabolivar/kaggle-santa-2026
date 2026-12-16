import sys, cProfile, pstats
sys.path.insert(0, "/home/user/kaggle-santa-2026/src")
from santa.io import load_puzzles
from santa.p6_pulse_target import solve
p = load_puzzles("/home/user/kaggle-santa-2026/data/practice_puzzles.csv")[::4][0]
cProfile.run("solve(p, time_limit=1000, node_budget=300, width=0, compare_v2=False)", "prof.out")
pstats.Stats("prof.out").sort_stats("tottime").print_stats(12)
