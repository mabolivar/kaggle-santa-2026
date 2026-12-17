#!/usr/bin/env python3
"""T3 on practice_train (stem w4_teacher). Modes: build, windows, lns, mistake. Protocol: docs/plans/w4_teacher-data/protocol.md
Timed work: flock -n /home/user/wt3/bench2.lock taskset -c 2 python scripts/w4_teacher_real.py ...  Env: OMP_NUM_THREADS=1 PYTHONPATH=src"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from santa import rank_baseline as rb  # noqa: E402
from santa import w4_contract as C  # noqa: E402
from santa import w4_teacher as T  # noqa: E402
from santa import w4_teacher_window as W  # noqa: E402
from santa.io import load_puzzles  # noqa: E402
from santa.verify import check_program  # noqa: E402

DATA = ROOT / "docs/plans/w4_teacher-data"
WORK = Path("/home/user/wt3/w4t_work")
PUZ = {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}
AB = ["practice_0188", "practice_0052", "practice_0038", "practice_0046", "practice_0058", "practice_0135",
      "practice_0023", "practice_0127"]
TIER_C = {"practice_0012": (48, 54), "practice_0048": (84, 90), "practice_0091": (30, 36), "practice_0106": (42, 48)}
SUFFIX_K = [3, 4, 5, 6, 8, 10]
INTERNAL_K = [4, 6]


def ledger(step, cpu, note=""):
    with open(DATA / "ledger.jsonl", "a") as fh:
        fh.write(json.dumps({"step": step, "cpu_s": round(cpu, 3), "note": note, "solver": T.SOLVER_VERSION}) + "\n")


def control_shas():
    out = {}
    for line in open(ROOT / "docs/plans/rank_baseline-data/rank_baseline_controls_v1.jsonl"):
        r = json.loads(line)
        if r["arm"] == "anchor" and r["rule"] == "k128":
            out[r["puzzle"]] = r["program_sha"]
    return out


def load_inc(pid):
    return [tuple(i) for i in json.load(open(WORK / f"inc_{pid}.json"))["prog"]]


def cmd_build(a):
    sha = control_shas()
    for pid in a.ids:
        f = WORK / f"inc_{pid}.json"
        if f.exists():
            continue
        t0 = time.process_time()
        r = rb.run_control(PUZ[pid], "anchor", 128)
        json.dump(r, open(f, "w"))
        ok = r.get("sha") == sha[pid]
        ledger(f"build_{pid}", time.process_time() - t0, f"sha_reproduced={ok} physical={r.get('physical')}")
        print(pid, r.get("physical"), "sha match", ok, round(r["cpu"], 1), flush=True)


def window_list(pid, n):
    wl = []
    if pid in TIER_C:
        wl.append(("C", *TIER_C[pid]))
    if pid in AB:
        wl += [("A", n - k, n) for k in SUFFIX_K]
        for j in range(1, 9):
            i = n * j // 9
            for k in INTERNAL_K:
                if i + k <= n:                   # deviation fix: windows past the program end are dropped
                    wl.append(("B", i, i + k))
    return wl


def cmd_windows(a):
    DATA.mkdir(exist_ok=True)
    out = DATA / f"real_windows_{a.tag}.jsonl"
    done = set()
    if out.exists():
        for l in open(out):
            r = json.loads(l)
            done.add((r["puzzle"], r["tier"], r["s"], r["e"]))
    spent = 0.0
    ctr = T.Counters()
    ids = [i for i in a.ids]
    for pid in ids:
        p = PUZ[pid]
        prog = load_inc(pid)
        n = len(prog)
        t_alloc0 = time.process_time()
        ctrl = W.rebuild(p, prog, 0, 0, None)
        spent += time.process_time() - t_alloc0
        for tier, s, e in window_list(pid, n):
            if (pid, tier, s, e) in done:
                continue
            if spent >= a.max_cpu:
                print("CPU cap reached; partial coverage", flush=True)
                ledger(f"windows_{a.tag}", spent, "stopped at cap")
                return
            c0 = time.process_time()
            wi = W.window_info(p, prog, s, e)
            if a.min_h and wi['h'] < a.min_h:
                continue
            cert = W.query_window(p, wi, a.max_nodes, a.deadline, ctr, hmax=a.hmax)
            row = dict(puzzle=pid, tier=tier, s=s, e=e, k=wi["k"], goals=len(wi["goals"]), h=wi["h"], n_avail=len(wi["avail"]),
                       status=cert.status, lower=cert.lower, upper=cert.upper, outcome=cert.extra.get("outcome", cert.extra.get("unresolved")),
                       reason=cert.reason, cpu_query=round(cert.cpu, 4), nodes=cert.nodes, control_len=n,
                       alloc_control=ctrl.get("physical"), alloc_control_ok=ctrl.get("ok"))
            if cert.extra.get("outcome") == "strict":
                rb_ = W.rebuild(p, prog, s, e, [list(r) for r in cert.witness])
                row["witness"] = [list(r) for r in cert.witness]
                row["rebuild"] = {k: v for k, v in rb_.items() if k != "program"}
                if rb_.get("ok"):
                    row["corrected_len"] = rb_["physical"]
                    row["corrected_sha"] = rb.psha(rb_["program"])
                    json.dump([list(i) for i in rb_["program"]], open(DATA / f"prog_{pid}_{s}_{e}.json", "w"))
                    row["saving_local"] = wi["k"] - len(cert.witness)
                    row["saving_end_to_end_vs_control"] = n - rb_["physical"]
                    row["saving_end_to_end_vs_alloc_control"] = (ctrl.get("physical") - rb_["physical"]) if ctrl.get("ok") else None
            st = W.window_state(p, prog, wi, tier)
            row["state_key"] = st["state_key"]
            q = C.make_query(state_key=st["state_key"], candidate_set_hash=C.sha(sorted(wi["goals"]))[:16],
                             action_id="*window*", scope="fixed_window", proof_status=cert.status, lower=cert.lower,
                             upper=cert.upper, witness_ref={"witness": [list(r) for r in cert.witness]},
                             solver_config=dict(engine="helper_pulse.decide", budget=max(wi["h"] - 1, 0), max_nodes=a.max_nodes,
                                                solver=T.SOLVER_VERSION, projection="register_values_only"),
                             cpu=round(cert.cpu, 4), reason=cert.reason[:160])
            row["query_hash"] = q["row_hash"]
            spent += time.process_time() - c0
            with open(out, "a") as fh:
                fh.write(json.dumps(row) + "\n")
            print(pid, tier, s, e, "h", wi["h"], cert.status, row["outcome"], round(spent, 1), flush=True)
    ledger(f"windows_{a.tag}", spent, json.dumps(vars(ctr)))


def all_window_rows():
    import glob
    rows = []
    for f in sorted(glob.glob(str(DATA / "real_windows_*.jsonl"))):
        for l in open(f):
            r = json.loads(l)
            r["_file"] = Path(f).name
            if r["e"] <= r["control_len"]:       # windows clipped by the program end (early bug) are excluded
                rows.append(r)
    return rows


def _first_writes(wi, recs):
    """Witness recipes whose operands are all available at entry (the ready first writes)."""
    return [r for r in recs if r[1] in wi["avail"] and r[2] in wi["avail"]]


def cmd_forced(a):
    import random
    rows = [r for r in all_window_rows() if (r["outcome"] in ("optimal", "strict") or (r["h"] == 0 and r["status"] == T.EXACT))]
    out_q = DATA / "forced_queries.jsonl"
    out_e = DATA / "episodes_real.jsonl"
    t_cpu0 = time.process_time()
    epi = 0
    seen_keys = set()
    for r in rows:
        key = (r["puzzle"], r["s"], r["e"])
        if key in seen_keys:
            continue
        seen_keys.add(key)
        pid = r["puzzle"]
        p = PUZ[pid]
        prog = load_inc(pid)
        wi = W.window_info(p, prog, r["s"], r["e"])
        st = W.window_state(p, prog, wi, r["tier"])
        ck = T.content_key(sorted(wi["avail"]), wi["goals"], p.value_limit, "fixed_window")
        V = r["upper"] if r["outcome"] == "strict" else wi["k"]
        if r["outcome"] == "strict":
            V = len(r["witness"])
        op, i, j, d = prog[r["s"]]
        x_inc = W._ap(op, wi["regs"][i], wi["regs"][j])
        recs = r.get("witness") or []
        expert = {rec[3] for rec in _first_writes(wi, recs)}
        rng = random.Random(int(hashlib.sha256(f"{pid}|{r['s']}|{r['e']}|{a.seed}".encode()).hexdigest()[:12], 16))
        vals = sorted(wi["avail"])
        legal = sorted({v for A in vals for B in vals for v in (A + B, A - B, A * B, A // B if B and A % B == 0 else 0)
                        if 0 < v <= p.value_limit and v not in wi["avail"]})
        cand = [("incumbent", x_inc)] + [("expert_witness", z) for z in sorted(expert) if z != x_inc]
        cand += [(f"random{n}", rng.choice(legal)) for n in range(a.n_random)]
        proposed = C.make_action(op, wi["regs"][i], wi["regs"][j], p.value_limit)
        for who, x in cand:
            if r["h"] == 0 and r["outcome"] is None:
                fq = dict(status=T.EXACT, regret=0 if x in wi["goals"] else 1, minimiser=x in wi["goals"], cpu=0.0,
                          reason="h=0: only goal-producing writes avoid waste")
            else:
                fq = W.forced_window_q(p, wi, V, x, a.max_nodes, a.deadline)
            # executed action canonical form (find a legal canonical writes giving x from avail)
            ex = None
            for A in vals:
                for B in vals:
                    for o in "+-*/":
                        if W._safe(o, A, B) == x:
                            ex = C.make_action(o, A, B, p.value_limit)
                            break
                    if ex:
                        break
                if ex:
                    break
            q = C.make_query(state_key=st["state_key"], candidate_set_hash=C.sha(sorted(map(str, legal)))[:16],
                             action_id=ex["action_id"] if ex else "none", scope="fixed_window", proof_status=fq["status"],
                             lower=None if fq["regret"] is None else V + fq["regret"], upper=None if fq["regret"] is None else V + fq["regret"],
                             witness_ref="window_V=%d" % V,
                             solver_config=dict(engine="helper_pulse.decide", V=V, regret=fq["regret"], minimiser=fq["minimiser"],
                                                who=who, content_key=ck, projection="register_values_only", solver=T.SOLVER_VERSION),
                             cpu=round(fq["cpu"], 4), reason=fq["reason"])
            ep = C.make_episode(parent=pid, split="train", episode=epi, policy_version="incumbent_k128" if who == "incumbent" else "forced_student_" + who,
                                beta=0 if who == "incumbent" else 1, step=r["s"], state_key=st["state_key"],
                                proposed_action=proposed, executed_action=ex, expert_queried=True,
                                parent_snapshot=dict(prefix_sha=hashlib.sha256(json.dumps([list(t) for t in prog[:r["s"]]]).encode()).hexdigest()[:16],
                                                     s=r["s"], e=r["e"], content_key=ck),
                                intervention=dict(scope="fixed_window", V=V, regret=fq["regret"], status=fq["status"],
                                                  expert_first_writes=sorted(expert), who=who, query_hash=q["row_hash"],
                                                  note="regret in {0,1}: window optimum V proved EXACT; physical dest not modelled"))
            epi += 1
            with open(out_q, "a") as fh:
                fh.write(C.dumps(q) + "\n")
            with open(out_e, "a") as fh:
                fh.write(C.dumps(ep) + "\n")
            print(pid, r["s"], who, x, fq["status"], fq["regret"], flush=True)
    ledger("forced", time.process_time() - t_cpu0, f"episodes={epi}")


def _dead_slot(p, prog, s):
    """A register not read by prog[s:] before being overwritten (its current value is dead)."""
    regs, _ = W.regs_before(p, prog, s)
    for d in range(p.registers):
        dead = True
        for op, i, j, dd in prog[s:]:
            if i == d or j == d:
                dead = False
                break
            if dd == d:
                break
        if dead and regs[d] is not None and regs[d] not in p.targets:
            return d, regs
    return None, regs


def cmd_mistake(a):
    """Student-mistake correction traces: spurious write inserted before a window; teacher rewind certifies regret,
    correction rebuilt through the common allocator and verified."""
    t0 = time.process_time()
    rows = []
    for pid, s_off, k in [(a_[0], a_[1], a_[2]) for a_ in a.cases]:
        pass
    out = DATA / "mistake_traces.jsonl"
    for spec in a.cases:
        pid, kind, k = spec.split(":")
        k = int(k)
        p = PUZ[pid]
        prog = load_inc(pid)
        n = len(prog)
        s = n - k if kind == "suffix" else int(kind)
        e = s + k
        wi = W.window_info(p, prog, s, e)
        d, regs = _dead_slot(p, prog, s)
        row = dict(puzzle=pid, s=s, e=e, k=k, h=wi["h"], control_len=n)
        if d is None:
            row["failure"] = "no dead register at the snapshot"
        else:
            vals = [(i, v) for i, v in enumerate(regs) if v is not None]
            x = None
            for (i, A), (j, B) in ((u, w) for u in vals for w in vals):
                z = A + B
                if z <= p.value_limit and z not in wi["avail"] and z not in p.targets:
                    x, src = z, (i, j)
                    break
            student = prog[:s] + [("+", src[0], src[1], d)] + prog[s:]
            try:
                row["student_len"] = check_program(p, student)
                row["student_valid"] = True
            except Exception as ex_:  # noqa: BLE001
                row["student_valid"] = False
                row["failure"] = f"student invalid: {ex_}"[:150]
        if "failure" not in row:
            V = k if wi["h"] <= 0 else None
            cert = W.query_window(p, wi, a.max_nodes, a.deadline)
            row["window_status"], row["window_V"] = cert.status, cert.upper
            if cert.status == T.EXACT and cert.extra.get("outcome") != "strict":
                V = cert.upper
                fq = W.forced_window_q(p, wi, V, x, a.max_nodes, a.deadline) if wi["h"] > 0 else dict(
                    status=T.EXACT, regret=1, reason="h=0: x is not a goal")
                row["rewind"] = dict(x=x, status=fq["status"], regret=fq["regret"], reason=fq["reason"],
                                     Q=None if fq["regret"] is None else V + fq["regret"], V=V)
                rec = W.rebuild(p, student, 0, 0, None)
                row["corrected_ok"] = rec.get("ok")
                if rec.get("ok"):
                    row["corrected_len"] = rec["physical"]
                    row["corrected_sha"] = rb.psha(rec["program"])
                    row["control_sha"] = rb.psha(prog)
                    row["identical_to_control_program"] = rec["program"] == prog
                    row["recovered_to_control_length"] = rec["physical"] == n
                else:
                    row["failure"] = rec.get("reason")
            else:
                row["failure"] = f"window not certified optimal ({cert.status}, {cert.extra.get('outcome')}); no certified regret"
        with open(out, "a") as fh:
            fh.write(json.dumps(row) + "\n")
        print(row, flush=True)
    ledger("mistake", time.process_time() - t0)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    b = sp.add_parser("build"); b.add_argument("ids", nargs="+")
    w = sp.add_parser("windows"); w.add_argument("ids", nargs="+"); w.add_argument("--tag", default="a")
    w.add_argument("--max-cpu", type=float, default=380.0); w.add_argument("--max-nodes", type=int, default=400000)
    w.add_argument("--deadline", type=float, default=15.0)
    w.add_argument("--hmax", type=int, default=3); w.add_argument("--min-h", type=int, default=0)
    f = sp.add_parser("forced"); f.add_argument("--seed", type=int, default=0); f.add_argument("--n-random", type=int, default=6)
    f.add_argument("--max-nodes", type=int, default=400000); f.add_argument("--deadline", type=float, default=8.0)
    m = sp.add_parser("mistake"); m.add_argument("cases", nargs="+"); m.add_argument("--max-nodes", type=int, default=400000)
    m.add_argument("--deadline", type=float, default=8.0)
    a = ap.parse_args()
    {"build": cmd_build, "windows": cmd_windows, "forced": cmd_forced, "mistake": cmd_mistake}[a.cmd](a)


if __name__ == "__main__":
    main()
