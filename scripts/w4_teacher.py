#!/usr/bin/env python3
"""Wave 4 T driver (stem w4_teacher). Modes:
  audit      T1 audits: 5430-case suite vs independent BFS, tiny exhaustive V/Q vs BFS, physical reference vs check_program
  fixture    export versioned tiny-fixture labels (w4_contract state / action / query JSONL) + SHA256SUMS
  episodes   T3 tiny: demonstrations, baseline and perturbed-student trajectories with recovery / rewind queries
  (practice interventions: scripts/w4_teacher_real.py)
Env: OMP_NUM_THREADS=1 PYTHONPATH=src
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import lzma
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa import w4_contract as C  # noqa: E402
from santa import w4_teacher as T  # noqa: E402
from santa.io import Puzzle  # noqa: E402
from santa.verify import check_program  # noqa: E402

DATA = ROOT / "docs/plans/w4_teacher-data"
EXCH = ROOT / "docs/plans/w4_exchange/w4_teacher"
VERSION = "v1"


def ledger(name, cpu, note=""):
    DATA.mkdir(parents=True, exist_ok=True)
    with open(DATA / "ledger.jsonl", "a") as fh:
        fh.write(json.dumps({"step": name, "cpu_s": round(cpu, 3), "note": note, "solver": T.SOLVER_VERSION}) + "\n")


def sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# ----------------------------------------------------------------------------------------------- relaxed state recs
def relaxed_state(parent, split, A, goals, limit, depth):
    A = sorted(A)
    G = sorted(goals)
    return C.make_state(parent=parent, split=split, episode=0, step=depth,
                        prefix_hash=C.sha({"relaxed_set": A})[:16], registers=A,
                        seen_targets=[g for g in G if g in A], remaining_goals=[g for g in G if g not in A],
                        value_limit=limit, live_outs=[], suffix_uses=[], free_slots=[],
                        local_goals=[g for g in G if g not in A],
                        budget=len(T.value_closure(A, limit) - set(A)), scope="relaxed_full")


def phys_state(parent, split, s, goals, limit, depth, R):
    regs, seen = s
    G = sorted(goals)
    return C.make_state(parent=parent, split=split, episode=0, step=depth,
                        prefix_hash=C.sha({"regs": list(regs), "seen": sorted(seen)})[:16], registers=list(regs),
                        seen_targets=sorted(seen), remaining_goals=[g for g in G if g not in seen],
                        value_limit=limit, live_outs=[], suffix_uses=[], free_slots=[i for i, v in enumerate(regs) if v is None],
                        local_goals=[g for g in G if g not in seen], budget=R, scope="physical_residual")


def parent_name(starts, goals, limit):
    return "tiny:" + C.parent_key(starts, goals, limit)[:12]


def qrow(state, cand_hash, action_id, scope, status, lo, up, wref, cfg, cpu, reason):
    return C.make_query(state_key=state["state_key"], candidate_set_hash=cand_hash, action_id=action_id, scope=scope,
                        proof_status=status, lower=lo, upper=up, witness_ref=wref, solver_config=cfg, cpu=round(cpu, 6),
                        reason=reason)


def tiny_relaxed_labels(emit_rows=True):
    """Exhaustive relaxed labels. Returns (records, summary). Every reachable state; every legal write (incl. repeats)."""
    cache, cnt = T.TeacherCache(), T.Counters()
    states, actions, queries, index = [], {}, [], []
    summ = dict(parents=0, states=0, rows=0, nonterminal=0, minq_ne_v=0, regret_gt1=0, regret_hist={}, bfs_mismatch=0)
    for starts, goals, L in T.tiny_parents():
        par, split = parent_name(starts, goals, L), C.synthetic_split(starts, goals, L)
        summ["parents"] += 1
        reach = T.reachable_sets(starts, L)
        skey = {}
        for A, d in sorted(reach.items(), key=lambda kv: (kv[1], sorted(kv[0]))):
            st = relaxed_state(par, split, A, goals, L, d)
            skey[A] = st
        for A, d in sorted(reach.items(), key=lambda kv: (kv[1], sorted(kv[0]))):
            st = skey[A]
            rem = [g for g in goals if g not in A]
            lab = T.label_state(A, goals, L, cache=cache, counters=cnt)
            V = lab["V"]
            bfs = T.bfs_min_writes(A, goals, L)
            if V.status != T.EXACT or V.upper != bfs:
                summ["bfs_mismatch"] += 1
            summ["states"] += 1
            ck = T.content_key(A, rem, L, "relaxed_full")
            states.append(st)
            index.append(dict(state_key=st["state_key"], content_key=ck, parent=par, split=split, depth=d,
                              V=V.upper, proof_status=V.status, terminal=lab["terminal"]))
            acts = [r["action"] for r in lab["rows"]]
            cand = C.sha(sorted(a["action_id"] for a in acts))[:16]
            cfgV = dict(engine="bidir_exact:meet", solver=T.SOLVER_VERSION, objective=T.OBJ_RELAXED, content_key=ck)
            queries.append(qrow(st, cand, "*value*", "relaxed_full", V.status, V.lower, V.upper,
                                {"witness": [list(r) for r in V.witness]}, cfgV, V.cpu, "V(s): min writes to see all goals"))
            mins_ok = False
            for r in lab["rows"]:
                a = r["action"]
                actions[a["action_id"]] = a
                nxt = T.reachable_sets  # noqa: F841
                nA = A | {a["result"]}
                nk = skey[nA]["state_key"] if nA in skey else None
                cfg = dict(engine="bidir_exact:meet", solver=T.SOLVER_VERSION, objective="Q=1+V(next)", V=V.upper,
                           regret=r["regret"], minimiser=r["minimiser"], repeat=r["repeat"], next_status=r["next"].status,
                           content_key=ck, next_state_key=nk)
                queries.append(qrow(st, cand, a["action_id"], "relaxed_full", r["next"].status, r["q_lower"], r["q_upper"],
                                    "next:" + str(nk), cfg, r["next"].cpu if not r["next"].cached else 0.0,
                                    "Q(s,a)=1+V(next); exact regret=Q-V"))
                summ["rows"] += 1
                if r["regret"] is not None:
                    summ["regret_hist"][r["regret"]] = summ["regret_hist"].get(r["regret"], 0) + 1
                    if r["regret"] > 1:
                        summ["regret_gt1"] += 1
            if not lab["terminal"]:
                summ["nonterminal"] += 1
                if not lab["minimisers"]:
                    summ["minq_ne_v"] += 1
    summ["cache"] = dict(cache.stats)
    summ["counters"] = vars(cnt)
    return states, actions, queries, index, summ


def tiny_physical_labels(R):
    states, queries, index = [], [], []
    summ = dict(R=R, parents=0, states=0, rows=0, dead_states=0, regret_hist={}, phys_lt_relaxed=0, witness_check_fail=0,
                roots_infeasible=0)
    for starts, goals, L in T.tiny_parents():
        par, split = parent_name(starts, goals, L), C.synthetic_split(starts, goals, L)
        info, succ, V = T.phys_graph(starts, goals, L, R)
        summ["parents"] += 1
        order = sorted(info, key=lambda s: (info[s][0], s[0] and [x or 0 for x in s[0]], sorted(s[1])))
        recs = {s: phys_state(par, split, s, goals, L, info[s][0], R) for s in order}
        root = order[0]
        if V.get(root) is None:
            summ["roots_infeasible"] += 1
        else:                                                 # witness replays through check_program
            path = T.phys_witness(succ, V, root)
            p = Puzzle(id="p", starting_values=tuple(starts), targets=tuple(goals), value_limit=L, registers=R)
            try:
                assert check_program(p, [(op, i, j, d) for op, i, j, d in path]) == V[root]
            except Exception:  # noqa: BLE001
                summ["witness_check_fail"] += 1
        for s in order:
            st = recs[s]
            v = V.get(s)
            rem = [g for g in goals if g not in s[1]]
            vals = sorted({x for x in s[0] if x is not None})
            if v is not None:
                lb = T.bfs_min_writes(vals, rem + [], L) if rem else 0
                if lb is None or v < lb:
                    summ["phys_lt_relaxed"] += 1
            summ["states"] += 1
            ck = T.content_key(vals, rem, L, "physical_residual") + ":" + C.sha(list(s[0]))[:8]
            index.append(dict(state_key=st["state_key"], content_key=ck, parent=par, split=split, depth=info[s][0],
                              V=v, proof_status=T.EXACT if v is not None else T.INFEAS, R=R))
            states.append(st)
            moves = {}
            for mv, t in T.phys_moves(s[0], s[1], frozenset(goals), L):
                op, i, j, d = mv
                a = C.make_action(op, s[0][i], s[0][j], L)
                moves.setdefault((a["action_id"], d), (a, mv, t))
            cand = C.sha(sorted(f"{k[0]}@{k[1]}" for k in moves))[:16]
            queries.append(qrow(st, cand, "*value*", "physical_residual", T.EXACT if v is not None else T.INFEAS, v, v,
                                "exhaustive physical search", dict(engine="phys_bfs", R=R, solver=T.SOLVER_VERSION,
                                                                   content_key=ck), 0.0, "V_phys(s)"))
            for (aid, d), (a, mv, t) in sorted(moves.items()):
                vn = V.get(t)
                q = None if vn is None else 1 + vn
                reg = None if (q is None or v is None) else q - v
                cfg = dict(engine="phys_bfs", R=R, dest=d, src=[mv[1], mv[2]], V=v, regret=reg,
                           minimiser=bool(reg == 0), content_key=ck, result=a["result"])
                queries.append(qrow(st, cand, aid, "physical_residual", T.EXACT if vn is not None else T.INFEAS, q, q,
                                    "exhaustive physical search", cfg, 0.0, "Q_phys=1+V_phys(next); one row per destination"))
                summ["rows"] += 1
                if reg is not None:
                    summ["regret_hist"][reg] = summ["regret_hist"].get(reg, 0) + 1
                elif vn is None and v is not None:
                    summ["regret_hist"]["dead"] = summ["regret_hist"].get("dead", 0) + 1
            if v is None:
                summ["dead_states"] += 1
    return states, queries, index, summ


def write_jsonl(path, recs, xz=True):
    data = ("\n".join(C.dumps(r) for r in recs) + "\n").encode()
    if xz:
        path = Path(str(path) + ".xz")
        Path(path).write_bytes(lzma.compress(data, preset=6))
    else:
        Path(path).write_bytes(data)
    return Path(path)


def cmd_fixture(a):
    t0 = time.process_time()
    EXCH.mkdir(parents=True, exist_ok=True)
    files = []
    s, acts, q, idx, summ = tiny_relaxed_labels()
    assert summ["bfs_mismatch"] == 0 and summ["minq_ne_v"] == 0 and summ["regret_gt1"] == 0 and \
        summ["counters"]["false_certificates"] == 0, summ
    pre = f"w4_teacher_tiny_{VERSION}"
    files += [write_jsonl(EXCH / f"{pre}_relaxed_states.jsonl", s),
              write_jsonl(EXCH / f"{pre}_actions.jsonl", list(acts.values())),
              write_jsonl(EXCH / f"{pre}_relaxed_queries.jsonl", q),
              write_jsonl(EXCH / f"{pre}_relaxed_index.jsonl", idx)]
    physsum = []
    for R in (2,):
        ps, pq, pidx, psum = tiny_physical_labels(R)
        assert psum["witness_check_fail"] == 0 and psum["phys_lt_relaxed"] == 0, psum
        physsum.append(psum)
        files += [write_jsonl(EXCH / f"{pre}_physR{R}_states.jsonl", ps), write_jsonl(EXCH / f"{pre}_physR{R}_queries.jsonl", pq),
                  write_jsonl(EXCH / f"{pre}_physR{R}_index.jsonl", pidx)]
    # round trip every line through the contract before sums are written
    for f in files:
        kind = "state" if "states" in f.name else "query" if "queries" in f.name else None
        if kind:
            n = 0
            for line in lzma.open(f, "rt"):
                C.loads(line, kind)
                n += 1
        else:
            n = sum(1 for _ in lzma.open(f, "rt"))
        print(f.name, n)
    with open(EXCH / "SHA256SUMS", "w") as fh:
        for f in sorted(EXCH.glob("*.xz")):
            fh.write(f"{sha_file(f)}  {f.name}\n")
    json.dump(dict(relaxed=summ, physical=physsum), open(DATA / "fixture_summary.json", "w"), indent=1, sort_keys=True, default=str)
    ledger("fixture_export", time.process_time() - t0)
    print(json.dumps(summ, default=str)[:600])


def cmd_audit(a):
    import random
    t0 = time.process_time()
    from santa.bidir_pulse import ARMS
    out = {}
    # 1. 5430-case suite: wrapper vs independent BFS, all arms
    n = bad = false_cert = 0
    st = {}
    for size in (1, 2):
        for s in itertools.combinations(range(1, 11), size):
            for m in (1, 2, 3):
                for t in itertools.combinations([v for v in range(1, 11) if v not in s], m):
                    want = T.bfs_min_writes(s, t, 10)
                    for arm in ARMS:
                        cnt = T.Counters()
                        c = T.solve_relaxed(s, t, 10, arm=arm, counters=cnt)
                        st[c.status] = st.get(c.status, 0) + 1
                        false_cert += cnt.false_certificates
                        if want is None:
                            bad += c.status != T.INFEAS
                        else:
                            bad += not (c.status == T.EXACT and c.upper == want)
                    n += 1
    out["suite_5430"] = dict(cases=n, arms=len(ARMS), discrepancies=bad, false_certificates=false_cert, status_counts=st)
    # 2. exhaustive tiny: every state, every legal write incl. repeats, Q against BFS directly
    cache, cnt = T.TeacherCache(), T.Counters()
    nq = qbad = minbad = nstates = detour = 0
    for starts, goals, L in T.tiny_parents():
        reach = T.reachable_sets(starts, L)
        opt = T.bfs_min_writes(starts, goals, L)
        for A in reach:
            lab = T.label_state(A, goals, L, cache=cache, counters=cnt)
            V = T.bfs_min_writes(A, goals, L)
            nstates += 1
            if lab["V"].upper != V:
                qbad += 1
            if V + reach[A] > opt:
                detour += 1                                   # state off every optimal prefix (student detour)
            for r in lab["rows"]:
                want = 1 + T.bfs_min_writes(A | {r["action"]["result"]}, goals, L)
                nq += 1
                qbad += r["q_upper"] != want or r["regret"] != want - V
            if not lab["terminal"]:
                minbad += not lab["minimisers"]
    out["tiny_exhaustive"] = dict(parents=len(T.tiny_parents()), states=nstates, off_optimal_prefix_states=detour,
                                  q_rows=nq, discrepancies=qbad, nonterminal_without_minimiser=minbad,
                                  counters=vars(cnt))
    # 3. infeasible / bounded / unknown statuses
    c1 = T.solve_relaxed({1}, {9}, 8)
    c2 = T.solve_relaxed({1}, {7}, 8, cap=2)
    c3 = T.solve_relaxed({2}, {3, 128}, 256, cap=8, arm="start", max_nodes=2000)
    out["status_samples"] = dict(odd_unreachable=(c1.status, c1.reason), cap2_for_7=(c2.status, c2.lower, c2.reason),
                                 node_cap=(c3.status, c3.reason))
    # 4. physical reference: R=2,3, every parent: witness through check_program, physical >= relaxed, differential replay
    phys = {}
    for R in (2, 3):
        agg = dict(parents=0, states=0, dead_states=0, root_gap=0, witness_fail=0, phys_lt_relaxed=0, root_equal=0)
        for starts, goals, L in T.tiny_parents():
            info, succ, V = T.phys_graph(starts, goals, L, R)
            root = min(info, key=lambda s: info[s][0])
            agg["parents"] += 1
            agg["states"] += len(info)
            agg["dead_states"] += sum(1 for s in info if V.get(s) is None)
            rel = T.bfs_min_writes(starts, goals, L)
            if V.get(root) is None:
                agg["root_gap"] += 1
            else:
                agg["root_equal"] += V[root] == rel
                agg["root_gap"] += V[root] > rel
                agg["phys_lt_relaxed"] += V[root] < rel
                path = T.phys_witness(succ, V, root)
                p = Puzzle(id="p", starting_values=tuple(starts), targets=tuple(goals), value_limit=L, registers=R)
                try:
                    assert check_program(p, path) == V[root]
                except Exception:  # noqa: BLE001
                    agg["witness_fail"] += 1
        phys[f"R{R}"] = agg
    rng = random.Random(0)
    dis = tried = 0
    for _ in range(4000):                                  # random programs: reference step function vs check_program
        L = rng.randint(2, 8); R = rng.randint(2, 3)
        goals = tuple(sorted(rng.sample(range(2, L + 1), min(2, L - 1))))
        p = Puzzle(id="p", starting_values=(1,), targets=goals, value_limit=L, registers=R)
        prog = [(rng.choice("+-*/"), rng.randrange(R), rng.randrange(R), rng.randrange(R)) for _ in range(rng.randint(1, 6))]
        regs, seen, ok = tuple([1] + [None] * (R - 1)), frozenset(), True
        for op, i, j, d in prog:
            t = T.phys_step(regs, seen, frozenset(goals), L, op, i, j, d)
            if t is None:
                ok = False
                break
            regs, seen = t
        ok = ok and seen == frozenset(goals)
        try:
            check_program(p, prog)
            ref = True
        except Exception:  # noqa: BLE001
            ref = False
        tried += 1
        dis += ok != ref
    phys["differential_random_programs"] = dict(tried=tried, disagreements=dis)
    out["physical_reference"] = phys
    out["contract_fixture"] = dict(C.FIXTURE_TINY, teacher=T.solve_relaxed(C.FIXTURE_TINY["starts"], C.FIXTURE_TINY["goals"],
                                                                         C.FIXTURE_TINY["limit"]).upper)
    json.dump(out, open(DATA / "audit.json", "w"), indent=1, sort_keys=True, default=str)
    ledger("audit", time.process_time() - t0)
    print(json.dumps(out, indent=1, default=str)[:3500])


def _score(goals_rem, a):
    return (min(abs(g - a["result"]) for g in goals_rem), a["result"], a["op"], a["inputs"])


def cmd_episodes(a):
    import random
    t0 = time.process_time()
    cache, cnt = T.TeacherCache(), T.Counters()
    out = DATA / "episodes_tiny.jsonl"
    open(out, "w").close()
    stats = {}
    n_ep = 0
    ident_bad = 0
    for starts, goals, L in T.tiny_parents():
        par, split = parent_name(starts, goals, L), C.synthetic_split(starts, goals, L)
        Vroot = T.solve_relaxed(starts, goals, L, cache=cache, counters=cnt).upper
        for pol in ("demo", "baseline", "student_s0", "student_s1", "student_s2"):
            seed = int(pol[-1]) if pol.startswith("student") else 0
            rng = random.Random(int(hashlib.sha256(f"{par}|{seed}".encode()).hexdigest()[:12], 16))
            A = frozenset(starts)
            step, wasted, first_pos, mass, rows = 0, 0, None, 0, []
            while not set(goals) <= A and step < Vroot + 6:
                depth_state = relaxed_state(par, split, A, goals, L, step)
                lab = T.label_state(A, goals, L, cache=cache, counters=cnt)
                acts = [r for r in lab["rows"]]
                rem = [g for g in goals if g not in A]
                newv = [r for r in acts if not r["repeat"]]
                if pol == "demo":
                    prop = min((r for r in acts if r["minimiser"]), key=lambda r: _score([1], r["action"]) if False else (r["action"]["result"], r["action"]["op"], r["action"]["inputs"]))
                else:
                    prop = min(newv, key=lambda r: _score(rem, r["action"]))
                ex = prop
                if pol.startswith("student") and rng.random() < 0.3:
                    ex = rng.choice([r for r in acts if r is not prop])
                offered = {r["action"]["action_id"] for r in sorted(newv, key=lambda r: _score(rem, r["action"]))[:3]}
                miss = not (offered & set(lab["minimisers"]))
                nxt = A | {ex["action"]["result"]}
                Vpost = T.solve_relaxed(nxt, goals, L, cache=cache, counters=cnt).upper
                reg = ex["regret"]
                ep = C.make_episode(parent=par, split=split, episode=n_ep, policy_version=pol, beta=0.3 if pol.startswith("student") else 0,
                                    step=step, state_key=depth_state["state_key"], proposed_action=prop["action"],
                                    executed_action=ex["action"], expert_queried=True,
                                    parent_snapshot=dict(state_key=depth_state["state_key"], values=sorted(A), scope="relaxed_full"),
                                    intervention=dict(rewind=dict(V=lab["V"].upper, Q=ex["q_upper"], regret=reg, minimisers=lab["minimisers"],
                                                                  proposed_regret=prop["regret"], status=T.EXACT),
                                                      recovery=dict(V_post=Vpost), generator_miss_top3=miss))
                with open(out, "a") as fh:
                    fh.write(C.dumps(ep) + "\n")
                k = (pol, L)
                d = stats.setdefault(k, dict(steps=0, strict_err=0, prop_opt=0, mass=0, miss=0, nonterm=0, episodes=0, ident_bad=0))
                d["steps"] += 1
                d["strict_err"] += reg > 0
                d["prop_opt"] += prop["regret"] == 0
                d["mass"] += reg
                d["miss"] += miss
                mass += reg
                if reg > 0 and first_pos is None:
                    first_pos = step
                A, step = nxt, step + 1
            d = stats.setdefault((pol, L), dict(steps=0, strict_err=0, prop_opt=0, mass=0, miss=0, episodes=0, ident_bad=0))
            d["episodes"] += 1
            done = set(goals) <= A
            if done:
                d["ident_bad"] += (mass != step - Vroot)
            n_ep += 1
    summ = {f"{k[0]}|L{k[1]}": v for k, v in sorted(stats.items())}
    pols = {}
    for (pol, L), v in stats.items():
        q = pols.setdefault(pol, dict(steps=0, strict_err=0, prop_opt=0, mass=0, miss=0, episodes=0, ident_bad=0))
        for kk in q:
            q[kk] += v.get(kk, 0)
    json.dump(dict(by_policy=pols, by_size=summ, counters=vars(cnt)), open(DATA / "episodes_tiny_summary.json", "w"), indent=1)
    ledger("episodes_tiny", time.process_time() - t0)
    print(json.dumps(pols, indent=1))


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("fixture")
    sp.add_parser("audit")
    sp.add_parser("episodes")
    a = ap.parse_args()
    {"fixture": cmd_fixture, "audit": cmd_audit, "episodes": cmd_episodes}[a.cmd](a)


if __name__ == "__main__":
    main()
