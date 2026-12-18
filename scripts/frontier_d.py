"""Lane D driver (santa-pr1-frontier-dagger-v1): ingest E certificates, initial imitation, DAgger rounds,
static arm at matched expert CPU, evaluation. Protocol constants are frozen in D_manifest.json.

Run through scripts/d_run.py (core 0, idle, 3 GiB, single threads, ledger). Practice only; opens
data/practice_puzzles.csv for E-eligible IDs and never reads its lower_bound column.

  python scripts/frontier_d.py selftest            seconds-scale synthetic check of the pipeline
  python scripts/frontier_d.py all [--until HH:MM]  ingest -> label -> fit0 -> rounds -> static -> eval
"""
from __future__ import annotations

import argparse
import copy
import csv
import datetime as dt
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402

from santa import frontier_d as F  # noqa: E402
from santa.io import Puzzle  # noqa: E402
from santa.verify import check_program  # noqa: E402

import os  # noqa: E402

# overrides exist only for the synthetic dry run (scratchpad); the frozen protocol uses the defaults
FR = Path(os.environ.get("D_OUT", ROOT / "docs/plans/frontier"))
EFR = Path(os.environ.get("D_EFR", "/home/user/wt3/fE/docs/plans/frontier"))
PRACTICE = Path(os.environ.get("D_PRACTICE", ROOT / "data/practice_puzzles.csv"))

PROTO = dict(
    betas=(0.5, 0.25, 0.0),
    fresh_cap_s=120.0, checkpoints_s=(5.0, 30.0), fresh_kmax=30,
    alt_cap_s=5.0, alts_per_state=12, dest_alts_per_state=2,
    priority_window=4,               # first mistake + next three decisions
    max_fresh_rem=8,                 # gate: fresh residual queries only when <= 8 targets remain
    episode_cap="2*r(start)+4 decisions, then stop (declared cap; fallback = incumbent suffix)",
    eval_cap="2*U_incumbent+4 decisions; fallback = E builder incumbent (whole / suffix)",
    l2=1e-2, iters=300, lr=0.5,
)


def now():
    return dt.datetime.now(dt.timezone.utc)


def jdump(path, obj, mode="w"):
    with open(path, mode) as f:
        f.write(json.dumps(obj, separators=(",", ":"), default=str) + "\n")


def load_ids(ids):
    """Practice puzzles for the given IDs only; the lower_bound column is never read."""
    want = set(ids)
    out = {}
    with open(PRACTICE, newline="") as f:
        for row in csv.DictReader(f):
            if row["id"] in want:
                out[row["id"]] = Puzzle(row["id"], tuple(json.loads(row["starting_values"])),
                                        tuple(json.loads(row["targets"])), int(row["value_limit"]),
                                        int(row.get("registers") or 48), row.get("family"), row.get("design_tier"))
    assert want == out.keys(), sorted(want - out.keys())
    return out


# ------------------------------------------------------------------------------------------------ ingest
def read_e():
    split = json.load(open(EFR / "E_split.json"))
    certs = []
    p = EFR / "E_certified.jsonl"
    if p.exists():
        for line in open(p):
            line = line.strip()
            if line:
                try:
                    certs.append(json.loads(line))
                except json.JSONDecodeError:
                    pass                    # partial line being written
    return split, certs


