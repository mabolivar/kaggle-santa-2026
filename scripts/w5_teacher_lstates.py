"""Rebuild L's student states from its decision records (replay chosen plans from the root), stratify by remaining
targets, label the menu the student saw (and a fresh G menu at the successor for a fixed subset).
Usage: w5_teacher_lstates.py stratify | label <stratum> [limit]"""
import json, sys, time, resource, collections
resource.setrlimit(resource.RLIMIT_AS, (6 << 30, 6 << 30))
from santa import w5_contract as W
from santa.io import load_puzzles
SRC = "docs/plans/w5_teacher-data/l_probe_traces_src.jsonl"
P = {p.id: p for p in load_puzzles("data/practice_puzzles.csv")}


def plan_from(rec):
    return W.make_plan([tuple(w) for w in rec["writes"]], rec["kind"], rec["source"], covers=[int(t) for t in rec["covers"]],
                       meta=rec.get("meta") or {})


def rebuild():
    """-> list of dict(rec, state, menu, ok). Failures are 'transfer' failures, counted not hidden."""
    recs = [json.loads(l) for l in open(SRC)]
    by = collections.defaultdict(list)
    for r in recs:
        by[(r["parent"], r["episode"], r["trajectory"])].append(r)
    out = []
    for key, rs in by.items():
        rs.sort(key=lambda r: int(r["step"]))
        s = W.root_state(P[key[0]])
        for r in rs:
            ok = s.state_key == r["state_key"]
            try:
                menu = [plan_from(m) for m in r["menu"]]
                for m in menu:
                    W.check_plan(s, m)
            except Exception as e:  # noqa
                menu, ok = [], False
            out.append({"rec": r, "state": s, "menu": menu, "ok": ok})
            ch = [m for m in menu if m.plan_id == r["chosen"]]
            if not ch:
                out[-1]["ok"] = False
                break
            s = W.apply(s, ch[0])
    return out


def stratum(n):
    return "le3" if n <= 3 else "4to8" if n <= 8 else "gt8"


if __name__ == "__main__":
    mode = sys.argv[1]
    rows = rebuild()
    if mode == "stratify":
        c = collections.Counter((r["rec"]["parent"], stratum(len(r["state"].remaining)), r["ok"]) for r in rows)
        for k, v in sorted(c.items()): print(k, v)
    elif mode == "label":
        from santa.w5_generate import GroupGenerator
        from santa.w5_teacher import ProofTeacher
        from santa import w5_loop as LP
        import os
        os.makedirs("docs/plans/w5_exchange/w5_teacher", exist_ok=True)
        gen, T = GroupGenerator(), ProofTeacher()
        outf = open("docs/plans/w5_exchange/w5_teacher/labels.jsonl", "a")
        idxf = open("docs/plans/w5_exchange/w5_teacher/states.jsonl", "a")
        t00 = time.process_time(); fails = collections.Counter(); nstate = 0
        order = {"le3": 0, "4to8": 1, "gt8": 2}
        for r in sorted(rows, key=lambda r: (order[stratum(len(r["state"].remaining))], r["rec"]["parent"], int(r["rec"]["step"]))):
            st, rec, step = r["state"], r["rec"], int(r["rec"]["step"]); sg = stratum(len(st.remaining))
            if not r["ok"]:
                fails["transfer"] += 1; continue
            if sg == "gt8" and step % 8 != 0:
                continue
            for role in ("pre", "succ"):
                if role == "succ" and step % 2 != 0:
                    continue
                try:
                    if role == "pre":
                        s, menu = st, r["menu"]
                    else:
                        ch = next(m for m in r["menu"] if m.plan_id == rec["chosen"])
                        s = W.apply(st, ch)
                        if s.done:
                            continue
                        menu = LP.checked_menu(gen, s, {"menu_max": 8})
                except Exception as e:  # noqa
                    fails["generation" if role == "succ" else "transfer"] += 1; continue
                t0 = time.process_time()
                try:
                    lab = T.label(s, menu, {})
                except Exception as e:  # noqa
                    fails["proof"] += 1; print("label failure", repr(e)[:200]); continue
                for x in lab:
                    outf.write(W.dumps(x) + "\n")
                idxf.write(json.dumps({"state_key": s.state_key, "parent": s.parent, "step": step, "role": role,
                                       "stratum": stratum(len(s.remaining)), "rem": len(s.remaining),
                                       "chosen": rec["chosen"] if role == "pre" else None,
                                       "n_plans": len(menu), "label_cpu": round(time.process_time() - t0, 2)}) + "\n")
                outf.flush(); idxf.flush(); nstate += 1
                print(s.parent, step, role, sg, [x["proof_status"][:2] for x in lab], round(time.process_time() - t0, 1), flush=True)
        tot = time.process_time() - t00
        open("docs/plans/w5_teacher-data/ledger.jsonl", "a").write(json.dumps({"run": "lstates_label", "states_labelled": nstate, "failures": dict(fails), "cpu_s": round(tot, 1)}) + "\n")
        print("done", nstate, dict(fails), round(tot, 1))
