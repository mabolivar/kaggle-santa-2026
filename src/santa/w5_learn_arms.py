"""w5_learn_arms: fixtures (Wave 4 T tiny release table teacher), matched arms, evaluation and ledger helper."""
from __future__ import annotations

import hashlib
import json
import lzma
import os
import time
from pathlib import Path

import numpy as np

from . import w5_contract as W
from . import w5_learn as L
from .io import Puzzle

ROOT = Path(__file__).resolve().parents[2]
TINY_DIR = ROOT / "docs/plans/w4_exchange/w4_teacher"
LEDGER = ROOT / "docs/plans/w5_learn-data/ledger.jsonl"
CPU_CAP = 1800.0
CPU_USABLE = CPU_CAP * 0.85


# ----------------------------------------------------------------------------------------------------- ledger
def ledger_total() -> float:
    if not LEDGER.exists():
        return 0.0
    return sum(json.loads(l).get("cpu_s", 0.0) for l in LEDGER.read_text().splitlines() if l.strip())


def ledger_guard(planned: float = 0.0):
    tot = ledger_total()
    if tot + planned > CPU_USABLE:
        raise SystemExit(f"ledger guard: {tot:.1f}+{planned:.1f} > usable {CPU_USABLE:.0f} CPU-s")


class LedgerRun:
    """Context manager: appends one ledger row with process-CPU used (failures included)."""

    def __init__(self, name: str, cmd: str = "", planned: float = 0.0, note: str = ""):
        self.name, self.cmd, self.note = name, cmd, note
        ledger_guard(planned)

    def __enter__(self):
        self.t0 = time.process_time()
        self.w0 = time.time()
        return self

    def __exit__(self, et, ev, tb):
        row = {"run": self.name, "cmd": self.cmd, "cpu_s": round(time.process_time() - self.t0, 3),
               "wall_s": round(time.time() - self.w0, 2), "status": "ok" if et is None else f"error:{et.__name__}",
               "note": self.note, "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        LEDGER.parent.mkdir(parents=True, exist_ok=True)
        with open(LEDGER, "a") as f:
            f.write(json.dumps(row) + "\n")
        return False


# ----------------------------------------------------------------------------------------------------- tiny fixtures
def verify_tiny() -> bool:
    out = os.popen(f"cd {TINY_DIR} && sha256sum -c SHA256SUMS 2>&1").read()
    return "FAILED" not in out and out.count(": OK") == 7


def load_tiny():
    """-> (index {content_key: rec}, roots {parent: Puzzle}, split {parent: 'train'|'heldout'}). Only the train
    fraction is exposed by tiny_parents()."""
    idx, roots, split = {}, {}, {}
    for l in lzma.open(TINY_DIR / "w4_teacher_tiny_v1_relaxed_index.jsonl.xz", "rt"):
        r = json.loads(l)
        idx[r["content_key"]] = r
    for l in lzma.open(TINY_DIR / "w4_teacher_tiny_v1_relaxed_states.jsonl.xz", "rt"):
        r = json.loads(l)
        if r["step"] == "0":
            goals = tuple(sorted(int(x) for x in r["remaining_goals"]))
            roots[r["parent"]] = Puzzle(id=r["parent"], starting_values=tuple(int(x) for x in r["registers"]),
                                        targets=goals, value_limit=int(r["value_limit"]))
            split[r["parent"]] = r["split"]
    return idx, roots, split


def tiny_parents(roots, split, fit_frac: float = 0.7, salt: str = "w5-learn-fix|"):
    """Train fraction of synthetic_split only; own deterministic parent split fit/eval inside it."""
    fit, ev = [], []
    for pid in sorted(roots):
        if split[pid] != "train":
            continue
        h = int.from_bytes(hashlib.sha256((salt + pid).encode()).digest()[:8], "big") / 2 ** 64
        (fit if h < fit_frac else ev).append(roots[pid])
    return fit, ev


class TableTeacher:
    """EXACT relaxed_full labels from the Wave 4 tiny release: regret = k + V(s') - V(s). A key miss is UNKNOWN."""
    name = "w4_tiny_table_teacher"

    def __init__(self, idx):
        self.idx = idx
        self.misses = 0

    def V(self, state: W.State):
        if state.done:
            return 0
        r = self.idx.get(state.content_key())
        return int(r["V"]) if r is not None and r["proof_status"] == "EXACT" else None

    def label(self, state, plans, caps):
        vp = self.V(state)
        rows = []
        for p in plans:
            succ = W.apply(state, p)
            vs = self.V(succ)
            ok = vp is not None and vs is not None
            self.misses += 0 if ok else 1
            reg = len(p.writes) + vs - vp if ok else None
            rows.append(W.make_record(
                "label", state_key=state.state_key, content_key=state.content_key(), plan_id=p.plan_id,
                k=len(p.writes), scope="relaxed_full", proof_status="EXACT" if ok else "UNKNOWN", regret_lo=reg,
                regret_hi=reg, v_parent=vp, v_successor=vs, teacher=self.name, cpu=0.0,
                reason="w4 tiny release table" if ok else "content_key not in table"))
        return rows


class BFSTeacher(TableTeacher):
    """EXACT relaxed_full labels by exhaustive relaxed BFS (w4_contract.relaxed_optimum), memoised by content_key.
    Fixture-scale only (limits <= 32, <= 4 goals). Depth-cap miss is UNKNOWN (counted as a proof failure)."""
    name = "w5_learn_bfs_teacher"

    def __init__(self, max_depth: int = 8):
        self.idx, self.misses, self.max_depth, self.cache = {}, 0, max_depth, {}

    def V(self, state: W.State):
        if state.done:
            return 0
        k = state.content_key()
        if k not in self.cache:
            from . import w4_contract as C4
            d, _ = C4.relaxed_optimum(sorted(state.values), list(state.remaining), state.limit, self.max_depth)
            self.cache[k] = d
        return self.cache[k]


def synth_parents(n: int = 66, seed: int = 7, fit_frac: float = 0.7):
    """Mid-size synthetic parents (starts {1}, 3-4 goals, limit 16..32), train fraction of w4 synthetic_split only."""
    import random
    from . import w4_contract as C4
    rnd = random.Random(seed)
    fit, ev, seen = [], [], set()
    while len(fit) + len(ev) < n:
        lim = rnd.choice([16, 20, 24, 28, 32])
        goals = sorted(rnd.sample(range(3, lim), rnd.choice([3, 3, 4])))
        key = (lim, tuple(goals))
        if key in seen or C4.synthetic_split([1], goals, lim) != "train":
            continue
        seen.add(key)
        pid = f"synth:{lim}:{'-'.join(map(str, goals))}"
        pz = Puzzle(id=pid, starting_values=(1,), targets=tuple(goals), value_limit=lim)
        h = int.from_bytes(hashlib.sha256(("w5-learn-fix|" + pid).encode()).digest()[:8], "big") / 2 ** 64
        (fit if h < fit_frac else ev).append(pz)
    return fit, ev


# ----------------------------------------------------------------------------------------------------- play / eval
def play(coll: L.Collector, root: W.State, picker, max_steps=200):
    """Roll from root with picker(state, menu, rows, ex)->index. Records regret of each chosen plan (certified only)."""
    s, steps = root, []
    vroot = None
    while not s.done and len(steps) < max_steps:
        menu = coll._menu(s)
        if menu is None:
            return None
        rows = coll._label(s, menu, root)
        ex = None
        if rows is not None:
            ex, _ = L.make_example(s, menu, rows, source="eval", allow_rollout=coll.allow_rollout)
            if vroot is None and rows[0]["v_parent"] is not None:
                vroot = rows[0]["v_parent"]
        i = picker(s, menu, rows, ex)
        steps.append({"step": s.step, "chosen": i, "kind": menu[i].kind, "n": len(menu),
                      "regret": float(ex["hi"][i]) if ex is not None else None,
                      "optimal": bool(ex["opt"][i]) if ex is not None else None,
                      "informative": bool(ex is not None and not ex["opt"].all())})
        s = W.apply(s, menu[i])
    return {"final": s, "steps": steps, "vroot": vroot}


def student_picker(student):
    def pick(s, menu, rows, ex):
        sc = student.scores(s, menu)
        return max(range(len(menu)), key=lambda k: (sc[k], -k))
    return pick


def baseline_picker(s, menu, rows, ex):
    return next(k for k, p in enumerate(menu) if p.kind == "baseline")


def expert_picker(s, menu, rows, ex):
    return L.expert_index(menu, rows) if rows is not None and ex is not None else baseline_picker(s, menu, rows, ex)


def _cont(r):
    post = [y for y in r["steps"] if y["regret"] is not None]
    return {"extra_regret": sum(y["regret"] for y in post), "decisions": len(post),
            "optimal": sum(1 for y in post if y["optimal"]),
            "informative": sum(1 for y in post if y["informative"]),
            "informative_optimal": sum(1 for y in post if y["informative"] and y["optimal"])}


def evaluate(coll: L.Collector, student, puzzles, with_recovery=True):
    """Ordinary student trajectories (full) + separately marked stress recovery, labelled offline by the teacher of
    ``coll`` (the student never sees labels). Stress: at each informative student-visited state force the first
    strictly-worse plan, then continue with the student or the builder baseline; extra regret after the deviation
    (0 = fully recovers) is compared across continuations."""
    comp = W.Completion()
    out = {"ordinary": [], "stress": []}
    for pz in puzzles:
        root = W.root_state(pz)
        if root.done:
            continue
        b = comp.complete(root)
        res = play(coll, root, student_picker(student))
        ref = play(coll, root, expert_picker)
        if res is None or ref is None:
            continue
        st = res["steps"]
        out["ordinary"].append({
            "parent": pz.id, "builder_writes": len(b.prefix), "student_writes": len(res["final"].prefix),
            "expert_writes": len(ref["final"].prefix), "vroot": res["vroot"],
            "decisions": len(st), "informative": sum(x["informative"] for x in st),
            "informative_optimal": sum(1 for x in st if x["informative"] and x["optimal"]),
            "nonbaseline": sum(1 for x in st if x["kind"] != "baseline"),
            "certified_decisions": sum(1 for x in st if x["regret"] is not None),
            "regret_sum": sum(x["regret"] for x in st if x["regret"] is not None)})
        if not with_recovery:
            continue
        s = root
        for x in st:
            menu = coll._menu(s)
            rows = coll._label(s, menu, root)
            ex, _ = L.make_example(s, menu, rows, source="stress")
            if ex is not None and not ex["opt"].all():
                j = next(j for j in range(len(menu)) if not ex["opt"][j])
                succ = W.apply(s, menu[j])
                rec = {"parent": pz.id, "step": s.step, "dev_regret": float(ex["hi"][j]), "chooser": "forced_stress"}
                for nm, pk in (("student", student_picker(student)), ("baseline", baseline_picker)):
                    r = play(coll, succ, pk)
                    if r is not None:
                        rec.update({f"{nm}_{k}": v for k, v in _cont(r).items()})
                out["stress"].append(rec)
            s = W.apply(s, menu[x["chosen"]])
    return out


def summarise_eval(ev: dict) -> dict:
    o, s = ev["ordinary"], ev["stress"]
    d = {"parents": len(o)}
    if o:
        d.update(
            informative_decisions=sum(x["informative"] for x in o),
            informative_optimal=sum(x["informative_optimal"] for x in o),
            decisions=sum(x["decisions"] for x in o), nonbaseline=sum(x["nonbaseline"] for x in o),
            regret_sum_student=sum(x["regret_sum"] for x in o),
            writes_builder=sum(x["builder_writes"] for x in o), writes_student=sum(x["student_writes"] for x in o),
            writes_expert=sum(x["expert_writes"] for x in o),
            win=sum(1 for x in o if x["student_writes"] < x["builder_writes"]),
            tie=sum(1 for x in o if x["student_writes"] == x["builder_writes"]),
            loss=sum(1 for x in o if x["student_writes"] > x["builder_writes"]))
    d["stress_n"] = len(s)
    if s:
        g = lambda k: sum(x.get(k, 0) for x in s)
        d.update(stress_extra_student=g("student_extra_regret"), stress_extra_baseline=g("baseline_extra_regret"),
                 stress_info_student=g("student_informative"), stress_info_opt_student=g("student_informative_optimal"),
                 stress_info_baseline=g("baseline_informative"), stress_info_opt_baseline=g("baseline_informative_optimal"))
    return d


# ----------------------------------------------------------------------------------------------------- arms
DEFAULT_CFG = {"iters": 3, "queries_per_iter": 40, "traj_cap": 6, "steps_per_iter": 30, "batch": 8, "lr": 0.02,
               "hidden": 8}


def run_arm(arm: str, beta: float, seed: int, fit_puzzles, gen, teacher_for, cfg=None, allow_rollout=False,
            coll: L.Collector | None = None, starts=None, base_data=None, expert_fallback="student"):
    """arm in {'static','dagger','pairwise'}. static = expert roll-in at every iteration (beta forced to 1).
    pairwise = dagger collection at ``beta`` with the cost-weighted pairwise loss. Same seed -> same init, parent
    order, u draws, number of queries and gradient steps for every arm (the matched design)."""
    cfg = {**DEFAULT_CFG, **(cfg or {})}
    net = L.Net(seed, cfg["hidden"])
    init_hash = net.weights_hash()
    coll = coll or L.Collector(gen, teacher_for, allow_rollout=allow_rollout)
    eff_beta = 1.0 if arm == "static" else beta
    mode = "pairwise" if arm == "pairwise" else "multilabel"
    order = list(np.random.default_rng(seed).permutation(len(starts) if starts is not None else len(fit_puzzles)))
    data, upd = list(base_data or []), []
    q_total, j = 0, 0
    for it in range(cfg["iters"]):
        student = L.Student(net, tag=f"{arm}.it{it}")
        spent = 0
        while spent < cfg["queries_per_iter"]:
            rng = np.random.default_rng([seed, it, j])
            n = min(cfg["traj_cap"], cfg["queries_per_iter"] - spent)
            before = coll.queries
            start = starts[order[j % len(order)]] if starts is not None else W.root_state(fit_puzzles[order[j % len(order)]])
            exs, _, _ = coll.rollin(start, student, eff_beta, rng, episode=f"{arm}:{seed}:{it}:{j}",
                                    max_queries=n, source="student" if eff_beta < 1 else "expert",
                                    expert_fallback=expert_fallback)
            spent += max(1, coll.queries - before)
            j += 1
            data += exs
        upd.append(L.update(net, data, np.random.default_rng([seed, it, 99]), cfg["steps_per_iter"], cfg["batch"],
                            mode, cfg["lr"]))
        q_total += spent
    return {"arm": arm, "beta": eff_beta, "seed": seed, "net": net, "init_hash": init_hash,
            "final_hash": net.weights_hash(), "queries": q_total, "examples": len(data),
            "distinct_states": len({e["state_key"] for e in data}),
            "informative": sum(1 for e in data if not e["opt"].all()), "pairs": L.weight_spread(data), "updates": upd,
            "data": data, "fail": dict(coll.fail), "coll": coll}