def ingest(split, certs, P, log):
    """Verified train certificates: (parent, start state, exact optimal suffix)."""
    train = set(split["train"])
    out, rej = [], []
    for c in certs:
        if c.get("split") != "train" or c["parent"] not in train:
            continue
        p = P[c["parent"]]
        full = [tuple(i) for i in c["program"]]
        why = None
        if F.program_sha(full) != c["replay_sha"]:
            why = "sha"
        else:
            try:
                tot = check_program(p, full)
            except Exception as e:  # noqa: BLE001
                why = "replay:" + str(e)[:80]
            else:
                if tot != c["prefix_len"] + c["U"] or c["U"] != c["L"]:
                    why = "length"
        if why:
            rej.append(dict(id=c["id"], why=why))
            continue
        canon, states = F.canonicalize(p, full)
        assert check_program(p, canon) == len(full)
        k = c["prefix_len"]
        out.append(dict(id=c["id"], parent=c["parent"], start=states[k], suffix=canon[k:], r=c["U"],
                        tier=c.get("tier", "?"), band=str(c.get("band", "?")),
                        basis=c["proof_basis"], kind=c.get("kind"), cohort=c.get("cohort", "W" if k == 0 else "R")))
    # deduplicate overlapping certified suffixes: keep the longest (earliest start); drop a certificate whose
    # start state lies on a kept certificate's suffix (its writes are already labelled from that state)
    out.sort(key=lambda o: (o["parent"], o["start"].cost, o["id"]))
    kept, on_suffix = [], set()
    for o in out:
        if o["start"].key() in on_suffix:
            continue
        kept.append(o)
        st = o["start"]
        T = frozenset(P[o["parent"]].targets)
        for ins in o["suffix"]:
            on_suffix.add(st.key())
            st = F.apply_ins(st, tuple(ins), T)
    n_dup = len(out) - len(kept)
    out = kept
    ntr = None
    tp = EFR / "E_transitions.jsonl"
    if tp.exists():
        ntr = dict(train=0, eval=0, other=0)
        for line in open(tp):
            try:
                x = json.loads(line)
            except json.JSONDecodeError:
                continue
            ntr[x.get("split") if x.get("split") in ("train", "eval") else "other"] += 1   # eval rows: counted only
    log(dict(phase="ingest", certs_seen=len(certs), train_verified=len(out), dropped_overlapping=n_dup, rejected=rej,
             train_writes_from_certs=sum(len(o["suffix"]) for o in out), e_transitions_counts=ntr,
             train_by_cohort={c: sum(1 for o in out if o["cohort"] == c) for c in ("W", "R")}))
    return out


# ------------------------------------------------------------------------------------------------ labels
class Labels:
    """Per exact-state labels: positives (known optimal) and certified-worse alternatives by value / dest."""

    def __init__(self):
        self.cur = ("?", "?", "?")   # (cohort W=initial-state / R=late suffix / D=learner state, tier, band)
        self.st = {}      # key -> dict(state, parent, pos:{(v,dc)}, neg:{(v,dc)}, extra:{(v,dc):rec})

    def get(self, s, parent):
        k = s.key()
        if k not in self.st:
            self.st[k] = dict(state=s, parent=parent, pos=set(), neg=set(), extra={}, origin=self.cur)
        return self.st[k]

    def groups(self):
        return [dict(parent=e["parent"], state=e["state"], pos=sorted(e["pos"], key=str),
                     neg=sorted(e["neg"] - e["pos"], key=str),
                     extra=[(v, rec, d) for (v, d), rec in sorted(e["extra"].items(), key=str)])
                for e in self.st.values() if e["pos"]]

    def counts(self):
        return dict(states=len(self.st), pos=sum(len(e["pos"]) for e in self.st.values()),
                    neg=sum(len(e["neg"]) for e in self.st.values()),
                    pair_states=sum(1 for e in self.st.values() if e["pos"] and e["neg"]),
                    parents=len({e["parent"] for e in self.st.values() if e["pos"]}),
                    by_origin={"|".join(o): dict(states=sum(1 for e in self.st.values() if e["origin"] == o),
                                                 parents=len({e["parent"] for e in self.st.values() if e["origin"] == o}),
                                                 pair_states=sum(1 for e in self.st.values()
                                                                 if e["origin"] == o and e["pos"] and e["neg"]))
                               for o in sorted({e["origin"] for e in self.st.values()})})


class Expert:
    """Exact residual oracle with an exact-state cache and CPU accounting."""

    def __init__(self, P):
        self.P = P
        self.cache = {}
        self.cpu = 0.0
        self.queries = []

    def res(self, pid, s, cap, kmax, tag):
        if s.key() in self.cache:
            return self.cache[s.key()]
        c0 = time.process_time()
        r = F.residual(self.P[pid], s, cap=cap, kmax=kmax, cache=self.cache)
        dc = time.process_time() - c0
        self.cpu += dc
        self.queries.append(dict(parent=pid, tag=tag, cpu_s=round(dc, 4), L=r.L, U=r.U, exact=r.exact,
                                 stop=r.stop, kmax=kmax, checkpoints=r.checkpoints))
        if r.exact and r.suffix is not None:
            F.cache_suffix(self.P[pid], s, r.suffix, self.cache, r.basis)
        return r

    def classify(self, pid, s, r_s, s_b, cap, tag):
        """Successor s_b of exact state s (r_s): 'tie' | 'worse' | 'unknown'."""
        nb = len(s_b.rem)
        kmax = r_s - 1 - nb
        if kmax < 0:
            return "worse", None
        r = self.res(pid, s_b, cap, kmax, tag)
        if r.U is not None and 1 + r.U == r_s:
            return "tie", r
        if r.L >= r_s:
            return "worse", r
        return "unknown", r


