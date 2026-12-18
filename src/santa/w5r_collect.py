"""R2.1 data collection: environments (production and scripted fixture), Qroll with a content-addressed cache,
the round-0 root pass, and the paired S/D visit of spec section 4 (steps 1-6).

Rollout labels are conditional on the unchanged builder and are never certificates."""
from __future__ import annotations

import contextlib
import json
import os
import signal
import time

import numpy as np

from . import w5_contract as W
from . import w5_loop as LP
from .w5r_features import H, action_id, prepare_menu, raw_features, zfeatures


class CpuTimeout(Exception):
    pass


@contextlib.contextmanager
def cpu_cap(seconds: float):
    """Raise CpuTimeout when this process has used `seconds` more CPU (user+sys)."""
    def _h(sig, frm):
        raise CpuTimeout(f"cpu cap {seconds}s")
    old = signal.signal(signal.SIGPROF, _h)
    signal.setitimer(signal.ITIMER_PROF, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_PROF, 0)
        signal.signal(signal.SIGPROF, old)


# ----------------------------------------------------------------------------------------------- environments
class ProdEnv:
    """Pinned GroupGenerator() with default arguments, menu_max=8, unchanged builder, common allocator."""

    def __init__(self, puzzles: dict, gen=None, caps=None):
        from .w5_generate import GroupGenerator
        self.puzzles = puzzles
        self.gen = gen or GroupGenerator()
        self.caps = caps or {"menu_max": 8}
        self.comp = W.Completion()
        self._covers: dict = {}
        self.cfg = {"generator": self.gen.name, "menu_max": self.caps["menu_max"], "builder_K": W.BUILDER_K,
                    "allocator": "rank_schedule.schedule_squeeze", "contract": W.CONTRACT_VERSION}
        self.cfg_hash = H(self.cfg)
        self.menu_dropped = 0

    def _chk(self, state):
        prev = self._covers.setdefault(state.state_key, state.covers)
        if prev != state.covers:
            raise W.ContractError(f"state_key {state.state_key[:12]} seen with two different covers")

    def baseline(self, state):
        self._chk(state)
        return W.builder_step(state)

    def menu(self, state):
        self._chk(state)
        raw = LP.checked_menu(self.gen, state, self.caps)
        menu, dropped = prepare_menu(raw, W.builder_step(state), state)
        self.menu_dropped += len(dropped)
        return menu

    def complete(self, state):
        self._chk(state)
        return self.comp.complete(state)


class FixtureEnv:
    """Scripted menus and completions for the section 4 worked fixture (no generator, no builder)."""
    RECIPE = {3: ("+", 2, 1), 5: None, 10: ("+", 5, 5), 20: ("+", 10, 10)}

    def __init__(self, puzzle):
        self.puzzles = {puzzle.id: puzzle}
        self.cfg = {"fixture": True}
        self.cfg_hash = H(self.cfg)
        self.comp = None
        self.menu_dropped = 0
        P = W.make_plan
        self.B = P([("+", 1, 1, 2), ("+", 2, 1, 3)], "baseline", "fix", covers=(3,))
        self.C = P([("+", 1, 1, 2), ("+", 2, 2, 4)], "joint", "fix", covers=())
        self.X = P([("+", 2, 1, 3), ("+", 4, 1, 5)], "baseline", "fix", covers=(3, 5))
        self.Y = P([("+", 4, 4, 8), ("+", 8, 2, 10)], "joint", "fix", covers=(10,))
        self.Z = P([("+", 3, 2, 5)], "baseline", "fix", covers=(5,))      # singleton menu after B

    def baseline(self, state):
        if 4 in state.values:
            return self.X
        return self.Z if 2 in state.values else self.B

    def menu(self, state):
        if 4 in state.values:
            raw = [self.X, self.Y]
        elif 2 in state.values:
            raw = [self.Z]
        else:
            raw = [self.B, self.C]
        return prepare_menu(raw, self.baseline(state), state)[0]

    def complete(self, state):
        s = state
        while not s.done:
            t = s.remaining[0]
            if t == 5:
                op = ("+", 4, 1) if 4 in s.values else ("+", 3, 2)
            else:
                op = self.RECIPE[t]
            p = W.make_plan([(op[0], op[1], op[2], t)], "stress", "fix-script", covers=(t,))
            s = W.apply(s, p)
        return s


