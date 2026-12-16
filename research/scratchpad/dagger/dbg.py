import sys, traceback
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa import dagger
from santa.solver import Machine
P = {p.id: p for p in load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')}
p = P[sys.argv[1]]
pol = dagger.load_pol(name='r1A_l1'); pol['alpha'] = 0.25
orig = Machine.emit_tree
def et(self, node):
    try:
        return orig(self, node)
    except KeyError:
        print('TREE', node); print('S has', sorted(self.where)[:20]); raise
Machine.emit_tree = et
try:
    dagger.solve(p, pol)
except Exception:
    traceback.print_exc(limit=-4)
