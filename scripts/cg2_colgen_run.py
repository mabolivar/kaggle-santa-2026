"""One capped dual-priced column-generation run on practice_0030 (control only; user-directed
replacement for CG-2 stage B). Usage: cg2_colgen_run.py OUT_JSONL CPU_CAP"""
import hashlib, json, resource, sys, time
sys.path[:0] = ["src", "scripts"]
import cg2_run as r
from santa import cg2_colgen as cg
from santa.verify import check_program

out, cap = sys.argv[1], float(sys.argv[2])
resource.setrlimit(resource.RLIMIT_CPU, (int(cap) + 120, int(cap) + 150))
p = r._puzzle(); C = r.load_control()
f = open(out, "w")
def log(x):
    x["utc"] = time.strftime("%H:%M:%S", time.gmtime()); f.write(json.dumps(x) + "\n"); f.flush()
log(dict(start=True, control_len=check_program(p, C),
         control_sha=hashlib.sha256(json.dumps(C).encode()).hexdigest()))
res = cg.run(p, C, cap, log)
prog = res.pop("program")
if prog is not None:
    res["replay_len"] = check_program(p, prog)
    res["output_sha"] = hashlib.sha256(json.dumps(prog).encode()).hexdigest()
log(dict(summary=res))