# ----------------------------------------------------------------------------------------------- Qroll
class QStore:
    """Content-addressed Qroll cache. Key = full prefix, commits, covers, ordered action, parent and config."""

    def __init__(self, path=None, witness_dir=None):
        self.mem: dict = {}
        self.path = path
        self.witness_dir = witness_dir
        self.counts = {"fresh": 0, "cache_mem": 0, "cache_disk": 0, "timeout": 0, "error": 0}
        self.disk_keys: set = set()
        self.guard = None            # callable(cap) raising before a fresh completion would exceed a phase budget
        if path and os.path.exists(path):
            for line in open(path):
                r = json.loads(line)
                self.mem[r["key"]] = r
                self.disk_keys.add(r["key"])

    @staticmethod
    def key(env, state, plan):
        return H([state.parent, [list(w) for w in state.prefix], list(state.commits),
                  [list(c) for c in state.covers], action_id(plan), env.cfg_hash])

    def q(self, env, state, plan, cap=15.0):
        """Verified full-program length after applying `plan` at `state` and finishing with the unchanged builder.
        Returns (record, provenance)."""
        k = self.key(env, state, plan)
        if k in self.mem:
            prov = "cache_disk" if k in self.disk_keys else "cache_mem"
            self.counts[prov] += 1
            return self.mem[k], prov
        if self.guard:
            self.guard(cap)
        t0 = time.process_time()
        rec = {"key": k, "parent": state.parent, "state_key": state.state_key, "action_id": action_id(plan),
               "plan_id": plan.plan_id, "step": state.step}
        try:
            with cpu_cap(cap):
                succ = W.apply(state, plan)
                end = succ if succ.done else env.complete(succ)
                prog, info = W.finish(env.puzzles[state.parent], end)
            rec.update(status="ok", length=int(info["replayed_len"]), committed=int(info["committed_writes"]),
                       program_sha=info["program_sha"], end_key=end.state_key)
            self._witness(info["program_sha"], prog)
        except CpuTimeout as e:
            rec.update(status="timeout", error=str(e))
            self.counts["timeout"] += 1
        except Exception as e:                     # recorded as a missing label; never imputed
            rec.update(status="error", error=f"{type(e).__name__}: {e}")
            self.counts["error"] += 1
        rec["cpu"] = round(time.process_time() - t0, 4)
        self.mem[k] = rec
        if rec["status"] == "ok":
            self.counts["fresh"] += 1
        if self.path:
            with open(self.path, "a") as f:
                f.write(json.dumps(rec, sort_keys=True) + "\n")
            self.disk_keys.add(k)
        return rec, "fresh"

    def _witness(self, sha, prog):
        if not self.witness_dir:
            return
        p = os.path.join(self.witness_dir, sha[:16] + ".json")
        if not os.path.exists(p):
            with open(p, "w") as f:
                json.dump([list(i) for i in prog], f, separators=(",", ":"))


# ----------------------------------------------------------------------------------------------- helpers
def hash_order(menu, rnd, state):
    """Nonbaseline alternatives in ascending digest of [0,round,parent,state_key,action_id,'query'], then id."""
    alts = [(H([0, rnd, state.parent, state.state_key, action_id(p), "query"]), action_id(p), i)
            for i, p in enumerate(menu) if i > 0]
    return [i for _, _, i in sorted(alts)]


def mix_executes_proposal(rnd, parent) -> bool:
    if rnd >= 2:
        return True
    return int(H([0, rnd, parent, "mix"])[:2], 16) >= 128


def _ok(r):
    return r is not None and r.get("status") == "ok"


def _cmp(la, lb):
    """+1: a shorter, -1: b shorter, 0 tie."""
    return (lb > la) - (lb < la)


def menu_hash(menu):
    return H([action_id(p) for p in menu])


def root_menus(env, parents):
    return {par: env.menu(W.root_state(env.puzzles[par])) for par in parents}


def x_rows_for_scale(env, menus):
    rows = []
    for par, menu in menus.items():
        F = raw_features(W.root_state(env.puzzles[par]), menu)
        rows.extend(F[1:] - F[0])
    return np.array(rows) if rows else None


