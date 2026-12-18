#!/usr/bin/env python
"""R2.2 replay audit: regenerate each check-arm program from the recorded decisions, save witnesses, compare sha and
length with checks_results.json (read only). Charged to the R2.2 ledger (phase tests)."""
import json, os, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts")); sys.path.insert(0, str(ROOT / "src"))
import w5r22_run as R22
from santa import w5_contract as W
from santa.verify import check_program
from santa.w5r_collect import ProdEnv
from santa.w5r_features import action_id
R22.lane_env()
fit, puzzles, inc = R22.R.load_fit_puzzles()
env = ProdEnv(puzzles)
D = R22.DATA
res = json.load(open(D / "checks_results.json"))
(D / "witness").mkdir(exist_ok=True)
out, ok_n = [], 0
guard = R22.R.make_guard("tests")
for par, arms in res["parents"].items():
    for name, rec in arms.items():
        guard(40.0)
        s = W.root_state(puzzles[par])
        err = None
        try:
            for d in rec["decisions"]:
                menu = env.menu(s)
                ids = [action_id(p) for p in menu]
                if ids != d["menu"] or ids[d["chosen_index"]] != d["chosen"]:
                    raise RuntimeError("menu/decision mismatch")
                s = W.apply(s, menu[d["chosen_index"]])
            end = s if s.done else env.complete(s)
            prog, info = W.finish(puzzles[par], end)
            n = check_program(puzzles[par], prog)
            sha = W.program_sha(prog)
            with open(D / "witness" / (sha[:16] + ".json"), "w") as f:
                json.dump([list(i) for i in prog], f, separators=(",", ":"))
        except Exception as e:
            err, n, sha = str(e), None, None
        match = err is None and sha == rec["program_sha"] and n == rec["length"]
        ok_n += match
        out.append({"parent": par, "arm": name, "recorded_len": rec["length"], "replay_len": n, "recorded_sha": rec["program_sha"][:16],
                    "replay_sha": sha[:16] if sha else None, "match": match, "error": err})
cpu = time.process_time()
(D / "replay_audit.json").write_text(json.dumps({"reproduced": ok_n, "total": len(out), "cpu_s": round(cpu, 2), "rows": out}, indent=1))
R22.R.ledger_add("tests", "replay_audit", cpu, {"reproduced": ok_n, "total": len(out)})
print(ok_n, "/", len(out), "cpu", round(cpu, 2))
for r in out:
    if not r["match"]: print(r)
