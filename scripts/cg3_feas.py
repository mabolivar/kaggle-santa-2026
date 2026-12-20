"""CG-3 reconstruction feasibility test (owner 7877916824). One run, 1 core, 600 CPU-s incl. children.
Pool: docs/plans/fwd_pulse/cg1/cg3/pool_round19.json, unchanged; must have 1,074 recipes and canonical
SHA-256 06470472...8931. Model: cg2_owner.solve_master's integer model, copied verbatim so that a
solution callback can replay each incumbent at <=112. The objective (min sum y) and the archived-113
control hint are unchanged. Stops at the first valid 48-register replay <=112, proven optimum/
infeasibility, or cap. Usage: cg3_feas.py OUT_DIR"""
import hashlib, json, resource, sys, time
sys.path[:0] = ["src", "scripts"]
CAP = 600
resource.setrlimit(resource.RLIMIT_CPU, (CAP - 3, CAP))
from ortools.sat.python import cp_model
import cg2_run as r
from santa import cg2_owner as own
from santa.verify import check_program

POOL = "docs/plans/fwd_pulse/cg1/cg3/pool_round19.json"
SHA = "06470472334c00db67f21473e631db0de428802ae5e4e65f07bed50d8f568931"
out = sys.argv[1]
def cpu():
    a, b = resource.getrusage(resource.RUSAGE_SELF), resource.getrusage(resource.RUSAGE_CHILDREN)
    return a.ru_utime + a.ru_stime + b.ru_utime + b.ru_stime
f = open(f"{out}/feas.jsonl", "w")
def log(x):
    x["cpu_total"] = round(cpu(), 2); x["utc"] = time.strftime("%H:%M:%S", time.gmtime())
    f.write(json.dumps(x) + "\n"); f.flush(); print(json.dumps(x), flush=True)

raw = open(POOL).read().strip()
pool = [tuple(x) for x in json.loads(raw)]
canon = json.dumps([list(x) for x in sorted(pool)], separators=(",", ":"))
ok = len(pool) == 1074 and len(set(pool)) == 1074 and canon == raw and hashlib.sha256(canon.encode()).hexdigest() == SHA
log(dict(pool_verified=ok, recipes=len(pool), sha=hashlib.sha256(canon.encode()).hexdigest()))
if not ok:
    log(dict(end="pool_mismatch")); sys.exit(1)
p = r._puzzle(); C = r.load_control()
assert check_program(p, C) == 113
base, pos = own.recipes_of(p, C)
hint = sorted(base)
missing = [x for x in hint if x not in set(pool)]
log(dict(control_len=113, hint_recipes=len(hint), hint_missing_from_pool=len(missing)))

# ---- verbatim copy of cg2_owner.solve_master model (bb13609) ----
recipes = set(pool)
S = set(p.starting_values)
T = [t for t in set(p.targets) if t not in S]
vals = {r_[0] for r_ in recipes} | {x for r_ in recipes for x in (r_[2], r_[3])} | set(T)
vals -= S
vals = sorted(vals)
m = cp_model.CpModel()
y = {v: m.NewBoolVar(f"y{v}") for v in vals}
lv = {v: m.NewIntVar(0, len(vals), f"l{v}") for v in vals}
rec = sorted(recipes)
z = []
by = {v: [] for v in vals}
for k, (v, op, a, b) in enumerate(rec):
    zk = m.NewBoolVar(f"z{k}")
    z.append(zk)
    by[v].append(zk)
    for x in (a, b):
        if x not in S:
            m.AddImplication(zk, y[x])
            if x == v:
                m.Add(zk == 0)
            else:
                m.Add(lv[v] >= lv[x] + 1).OnlyEnforceIf(zk)
for v in vals:
    m.Add(sum(by[v]) == y[v]) if by[v] else m.Add(y[v] == 0)
for t in T:
    m.Add(y[t] == 1)
m.Minimize(sum(y.values()))
hv = {v for v, _, _, _ in hint}
for v in vals:
    m.AddHint(y[v], int(v in hv))
hs = set(hint)
for k, r_ in enumerate(rec):
    m.AddHint(z[k], int(r_ in hs))
# ---- end copy ----

# integrity: identical proto to the one cg2_owner.solve_master builds (solve intercepted, not run)
_cap = {}
_orig_solve = cp_model.CpSolver.Solve
def _grab(self, model, *a, **k):
    _cap["proto"] = model.Proto().SerializeToString(deterministic=True)
    raise RuntimeError("intercepted")
cp_model.CpSolver.Solve = _grab
try:
    own.solve_master(p, set(pool), hint, 1.0)
except RuntimeError:
    pass
cp_model.CpSolver.Solve = _orig_solve
same = _cap.get("proto") == m.Proto().SerializeToString(deterministic=True)
log(dict(model_identical_to_solve_master=same))
if not same:
    log(dict(end="model_mismatch")); sys.exit(1)

best = {}
class CB(cp_model.CpSolverSolutionCallback):
    def __init__(self):
        super().__init__(); self.n = 0
    def on_solution_callback(self):
        self.n += 1
        obj = int(self.ObjectiveValue())
        rec_ = dict(incumbent=self.n, model=obj, bound=int(self.BestObjectiveBound()))
        if obj <= 112:
            chosen = [rec[k] for k in range(len(rec)) if self.Value(z[k])]
            prog, L = own.decode(p, chosen, pos)
            rec_["physical"] = L
            if prog is not None and L is not None and L <= 112:
                best.update(prog=prog, L=L, model=obj)
                log(rec_); self.StopSearch(); return
        log(rec_)

sol = cp_model.CpSolver()
sol.parameters.num_workers = 1
sol.parameters.random_seed = own.SEED
sol.parameters.max_time_in_seconds = max(10.0, CAP - 25 - cpu())
log(dict(solve_start=True, vars=len(vals) + len(rec), time_limit=round(sol.parameters.max_time_in_seconds, 1)))
st = sol.Solve(m, CB())
res = dict(status=sol.StatusName(st), objective=(int(sol.ObjectiveValue()) if st in (cp_model.OPTIMAL, cp_model.FEASIBLE) else None),
           bound=int(sol.BestObjectiveBound()) if st != cp_model.MODEL_INVALID else None)
if best:
    prog = best["prog"]
    res.update(replay_len=check_program(p, prog), model_len=best["model"],
               output_sha=hashlib.sha256(json.dumps(prog).encode()).hexdigest(), solution=f"{out}/best_program.json")
    open(f"{out}/best_program.json", "w").write(json.dumps(prog) + "\n")
log(dict(summary=res))