# ----------------------------------------------------------------------------------------------- round 0
def round0_visit(env, store, parent, scale, cap=15.0):
    """Query the root baseline and the first min(2, m-1) alternatives in frozen order; emit all strict pairs."""
    s = W.root_state(env.puzzles[parent])
    menu = env.menu(s)
    F = raw_features(s, menu)
    Z = zfeatures(F, scale)
    qs = []
    for i in range(0, 1 + min(2, len(menu) - 1)):
        t0 = time.process_time()
        r, prov = store.q(env, s, menu[i], cap)
        qs.append({"i": i, "action": action_id(menu[i]), "rec": r, "prov": prov})
    return {"run": "w5r21", "round": 0, "arm": "shared", "split": "train", "parent": parent, "depth": 1,
            "state_key": s.state_key, "menu_hash": menu_hash(menu), "menu": [action_id(p) for p in menu],
            "menu_writes": [[list(w) for w in p.writes] for p in menu], "features": F.tolist(), "z": Z.tolist(),
            "queried": [{"action": q["action"], "index": q["i"],
                         "reason": "baseline" if q["i"] == 0 else "frozen_order",
                         "status": q["rec"]["status"], "length": q["rec"].get("length"),
                         "committed": q["rec"].get("committed"), "witness": q["rec"].get("program_sha"),
                         "cpu": q["rec"]["cpu"], "provenance": q["prov"]} for q in qs]}


def pairs_from_round0(row):
    """All strict pairs among the completed queried actions (<= 3 per parent)."""
    out = []
    qd = [q for q in row["queried"] if q["status"] == "ok"]
    for a in range(len(qd)):
        for b in range(a + 1, len(qd)):
            x, y = qd[a], qd[b]
            if x["length"] == y["length"]:
                continue
            w, l = (x, y) if x["length"] < y["length"] else (y, x)
            d = np.array(row["z"][w["index"]]) - np.array(row["z"][l["index"]])
            out.append({"parent": row["parent"], "round": 0, "visit": f"0:1:shared",
                        "ids": (w["action"], l["action"]), "d": d})
    return out


