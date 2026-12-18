"""Lane H runner. usage: python scripts/w5h_run.py {dev|check} [--debug PARENT]

Seed 0 (all procedures are deterministic). One parent at a time. Appends one ledger row per parent.
The internal-check split can be run once: the script refuses if its result file already exists.
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from santa import w5h_ledger as L  # noqa: E402
from santa import w5h_share as H  # noqa: E402

DATA = ROOT / "docs/plans/w5h_data"
DEV_CAP = 960.0          # 1,200 - 20% reserve


def main():
    split = sys.argv[1]
    man = json.load(open(ROOT / "docs/plans/w5_manifest.json"))
    fro = json.load(open(ROOT / "docs/plans/w5h_manifest.json"))
    ids = fro["parents"][split]
    out = DATA / f"{split}_results.jsonl"
    wit = DATA / f"{split}_witnesses.jsonl"
    if split == "check" and out.exists():
        raise SystemExit("internal checks run once; results exist")
    done = set()
    if out.exists():
        done = {json.loads(l)["parent"] for l in out.read_text().splitlines() if l.strip()}
    pz = H.load_fit_puzzles(ids)
    t_start = time.process_time()
    L_row = lambda label, cpu, **kw: open(L.LEDGER, "a").write(json.dumps({"label": label, "cpu_s": round(cpu, 3), **kw}) + "\n")
    L_row(f"{split}_startup", t_start)
    for pid in ids:
        if pid in done:
            continue
        cap = DEV_CAP if split == "dev" else L.BUDGET_TOTAL
        if L.total_cpu() >= cap:
            print("budget exhausted before", pid)
            break
        c0 = time.process_time()
        r = H.run_parent(pz[pid])
        cpu = time.process_time() - c0
        L_row(f"{split}_run", cpu, parent=pid)
        # witnesses: every improving program, full
        with open(wit, "a") as f:
            for a in "SIJ":
                x = r.get(a, {})
                if x.get("len", 10 ** 9) < r["B"]["len"] and not x.get("fallback") and "_prog" in x:
                    f.write(json.dumps({"parent": pid, "arm": a, "len": x["len"], "base_len": r["B"]["len"],
                                        "program_sha": x["program_sha"], "commit": x["_commit"],
                                        "program": x["_prog"]}) + "\n")
        for a in "SIJ":
            r.get(a, {}).pop("_prog", None)
            r.get(a, {}).pop("_commit", None)
        with open(out, "a") as f:
            f.write(json.dumps(r, default=str) + "\n")
        print(pid, {a: r[a]["len"] for a in "BSIJ"}, r.get("status"), round(cpu, 1), flush=True)


if __name__ == "__main__":
    main()
