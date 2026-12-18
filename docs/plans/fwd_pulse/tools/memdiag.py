import sys, time, resource
sys.path[:0] = ["src", "scripts"]
import e_frontier as E
from santa import fwd_pulse as F
p, q, _, _, _ = E.instance("practice_0076@297")
eng_ref = {}
orig = F._Engine.__init__
def init(self, *a, **k):
    orig(self, *a, **k); eng_ref['e'] = self
F._Engine.__init__ = init
def rss(): return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
for cap in (10, 30, 60):
    eng_ref.clear()
    r = F.search(frozenset(q.starting_values), frozenset(q.targets), q.value_limit, cap_s=cap)
    e = eng_ref['e']
    dc = e.dcache
    nrec = sum(len(v) if hasattr(v, '__len__') else 1 for v in dc.values())
    print(f"cap {cap}s: peakRSS {rss()} MB | decide-cache keys {len(dc)} inner records {nrec} | LB table entries {sum(len(d) for d in e.table.by_goals.values())} | dominance labels {e.dom.n_labels if e.dom else 0} | heap {len(e.heap)} | lb_calls {r.stats['lb_calls']} expansions {r.stats['expansions']}", flush=True)