# ----------------------------------------------------------------------------------------------- paired visit
def visit(env, store, parent, arm, rnd, policy, policy_hash, cap=15.0, scale=None):
    """One episode start of arm `arm` in round `rnd` under the frozen `policy`. Returns a list of 1 or 2 depth
    rows plus an `episode` summary. Never lets a label change the executed action."""
    t_start = time.process_time()
    s = W.root_state(env.puzzles[parent])
    menu = env.menu(s)
    idx, det = policy.decide(s, menu)
    F = np.array(det["features"]) if det.get("features") else raw_features(s, menu)
    Z = np.array(det["z"]) if det.get("z") else zfeatures(F, policy.scale)
    p = idx
    if p != 0:
        c, c_reason = p, "proposal"
    else:
        order = hash_order(menu, rnd, s)
        c, c_reason = (order[0], "hash_challenger") if order else (None, "singleton")
    rows = []
    row1 = {"run": "w5r21", "round": rnd, "arm": arm, "split": "train", "parent": parent, "depth": 1,
            "policy_hash": policy_hash, "state_key": s.state_key, "menu_hash": menu_hash(menu),
            "menu": [action_id(x) for x in menu], "features": F.tolist(), "z": Z.tolist(),
            "scores": det["scores"], "proposed": action_id(menu[p]), "proposed_index": p,
            "policy_error": det.get("error"), "queried": [], "retention": None}
    qb = qc = None
    if c is not None:
        qb, pb = store.q(env, s, menu[0], cap)
        qc, pc = store.q(env, s, menu[c], cap)
        row1["queried"] = [
            {"action": action_id(menu[0]), "index": 0, "reason": "baseline", **_qs(qb, pb)},
            {"action": action_id(menu[c]), "index": c, "reason": c_reason, **_qs(qc, pc)}]
    else:
        row1["retention_reason"] = "singleton_menu"
    comp1 = _ok(qb) and _ok(qc)
    row1["complete"] = bool(comp1)
    if comp1:
        row1["preferred"] = _winner(menu, 0, c, qb["length"], qc["length"])
        row1["tie"] = qb["length"] == qc["length"]
        row1["proposal_status"] = ("p_equals_baseline" if p == 0 else
                                   "p_loses" if qc["length"] > qb["length"] else
                                   "p_wins" if qc["length"] < qb["length"] else "p_tie")
        row1["prevention_correction"] = bool(p != 0 and qc["length"] > qb["length"])
        row1["pair"] = _pair(Z, 0, c, qb["length"], qc["length"], menu)
    # step 3: execute using only the frozen proposal and mix
    mix_p = mix_executes_proposal(rnd, parent) if arm == "D" else False
    e = p if (arm == "D" and mix_p) else 0
    row1.update(mix=("proposal" if mix_p else "baseline"), executed=action_id(menu[e]), executed_index=e)
    t = W.apply(s, menu[e])
    row1["successor_key"] = t.state_key
    rows.append(row1)
    ep = {"parent": parent, "arm": arm, "round": rnd, "root_cpu": 0.0}
    # step 4: successor menu regenerated at the actual state
    if t.done:
        rows.append({"run": "w5r21", "round": rnd, "arm": arm, "parent": parent, "depth": 2, "policy_hash": policy_hash,
                     "state_key": t.state_key, "complete": False, "retention_reason": "terminal"})
        row1["cpu"] = round(time.process_time() - t_start, 4)
        return rows, ep
    menu2 = env.menu(t)
    idx2, det2 = policy.decide(t, menu2)
    F2 = np.array(det2["features"]) if det2.get("features") else raw_features(t, menu2)
    Z2 = np.array(det2["z"]) if det2.get("z") else zfeatures(F2, policy.scale)
    p2 = idx2
    if p2 != 0:
        c2, c2_reason = p2, "proposal"
    else:
        o2 = hash_order(menu2, rnd, t)
        c2, c2_reason = (o2[0], "hash_challenger") if o2 else (None, "singleton")
    row2 = {"run": "w5r21", "round": rnd, "arm": arm, "split": "train", "parent": parent, "depth": 2,
            "policy_hash": policy_hash, "state_key": t.state_key, "prefix_len": len(t.prefix),
            "menu_hash": menu_hash(menu2), "menu": [action_id(x) for x in menu2], "features": F2.tolist(),
            "z": Z2.tolist(), "scores": det2["scores"], "proposed": action_id(menu2[p2]), "proposed_index": p2,
            "policy_error": det2.get("error"), "executed_first_action": action_id(menu[e]),
            "branches": {"e_branch_root_action": action_id(menu[e]), "second_action_b2": action_id(menu2[0]),
                         "second_action_c2": action_id(menu2[c2]) if c2 is not None else None},
            "queried": [], "retention": None}
    # step 5: Qroll(t,b2) is Qroll(s,e) -- the completion of e starts with b2. Assert before reusing.
    qe = None
    if c is not None:
        qe = (qb if e == 0 else qc) if (_ok(qb) and _ok(qc)) else None
    else:                                   # singleton root: the executed baseline still needs its own Qroll
        qe, _ = store.q(env, s, menu[e], cap)
        qe = qe if _ok(qe) else None
    if action_id(env.baseline(t)) != action_id(menu2[0]):
        raise W.ContractError("successor baseline differs from menu baseline (contract error)")
    if qe is not None and env.comp is not None and qe.get("end_key"):
        sb = W.apply(t, menu2[0])
        hit = env.comp.cache.get(sb.state_key)
        if hit is not None and hit.state_key != qe["end_key"]:
            raise W.ContractError("cache reuse equality failed: Q(t,b2) != Q(s,e)")
    qc2 = None
    if c2 is not None:
        qc2, pc2 = store.q(env, t, menu2[c2], cap)
        qb2prov = "reused_from_root_Q(s,e)" if qe is not None else None
        row2["queried"] = [
            {"action": action_id(menu2[0]), "index": 0, "reason": "baseline", **(_qs(qe, qb2prov) if qe else {"status": "missing"})},
            {"action": action_id(menu2[c2]), "index": c2, "reason": c2_reason, **_qs(qc2, pc2)}]
    else:
        row2["retention_reason"] = "singleton_menu"
    comp2 = qe is not None and _ok(qc2)
    row2["complete"] = bool(comp2)
    if comp2:
        row2["preferred"] = _winner(menu2, 0, c2, qe["length"], qc2["length"])
        row2["tie"] = qe["length"] == qc2["length"]
        row2["proposal_status"] = ("p_equals_baseline" if p2 == 0 else
                                   "p_loses" if qc2["length"] > qe["length"] else
                                   "p_wins" if qc2["length"] < qe["length"] else "p_tie")
        row2["second_decision_correction"] = bool(p2 != 0 and qc2["length"] > qe["length"])
        row2["student_second_choice_len"] = qe["length"] if p2 == 0 else qc2["length"]
        row2["pair"] = _pair(Z2, 0, c2, qe["length"], qc2["length"], menu2)
        # recovery after a mistake: e already shown inferior at s, and the student's second choice beats b2
        e_inferior = comp1 and e != 0 and qc["length"] > qb["length"]
        row2["recovery_after_mistake"] = bool(e_inferior and p2 != 0 and qc2["length"] < qe["length"])
        row2["e_inferior_at_root"] = bool(e_inferior)
    rows.append(row2)
    row1["cpu"] = round(time.process_time() - t_start, 4)
    return rows, ep


