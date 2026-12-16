"""Raw split_beam settings on a fixed 30-puzzle test set; appends verified lengths to a jsonl log.
    python scripts/portfolio_eval.py NAME 'K=128,beta=7,...' [i/n]
"""
import json, math, random, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from santa.io import load_puzzles
from santa.split_beam import solve
from santa.verify import check_program

NAMED = [51, 218, 321, 263, 729, 982, 94, 553, 436]

def mean_bits(p):
    ts = [t for t in p.targets if t not in p.starting_values]
    return sum(math.log2(t) for t in ts) / max(1, len(ts))

def testset(P):
    by = {p.id: p for p in P}
    ids = [f"scored_{i:04d}" for i in NAMED]
    rnd = random.Random(2026)
    for lo, hi, n in [(30, 40, 7), (40, 50, 7), (50, 70, 7)]:
        c = sorted(p.id for p in P if p.id.startswith("scored_") and lo <= mean_bits(p) < hi and p.id not in ids)
        ids += rnd.sample(c, n)
    return [by[i] for i in ids]

if __name__ == "__main__":
    name, spec = sys.argv[1], sys.argv[2]
    k, n = map(int, (sys.argv[3] if len(sys.argv) > 3 else "0/1").split("/"))
    kw = eval("dict(" + spec + ")")
    P = testset(load_puzzles("data/puzzles.csv"))[k::n]
    out = Path("report/portfolio_runs"); out.mkdir(exist_ok=True)
    log = out / f"{name}.jsonl"
    done = {json.loads(l)["id"] for l in log.read_text().splitlines()} if log.exists() else set()
    for p in P:
        if p.id in done: continue
        t = time.time()
        prog = solve(p, **kw)
        check_program(p, prog)
        with log.open("a") as f:
            f.write(json.dumps({"id": p.id, "len": len(prog), "t": round(time.time() - t, 1)}) + "\n")
        print(name, p.id, len(prog), round(time.time() - t, 1), flush=True)
