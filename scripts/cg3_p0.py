"""CG-3 P0 (owner 7877679389): rebuild the final dual-priced pool of the CG-2 run once.
Frozen code: src/santa/cg2_colgen.py and cg2_owner.py at bb13609 (checked by git diff before launch).
Same inputs (archived 113 control, practice_0030), same order, LP solves and cut loop through round
index 19. Periodic integer masters are skipped: in cg2_colgen.run they only set the hint/best program
and never enter pricing or the LP. Each round record is compared to the contemporaneous log.
Usage: cg3_p0.py OUT_DIR"""
import hashlib, json, resource, sys, time
sys.path[:0] = ["src", "scripts"]
CAP = 900
resource.setrlimit(resource.RLIMIT_CPU, (CAP - 5, CAP))
import cg2_run as r
from santa import cg2_colgen as cg
from santa.verify import check_program

out = sys.argv[1]
ORIG = "docs/plans/fwd_pulse/cg1/cg2_run/stage_CG.jsonl"
orig = {d["round"]: d for d in map(json.loads, open(ORIG)) if "round" in d and "stop" not in d}
KEYS = ["lp", "cuts", "converged", "pool", "negative", "added", "best_rc", "top", "frac_ops_top"]

def cpu():
    a, b = resource.getrusage(resource.RUSAGE_SELF), resource.getrusage(resource.RUSAGE_CHILDREN)
    return a.ru_utime + a.ru_stime + b.ru_utime + b.ru_stime

cg.own.solve_master = lambda *a, **k: (None, None, "SKIPPED_P0")   # cannot influence generation
cg.RESERVE = 5.0                                                     # only decides when the loop stops
box = {}
_price = cg.price
def price(*a, **k):
    box["pool"] = a[6]
    return _price(*a, **k)
cg.price = price

class Done(Exception):
    pass

f = open(f"{out}/p0_rounds.jsonl", "w")
mism = []
n_match = [0]
def log(x):
    x.pop("master", None); x.pop("model", None); x.pop("physical", None)
    if "round" in x:
        o = orig.get(x["round"], {})
        diff = [k for k in KEYS if json.loads(json.dumps(x.get(k))) != o.get(k)]
        x["match_orig"] = not diff
        n_match[0] += not diff
        if diff:
            mism.append((x["round"], diff))
    x["cpu_total"] = round(cpu(), 2); x["utc"] = time.strftime("%H:%M:%S", time.gmtime())
    f.write(json.dumps(x) + "\n"); f.flush()
    if mism:
        raise Done("mismatch")
    if x.get("round") == 19:
        raise Done("round19")

p = r._puzzle(); C = r.load_control()
assert check_program(p, C) == 113
why = "cap"
try:
    cg.run(p, C, CAP - 15, log)
except Done as e:
    why = str(e)
pool = sorted(box.get("pool", ()))
canon = json.dumps([list(x) for x in pool], separators=(",", ":"))
sha = hashlib.sha256(canon.encode()).hexdigest()
open(f"{out}/pool_round19.json", "w").write(canon + "\n")
summ = dict(end=why, recipes=len(pool), pool_sha256=sha, rounds_matched=n_match[0],
            mismatches=mism, cpu_total=round(cpu(), 2))
f.write(json.dumps(dict(summary=summ)) + "\n"); f.close()
print(json.dumps(summ))