def _qs(rec, prov):
    return {"status": rec["status"], "length": rec.get("length"), "committed": rec.get("committed"),
            "witness": rec.get("program_sha"), "cpu": rec.get("cpu"), "provenance": prov,
            "error": rec.get("error")}


def _winner(menu, i, j, li, lj):
    if li == lj:
        return None
    return action_id(menu[i] if li < lj else menu[j])


def _pair(Z, i, j, li, lj, menu):
    """Strict pair record or None (tie)."""
    if li == lj:
        return None
    w, l = (i, j) if li < lj else (j, i)
    return {"ids": [action_id(menu[w]), action_id(menu[l])], "d": (Z[w] - Z[l]).tolist(),
            "lengths": [min(li, lj), max(li, lj)]}


# ----------------------------------------------------------------------------------------------- retention
def retain(rows_s, rows_d):
    """Paired S/D retention per (round, parent, depth): keep both only if both arms have a complete comparison.
    Mutates the rows' 'retention' field and returns counts."""
    key = lambda r: (r["round"], r["parent"], r["depth"])
    ds = {key(r): r for r in rows_s}
    dd = {key(r): r for r in rows_d}
    counts = {"retained": 0, "excluded": 0}
    for k in sorted(set(ds) | set(dd)):
        a, b = ds.get(k), dd.get(k)
        ok = bool(a and b and a.get("complete") and b.get("complete"))
        for r in (a, b):
            if r is not None:
                r["retention"] = "retained" if ok else "excluded"
                if not ok:
                    r["retention_reason"] = r.get("retention_reason") or (
                        "other_arm_incomplete" if r.get("complete") else "incomplete_comparison")
        counts["retained" if ok else "excluded"] += 2 if (a and b) else 1
    return counts


def pairs_from_rows(rows):
    """Strict pairs from retained visit rows (ties yield none). Visit id = round:depth:arm."""
    out = []
    for r in rows:
        if r.get("retention") == "retained" and r.get("pair"):
            pr = r["pair"]
            out.append({"parent": r["parent"], "round": r["round"], "visit": f"{r['round']}:{r['depth']}:{r['arm']}",
                        "ids": tuple(pr["ids"]), "d": np.array(pr["d"], dtype=np.float64)})
    return out


# ----------------------------------------------------------------------------------------------- online runs
def online_run(env, parent, chooser, ctl_len=None, cap=10.0, steps=2):
    """Section 6: at most `steps` decisions (root and the following one), then the unchanged builder finishes.
    chooser(state, menu, step) -> (index, detail). Returns a record; failures keep the control length."""
    t0 = time.process_time()
    rec = {"parent": parent, "decisions": [], "status": "ok"}
    try:
        with cpu_cap(cap):
            s = W.root_state(env.puzzles[parent])
            for step in range(steps):
                if s.done:
                    break
                menu = env.menu(s)
                i, det = chooser(s, menu, step)
                rec["decisions"].append({"step": step, "state_key": s.state_key, "menu": [action_id(p) for p in menu],
                                         "chosen": action_id(menu[i]), "chosen_index": i,
                                         "scores": det.get("scores"), "features": det.get("features"),
                                         "z": det.get("z"), "contrib": det.get("contrib_chosen"),
                                         "error": det.get("error"), "writes": [list(w) for w in menu[i].writes]})
                s = W.apply(s, menu[i])
            end = s if s.done else env.complete(s)
            prog, info = W.finish(env.puzzles[parent], end)
            rec.update(length=int(info["replayed_len"]), committed=int(info["committed_writes"]),
                       program_sha=info["program_sha"])
    except CpuTimeout as e:
        rec.update(status="timeout", error=str(e), length=None)
    except Exception as e:
        rec.update(status="error", error=f"{type(e).__name__}: {e}", length=None)
    rec["cpu"] = round(time.process_time() - t0, 4)
    rec["control_length"] = ctl_len
    rec["retained_length"] = rec["length"] if rec.get("length") is not None else ctl_len
    return rec
