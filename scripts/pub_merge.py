"""Verified per-puzzle minimum over many files; invalid programs are skipped and counted.
pub_merge.py PUZZLES OUT IN1 IN2 ...   (IN1 must be complete and valid)"""
import csv, json, sys
sys.path.insert(0, "src"); csv.field_size_limit(10**9)
from santa.io import load_puzzles, load_submission, write_submission
from santa.verify import check_program, score_submission
P = load_puzzles(sys.argv[1]); out = sys.argv[2]; best = {}; wins = {}; distinct = {p.id: set() for p in P}
for f in sys.argv[3:]:
    try: s = load_submission(f)
    except Exception as e: print("unreadable", f, repr(e)[:100]); continue
    tot = bad = n = 0
    for p in P:
        if p.id not in s: continue
        try: L = check_program(p, s[p.id])
        except Exception: bad += 1; continue
        n += 1; tot += L; distinct[p.id].add((L, json.dumps(s[p.id])))
        if p.id not in best or L < best[p.id][0]: best[p.id] = (L, s[p.id], f)
    print(f"{tot:>8} valid={n} bad={bad} {f}")
for L, _, f in best.values(): wins[f] = wins.get(f, 0) + 1
write_submission(out, {k: v[1] for k, v in best.items()})
print("first-best sources", {k.split('/kg/')[-1]: v for k, v in wins.items()})
print("merged, replayed from disk:", score_submission(P, load_submission(out)))
