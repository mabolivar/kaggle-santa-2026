import sys, time, cProfile, pstats
sys.path.insert(0,'src')
from santa.io import load_puzzles
from santa import split_beam as sb
P={p.id:p for p in load_puzzles('data/puzzles.csv')}
p=P[sys.argv[1]]
print(len(p.targets), len(p.starting_values), p.value_limit.bit_length())
cProfile.run('sb.construct(p,128)', '/tmp/claude-0/s/919499637705/scratchpad/sb/la.prof')
s=pstats.Stats('/tmp/claude-0/s/919499637705/scratchpad/sb/la.prof'); s.sort_stats('cumtime').print_stats(12)