def alt_values(s, menu, exclude, m, salt):
    """Alternatives to query: half by the frozen default ranker order (hit first), half by stable hash."""
    vals = sorted(v for v in menu if v not in exclude)
    if len(vals) <= m:
        return vals
    _, X = F.arith_features(F.observation(s), {v: menu[v] for v in vals})
    # fixed state-only rule: target hits first, then one-step reach, then closeness (no learned weights)
    sc = X[:, 0] + 0.1 * X[:, 2] - 0.05 * X[:, 6]
    top = [vals[i] for i in sorted(range(len(vals)), key=lambda i: (-sc[i], vals[i]))[: m // 2]]
    rest = sorted((v for v in vals if v not in top),
                  key=lambda v: hashlib.sha256(f"{salt}|{v}".encode()).hexdigest())
    return top + rest[: m - len(top)]


def label_expert_state(E, L, pid, s, r_s, ins, cap, m_alts, m_dest, salt, coverage):
    """Positive = expert write; certified-worse / tied alternatives from the identical exact state."""
    v_e, rec_e, dc_e = F.classify_ins(s, ins)
    menu = F.arith_menu(s)
    dsh = F.dest_shortlist(s)
    coverage["n"] += 1
    coverage["arith_in_menu"] += v_e in menu
    coverage["dest_in_shortlist"] += dc_e in dsh
    coverage["write_in_menu"] += (v_e in menu and dc_e in dsh)
    e = L.get(s, pid)
    e["extra"][(v_e, dc_e)] = rec_e
    e["pos"].add((v_e, dc_e))
    T = frozenset(E.P[pid].targets)
    d0 = dsh[0] if dsh else dc_e
    done_vals = {v for v, d in e["pos"] | e["neg"] if d == d0}
    for v in alt_values(s, menu, {v_e} | done_vals, m_alts, salt):
        try:
            sb = F.apply_ins(s, F.make_ins(s, menu[v], d0), T)
        except Exception:  # noqa: BLE001
            continue
        st, _ = E.classify(pid, s, r_s, sb, cap, "alt")
        if st == "tie":
            e["pos"].add((v, d0))
        elif st == "worse":
            e["neg"].add((v, d0))
    if ("E",) not in dsh:            # destination alternatives only matter when no empty register exists
        for d in [d for d in dsh if d != dc_e][:m_dest]:
            try:
                sb = F.apply_ins(s, F.make_ins(s, rec_e, d), T)
            except Exception:  # noqa: BLE001
                continue
            st, _ = E.classify(pid, s, r_s, sb, cap, "dest_alt")
            e["extra"][(v_e, d)] = rec_e
            if st == "tie":
                e["pos"].add((v_e, d))
            elif st == "worse":
                e["neg"].add((v_e, d))


def fit(L, scaling=None, n_updates=None):
    net, info = F.fit_mlp(L.groups(), scaling, n_updates=n_updates)
    return net, info, (net.mu, net.sd)


# ------------------------------------------------------------------------------------------------ episodes
def run_policy(R, p, s, cap):
    """Learner alone from s to completion or the declared cap. Returns (state, completed)."""
    T = frozenset(p.targets)
    for _ in range(cap):
        if s.done:
            return s, True
        pr = F.propose(R, s)
        if pr is None:
            return s, False
        s = F.apply_ins(s, pr[0], T)
    return s, s.done


def episode(E, L, R, ep, rnd, beta, logf, ctr, version):
    """One DAgger episode from a certified start. Records the proposal before mixing; the learner drives
    when the coin says so; expert actions logged whenever known."""
    pid = ep["parent"]
    p = E.P[pid]
    T = frozenset(p.targets)
    s = ep["start"]
    cap = 2 * ep["r"] + 4
    first_mistake = None
    mistakes = []
    for step in range(cap):
        if s.done:
            break
        pr = F.propose(R, s)
        ins_l, v_l, rec_l, dc_l, msize = pr
        exp = E.cache.get(s.key())
        in_window = first_mistake is None or step - first_mistake < PROTO["priority_window"]
        if exp is None and in_window and len(s.rem) <= PROTO["max_fresh_rem"]:
            exp = E.res(pid, s, PROTO["fresh_cap_s"], PROTO["fresh_kmax"], f"fresh_r{rnd}")
            rec_q = dict(L=exp.L, U=exp.U, stop=exp.stop, exact=exp.exact)
            if not exp.exact:
                exp = None
        else:
            rec_q = None
        rec = dict(round=rnd, policy_version=version, parent=pid, ep=ep["id"], cohort=ep["cohort"], step=step,
                   state=s.log(), proposal=list(ins_l), proposal_value=v_l, proposal_dest=list(dc_l), menu=msize,
                   expert_query=("cached" if E.cache.get(s.key()) is not None else None))
        status = "abstain"
        if exp is not None and exp.exact and exp.suffix:
            ins_e = tuple(exp.suffix[0])
            v_e, rec_e, dc_e = F.classify_ins(s, ins_e)
            rec.update(expert=list(ins_e), expert_value=v_e, r=exp.L, basis=exp.basis)
            e = L.get(s, pid)
            e["extra"][(v_e, dc_e)] = rec_e
            e["pos"].add((v_e, dc_e))
            if (v_l, dc_l) == (v_e, dc_e) or (v_l, dc_l) in e["pos"]:
                status = "agree" if (v_l, dc_l) == (v_e, dc_e) else "tie"
            elif (v_l, dc_l) in e["neg"]:
                status = "mistake"
            else:
                sl = F.apply_ins(s, ins_l, T)
                st, rr = E.classify(pid, s, exp.L, sl, PROTO["alt_cap_s"], f"learner_r{rnd}")
                e["extra"][(v_l, dc_l)] = rec_l
                if st == "tie":
                    status = "tie"
                    e["pos"].add((v_l, dc_l))
                elif st == "worse":
                    status = "mistake"
                    e["neg"].add((v_l, dc_l))
                else:
                    status = "unknown"
                if rr is not None:
                    rec.update(learner_succ_L=rr.L, learner_succ_U=rr.U)
        expert_exec = rec.get("expert") is not None and F.coin(pid, rnd, step, beta)
        rec.update(status=status, executed="expert" if expert_exec else "learner")
        if status == "mistake":
            kind = "prevention" if expert_exec else "natural_error"
            rec["category"] = kind
            ctr[kind] += 1
            if not expert_exec:
                if first_mistake is None:
                    first_mistake = step
                mistakes.append(dict(step=step, prefix=list(s.prefix) + [list(ins_l)], r_before=exp.L))
        elif status in ("abstain", "unknown"):
            ctr["abstention"] += 1
        else:
            ctr[status] += 1
        if rec_q is not None:
            rec["expert_query"] = rec_q
        if exp is not None and "expert" in rec and not F.classify_ins(s, tuple(rec["expert"]))[2] in F.dest_shortlist(s):
            rec["expert_menu_miss"] = True
        s = F.apply_ins(s, tuple(rec["expert"]) if expert_exec else ins_l, T)
        rec["executed_action"] = list(s.prefix[-1])
        rec["next_state"] = dict(regs=list(s.regs), rem=sorted(s.rem), cost=s.cost)
        jdump(logf, rec, "a")
    return dict(ep=ep["id"], parent=pid, round=rnd, done=s.done, length=s.cost - ep["start"].cost,
                r_start=ep["r"], mistakes=mistakes, prefix_len0=ep["start"].cost)


def state_from_prefix(p, prefix):
    T = frozenset(p.targets)
    s = F.initial_state(p)
    for ins in prefix:
        s = F.apply_ins(s, tuple(ins), T)
    return s


def recovery_probe(E, R, p, pid, mk, tag):
    """Hold the mistaken prefix fixed; learner continuation vs certified residual of the successor."""
    s1 = state_from_prefix(p, mk["prefix"])
    cap = 2 * mk["r_before"] + 4
    sf, ok = run_policy(R, p, s1, cap)
    cont = sf.cost - s1.cost if ok else None
    r1 = E.cache.get(s1.key())
    if r1 is None and len(s1.rem) <= PROTO["max_fresh_rem"]:
        r1 = E.res(pid, s1, PROTO["fresh_cap_s"], PROTO["fresh_kmax"], tag)
    return dict(cont=cont, r_succ=(r1.L if r1 is not None and r1.exact else None),
                succ_L=(r1.L if r1 else None), succ_U=(r1.U if r1 else None),
                recovered=(ok and r1 is not None and r1.exact and cont == r1.L))


# ------------------------------------------------------------------------------------------------ eval
def eval_policy(R, P, items):
    out = []
    for it in items:
        p = P[it["parent"]]
        s0 = state_from_prefix(p, it["prefix"])
        sf, ok = run_policy(R, p, s0, 2 * it["U_inc"] + 4)
        if ok:
            check_program(p, list(sf.prefix))
            ln = sf.cost - s0.cost
        else:
            ln = None
        out.append(dict(id=it["id"], completed=ok, len=ln, U_inc=it["U_inc"],
                        replayed=(ln if ok else it["U_inc"])))
    return out


def eval_items(split, P):
    items = []
    for pid in split["eval"]:
        inc = json.load(open(EFR / "E_inc" / f"{pid}.json"))
        prog = [tuple(i) for i in inc["program"]]
        assert F.program_sha(prog) == inc["replay_sha"] and check_program(P[pid], prog) == inc["U"]
        items.append(dict(id=pid, parent=pid, prefix=[], U_inc=inc["U"]))
        for iid, sp in split.get("instances", {}).items():
            if sp == "eval" and iid.startswith(pid + "@"):
                t = int(iid.split("@")[1])
                items.append(dict(id=iid, parent=pid, prefix=prog[:t], U_inc=inc["U"] - t))
    items.sort(key=lambda x: (x["U_inc"], x["id"]))      # shortest first, so a wall stop keeps easy items
    return items


# ------------------------------------------------------------------------------------------------ main
def cmd_all(a):
    t_stop = now().replace(hour=int(a.until[:2]), minute=int(a.until[3:]), second=0, microsecond=0)
    t_hard = now().replace(hour=int(a.eval_until[:2]), minute=int(a.eval_until[3:]), second=0, microsecond=0)
    out = FR / "D_run"
    out.mkdir(exist_ok=True)
    logf = out / "decisions.jsonl"
    evlog = out / "events.jsonl"

    def log(x):
        x = dict(x, utc=now().isoformat(timespec="seconds"), cpu_s=round(time.process_time(), 2))
        jdump(evlog, x, "a")
        print(json.dumps(x, default=str)[:400], flush=True)

    t0 = now()
    avail = max((t_stop - t0).total_seconds(), 0)
    # phase wall deadlines (fractions of the window, frozen): label0 25%, rounds 15% each, static 10%,
    # evaluation the rest; nothing new starts after --until (15:40 UTC admission cutoff)
    fr = dict(label0=0.25, round1=0.40, round2=0.55, round3=0.70, static=0.80, eval=1.0)
    dl = {k: t0 + dt.timedelta(seconds=avail * v) for k, v in fr.items()}
    warned = set()

    def time_ok(phase):
        ok = now() < min(t_stop, dl.get(phase, t_stop))
        if not ok and phase not in warned:
            warned.add(phase)
            log(dict(phase=phase, stopped="phase deadline / admission cutoff"))
        return ok

    split, certs = read_e()
    parents = sorted(set(split["train"]) | set(split["eval"]))
    P = load_ids(parents)
    eps = ingest(split, certs, P, log)
    if a.max_eps:
        eps = eps[: a.max_eps]
    E = Expert(P)
    L = Labels()
    cov = dict(n=0, arith_in_menu=0, dest_in_shortlist=0, write_in_menu=0)
    # exact expert-trajectory states: every suffix state of a certified program
    for ep in eps:
        F.cache_suffix(P[ep["parent"]], ep["start"], ep["suffix"], E.cache, ep["basis"])
    # initial imitation labels on expert states (shared by static and DAgger)
    T_of = {pid: frozenset(P[pid].targets) for pid in P}
    for ep in eps:
        s = ep["start"]
        L.cur = (ep["cohort"], ep["tier"], ep["band"])
        for t, ins in enumerate(ep["suffix"]):
            if not time_ok("label0"):
                break
            label_expert_state(E, L, ep["parent"], s, ep["r"] - t, tuple(ins), PROTO["alt_cap_s"],
                               PROTO["alts_per_state"], PROTO["dest_alts_per_state"], f"{ep['id']}|{t}", cov)
            s = F.apply_ins(s, tuple(ins), T_of[ep["parent"]])
    cpu_label0 = E.cpu
    L0 = copy.deepcopy(L.st)
    cache0 = dict(E.cache)
    R0, info0, scaling = fit(L)
    log(dict(phase="fit0", labels=L.counts(), fit=info0, expert_cpu=round(cpu_label0, 2), coverage=cov))
    jdump(FR / "D_weights_initial.json", R0.to_json())
    jdump(out / "first_correction.json", {}, "w")
    R = R0
    ctr = {k: 0 for k in ("agree", "tie", "natural_error", "prevention", "forced_mistake", "abstention",
                          "recovery_natural", "recovery_forced")}
    episodes, first_trace = [], None
    for rnd, beta in enumerate(PROTO["betas"], 1):
        if not time_ok(f"round{rnd}"):
            break
        for ep in eps:
            if not time_ok(f"round{rnd}"):
                break
            L.cur = ("D" + ep["cohort"], ep["tier"], ep["band"])    # learner-visited states under this start
            res = episode(E, L, R, ep, rnd, beta, logf, ctr, version=f"fit{rnd - 1}")
            # forced mistake when the learner made none: execute its top certified-worse alternative
            if not res["mistakes"]:
                s = ep["start"]
                for t, ins in enumerate(ep["suffix"]):
                    e = L.st.get(s.key())
                    if e and (e["neg"] - e["pos"]):
                        cands, X, _ = F.candidates(s)
                        sc = R.forward(X) if len(cands) else []
                        negs = [(float(sc[i]), i) for i, c in enumerate(cands) if (c[0], c[2]) in e["neg"]]
                        if negs:
                            _, i = max(negs)
                            ins_f = F.make_ins(s, cands[i][1], cands[i][2])
                            res["forced"] = dict(step=t, prefix=list(s.prefix) + [list(ins_f)], r_before=ep["r"] - t)
                            ctr["forced_mistake"] += 1
                            break
                    s = F.apply_ins(s, tuple(ins), T_of[ep["parent"]])
            for mk in res["mistakes"][:1] + ([res["forced"]] if "forced" in res else []):
                kind = "natural" if mk in res["mistakes"] else "forced"
                pr = recovery_probe(E, R, P[ep["parent"]], ep["parent"], mk, f"probe_r{rnd}")
                mk.update(probe_round=rnd, kind=kind, **pr)
                if pr["recovered"]:
                    ctr[f"recovery_{kind}"] += 1
                if first_trace is None:
                    s0 = state_from_prefix(P[ep["parent"]], mk["prefix"][:-1])
                    ex = E.cache.get(s0.key())
                    s1 = state_from_prefix(P[ep["parent"]], mk["prefix"])
                    r1 = E.cache.get(s1.key())
                    if ex is not None and r1 is not None and r1.exact:
                        first_trace = dict(parent=ep["parent"], round=rnd, kind=kind, state=s0.log(),
                                           learner_action=mk["prefix"][-1], expert_action=ex.suffix[0],
                                           r_state=dict(U=ex.U, L=ex.L, basis=ex.basis),
                                           successor_after_learner=dict(U=r1.U, L=r1.L, basis=r1.basis,
                                                                        certified_correction=r1.suffix),
                                           learner_continuation=pr["cont"])
                        jdump(out / "first_correction.json", first_trace, "w")
                        log(dict(phase="first_correction", trace=first_trace))
            episodes.append(res)
            jdump(out / "episodes.jsonl", res, "a")
        R, info, _ = fit(L, scaling)
        jdump(FR / f"D_weights_round{rnd}.json", R.to_json())
        log(dict(phase=f"round{rnd}", beta=beta, labels=L.counts(), fit=info, expert_cpu=round(E.cpu, 2),
                 counts=ctr))
    cpu_dagger = E.cpu
    # static arm: expert-state labels only, extra alternatives until matched expert CPU
    Ls = Labels()
    Ls.st = {k: copy.deepcopy(v) for k, v in L0.items()}
    Es = Expert(P)
    Es.cache = dict(cache0)     # expert-trajectory + label0 results only, no DAgger queries
    budget = cpu_dagger - cpu_label0
    extra_m = PROTO["alts_per_state"]
    while Es.cpu < budget and time_ok("static") and extra_m < 400:
        extra_m *= 2
        for ep in eps:
            s = ep["start"]
            Ls.cur = (ep["cohort"], ep["tier"], ep["band"])
            for t, ins in enumerate(ep["suffix"]):
                if Es.cpu >= budget or not time_ok("static"):
                    break
                label_expert_state(Es, Ls, ep["parent"], s, ep["r"] - t, tuple(ins), PROTO["alt_cap_s"], extra_m,
                                   PROTO["dest_alts_per_state"], f"{ep['id']}|{t}|static", dict(n=0, arith_in_menu=0,
                                                                                                dest_in_shortlist=0, write_in_menu=0))
                s = F.apply_ins(s, tuple(ins), T_of[ep["parent"]])
    Rs, infos, _ = fit(Ls, scaling, n_updates=info["updates"] if episodes else None)
    jdump(FR / "D_weights_static.json", Rs.to_json())
    log(dict(phase="static", labels=Ls.counts(), fit=infos, expert_cpu_extra=round(Es.cpu, 2),
             budget=round(budget, 2)))
    # savings vs continuing the same mistaken prefix (round-time learner vs final learner)
    sav = []
    for res in episodes:
        for mk in res["mistakes"][:1] + ([res["forced"]] if "forced" in res else []):
            if "cont" not in mk:
                continue
            p = P[res["parent"]]
            s1 = state_from_prefix(p, mk["prefix"])
            sf, ok = run_policy(R, p, s1, 2 * mk["r_before"] + 4)
            new = sf.cost - s1.cost if ok else None
            sav.append(dict(parent=res["parent"], round=res["round"], kind=mk["kind"], old=mk["cont"], new=new,
                            r_succ=mk.get("r_succ"),
                            saving=(mk["cont"] - new) if (mk["cont"] is not None and new is not None) else None))
    jdump(out / "savings.json", sav, "w")
    # evaluation: no expert at inference
    ev = {}
    if time_ok("eval") or a.eval_anyway:
        items = eval_items(split, P)
        pols = (("dagger", R), ("static", Rs), ("initial", R0))
        for name, _ in pols:
            ev[name] = []
        n_done = 0
        for it in items:                 # item-major: every policy on an item before the next item
            if now() >= t_hard:
                log(dict(phase="eval", stopped="eval wall limit", items_done=n_done, items=len(items)))
                break
            for name, RR in pols:
                ev[name] += eval_policy(RR, P, [it])
            n_done += 1
        items = items[:n_done]
        ev["builder"] = [dict(id=it["id"], completed=True, len=it["U_inc"], replayed=it["U_inc"]) for it in items]
        jdump(out / "eval.json", ev, "w")
    summ = {k: dict(n=len(v), completed=sum(x["completed"] for x in v), replayed=sum(x["replayed"] for x in v))
            for k, v in ev.items()}
    rec_parents = sorted({x["parent"] for x in sav if x["saving"] is not None and x["saving"] > 0})
    pos = sorted((x["saving"] for x in sav if x["saving"] is not None), reverse=True)
    nat_rec = sorted({res["parent"] for res in episodes for mk in res["mistakes"][:1]
                      if mk.get("kind") == "natural" and mk.get("recovered")})
    gates = dict(natural_recovery_parents=len(nat_rec), parents_with_positive_savings=len(rec_parents),
                 savings_excl_best=sum(pos[1:]) if pos else 0,
                 dagger_vs_static=(summ.get("static", {}).get("replayed", 0) - summ.get("dagger", {}).get("replayed", 0))
                 if summ else None)
    gates["advance"] = bool(gates["natural_recovery_parents"] >= 3 and gates["savings_excl_best"] > 0
                            and (gates["dagger_vs_static"] or 0) > 0)
    final = dict(labels=L.counts(), static_labels=Ls.counts(), counts=ctr, expert_cpu_dagger=round(cpu_dagger, 2),
                 expert_cpu_label0=round(cpu_label0, 2), expert_cpu_static_total=round(cpu_label0 + Es.cpu, 2),
                 coverage=cov, eval=summ, gates=gates, natural_recovery_parent_ids=nat_rec, savings_parent_ids=rec_parents,
                 by_cohort={c: sum(1 for ep in eps if ep["cohort"] == c) for c in ("W", "R")},
                 by_kind={k: sum(1 for ep in eps if ep.get("kind") == k) for k in {ep.get("kind") for ep in eps}}, n_episodes=len(eps),
                 savings=sav)
    jdump(out / "final.json", final, "w")
    # preserve the dataset
    with open(out / "labels.jsonl", "w") as f:
        for e in L.st.values():
            f.write(json.dumps(dict(parent=e["parent"], state=e["state"].log(), pos=sorted(map(list, e["pos"]), key=str),
                                    neg=sorted(map(list, e["neg"]), key=str),
                                    extra=[[v, list(d), list(r)] for (v, d), r in e["extra"].items()]), default=list) + "\n")
    with open(out / "queries.jsonl", "w") as f:
        for q in E.queries + [dict(q, arm="static") for q in Es.queries]:
            f.write(json.dumps(q) + "\n")
    log(dict(phase="final", summary={k: v for k, v in final.items() if k != "savings"}))


def cmd_selftest(a):
    """Synthetic pipeline check (no E data): fake certificates on seeded tiny puzzles."""
    import random
    rng = random.Random(0)
    P, eps = {}, []
    E = Expert(P)
    for k in range(6):
        lim = rng.choice([16, 20, 24])
        st = tuple(rng.sample(range(1, 8), 2))
        T = tuple(sorted(rng.sample([v for v in range(1, lim + 1) if v not in st], 3)))
        p = Puzzle(f"syn{k}", st, T, lim, 48)
        P[p.id] = p
        r = E.res(p.id, F.initial_state(p), 5.0, 6, "selftest")
        if r.exact:
            eps.append(dict(id=p.id, parent=p.id, start=F.initial_state(p), suffix=r.suffix, r=r.L, basis=r.basis,
                            cohort="W", tier="tiny", band="?"))
    L = Labels()
    cov = dict(n=0, arith_in_menu=0, dest_in_shortlist=0, write_in_menu=0)
    for ep in eps:
        s = ep["start"]
        for t, ins in enumerate(ep["suffix"]):
            label_expert_state(E, L, ep["parent"], s, ep["r"] - t, tuple(ins), 2.0, 6, 1, f"{ep['id']}|{t}", cov)
            s = F.apply_ins(s, tuple(ins), frozenset(P[ep["parent"]].targets))
    R, info, sc = fit(L)
    ctr = {k: 0 for k in ("agree", "tie", "natural_error", "prevention", "forced_mistake", "abstention")}
    logf = Path("/tmp/claude-0/s/919499637705/scratchpad/selftest_dec.jsonl")
    logf.parent.mkdir(parents=True, exist_ok=True)
    for ep in eps:
        episode(E, L, R, ep, 3, 0.0, logf, ctr, "selftest")
    print(json.dumps(dict(eps=len(eps), labels=L.counts(), fit=info, ctr=ctr, cov=cov, cpu=round(E.cpu, 2))))


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    x = sp.add_parser("all")
    x.add_argument("--until", default="15:40")
    x.add_argument("--eval-until", default="15:50")
    x.add_argument("--max-eps", type=int, default=0)
    x.add_argument("--eval-anyway", action="store_true")
    sp.add_parser("selftest")
    a = ap.parse_args()
    {"all": cmd_all, "selftest": cmd_selftest}[a.cmd](a)


if __name__ == "__main__":
    main()
