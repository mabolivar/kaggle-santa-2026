"""Bounded static vs DAgger diagnostic on fit parents (protocol frozen in docs/plans/w5_learn-results.md).
Run: taskset -c 3 env OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src flock -n /home/user/wt3/bench3.lock python scripts/w5_learn_diag.py"""
import argparse
import json
import time
from collections import Counter, defaultdict

import numpy as np

from santa import w5_contract as W
from santa import w5_learn as L
from santa import w5_learn_arms as A
from santa import w5_loop as LP
from santa.io import load_puzzles
from santa.w5_generate import GroupGenerator
from santa.w5_teacher import ProofTeacher

TRAIN = ["practice_0038", "practice_0106", "practice_0158", "practice_0111"]
HELD = ["practice_0058", "practice_0075"]
INC = {"practice_0058": 247, "practice_0075": 184}
ARMS = [("offline", 1.0), ("static", 1.0), ("dagger", 0.5), ("dagger", 0.0), ("pairwise", 0.5)]
LAB_CAP_PER_RUN, EPISODE_CAP = 25.0, 330.0


class CachedGen:
    """Deterministic menu cache by state_key (diagnostic only; CPU of propose is not part of any claim here)."""

    def __init__(self, g):
        self.g, self.name, self.c = g, g.name, {}

    def propose(self, s, caps):
        if s.state_key not in self.c:
            self.c[s.state_key] = self.g.propose(s, caps)
        return self.c[s.state_key]


class GuardedTeacher:
    name = "w5_teacher_v0.guarded"

    def __init__(self, T, cap):
        self.T, self.cap, self.spent = T, cap, 0.0

    def label(self, state, plans, caps):
        if self.spent >= self.cap:
            raise RuntimeError("label cpu cap")
        t = time.process_time()
        try:
            return self.T.label(state, plans, caps)
        finally:
            self.spent += time.process_time() - t


def norm(r):
    f = lambda x: None if x in (None, "None") else int(x)
    return {**r, "regret_lo": f(r["regret_lo"]), "regret_hi": f(r["regret_hi"]), "k": int(r["k"])}


def load_all(puz):
    traces = defaultdict(list)
    for l in open("docs/plans/w5_learn-data/probe_traces.jsonl"):
        r = W.loads(l)
        traces[r["parent"]].append(r)
    states, menus = {}, {}
    for pid, rs in traces.items():
        s = W.root_state(puz[pid])
        for r in sorted(rs, key=lambda r: int(r["step"])):
            plans = [W.make_plan([tuple(w) for w in p["writes"]], p["kind"], p["source"], p["covers"], p["meta"]) for p in r["menu"]]
            assert s.state_key == r["state_key"]
            states[s.state_key], menus[s.state_key] = s, plans
            s = W.apply(s, next(p for p in plans if p.plan_id == r["chosen"]))
    labels = defaultdict(dict)
    for path in ("docs/plans/w5_exchange/w5_teacher/labels.jsonl", "docs/plans/w5_learn-data/labels_L.jsonl"):
        for l in open(path):
            r = json.loads(l)
            labels[r["state_key"]][r["plan_id"]] = norm(r)
    return states, menus, labels


def examples_from(states, menus, labels, parents, counts):
    out = []
    for sk, s in states.items():
        if s.parent not in parents or sk not in labels:
            continue
        rows = [labels[sk].get(p.plan_id) for p in menus[sk]]
        counts[(s.parent, "labelled_menus")] += 1
        if any(r is None for r in rows):
            counts[(s.parent, "partial_rows")] += 1
            continue
        ex, _ = L.make_example(s, menus[sk], rows, source="offline")
        if ex is None:
            counts[(s.parent, "uncertified_menus")] += 1
            continue
        counts[(s.parent, "certified_menus")] += 1
        if ex["pairs"]:
            counts[(s.parent, "strict_states")] += 1
        out.append(ex)
    return out


def pair_examples(states, menus, labels, parents):
    """Pair-level held-out evaluation (amendment): certified strict pairs from any labelled menu, even if other plans
    of the menu are uncertified. Needs no claim about the rest of the menu."""
    out = []
    for sk, s in states.items():
        if s.parent not in parents or sk not in labels:
            continue
        rows = [labels[sk].get(p.plan_id) for p in menus[sk]]
        ok = [i for i, r in enumerate(rows) if r and L.certified(r)]
        pairs = [(i, j, float(rows[j]["regret_lo"] - rows[i]["regret_hi"])) for i in ok for j in ok
                 if rows[i]["regret_hi"] < rows[j]["regret_lo"]]
        if pairs:
            out.append({"parent": s.parent, "state_key": sk, "X": L.featurize(s, menus[sk]), "pairs": pairs, "opt": None,
                        "base": menus[sk].index(next(p for p in menus[sk] if p.kind == "baseline")),
                        "kinds": [p.kind for p in menus[sk]]})
    return out


def agreement(net, exs):
    inf = [e for e in exs if e["pairs"]]
    top = sum(bool(e["opt"][int(np.argmax(net.score(e["X"])))]) for e in inf) if inf and inf[0]["opt"] is not None else None
    pa = pw = ta = tw = 0.0
    for e in inf:
        s = net.score(e["X"])
        for i, j, w in e["pairs"]:
            ta += 1; tw += w
            if s[i] > s[j]:
                pa += 1; pw += w
    return {"strict_states": len(inf), "top1_in_opt": top, "pairs": int(ta), "pair_correct": int(pa),
            "pair_weight": tw, "pair_weight_correct": pw}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/plans/w5_learn-data/diag.json")
    ap.add_argument("--no_episodes", action="store_true")
    a = ap.parse_args()
    puz = {p.id: p for p in load_puzzles("data/practice_puzzles.csv")}
    fit = json.load(open("docs/plans/w5_manifest.json"))["parents"]["dev_split"]["fit"]
    assert set(TRAIN + HELD) <= set(fit)
    states, menus, labels = load_all(puz)
    cnt = Counter()
    d0 = examples_from(states, menus, labels, TRAIN, cnt)
    held = examples_from(states, menus, labels, HELD, cnt)
    held_pairs = pair_examples(states, menus, labels, HELD)
    train_pairs = pair_examples(states, menus, labels, TRAIN)
    out = {"counts": {f"{k[0]}:{k[1]}": v for k, v in sorted(cnt.items())}, "d0": len(d0), "d0_strict": sum(1 for e in d0 if e["pairs"]),
           "held": len(held), "held_strict": sum(1 for e in held if e["pairs"]), "held_pair_states": len(held_pairs), "held_pairs": sum(len(e["pairs"]) for e in held_pairs), "train_pair_states": len(train_pairs),
           "pair_magnitudes_d0": L.weight_spread(d0)["hist"], "runs": []}
    starts = [s for sk, s in sorted(states.items(), key=lambda kv: (kv[1].parent, kv[1].step))
              if s.parent in TRAIN and 1 <= len(s.remaining) <= 6][::2]
    out["start_states"] = len(starts)
    gen = CachedGen(GroupGenerator())
    T = ProofTeacher()
    cfg = {"iters": 3, "queries_per_iter": 4, "traj_cap": 4, "steps_per_iter": 30, "batch": 8}
    nets = {}
    with A.LedgerRun("diag_arms", "w5_learn_diag.py arms", planned=300):
        for seed in (0, 1, 2):
            for arm, beta in ARMS:
                gt = GuardedTeacher(T, LAB_CAP_PER_RUN)
                coll = L.Collector(gen, lambda pid, gt=gt: gt, caps={"menu_max": 8})
                if arm == "offline":
                    net = L.Net(seed, 8)
                    ih = net.weights_hash()
                    for it in range(cfg["iters"]):
                        L.update(net, d0, np.random.default_rng([seed, it, 99]), cfg["steps_per_iter"], cfg["batch"], "multilabel", 0.02)
                    r = {"arm": arm, "beta": None, "seed": seed, "net": net, "init_hash": ih, "final_hash": net.weights_hash(),
                         "queries": 0, "examples": len(d0), "distinct_states": len({e["state_key"] for e in d0}),
                         "informative": sum(1 for e in d0 if not e["opt"].all()), "pairs": L.weight_spread(d0), "fail": {}}
                else:
                    r = A.run_arm(arm, beta, seed, [], gen, lambda pid, gt=gt: gt, cfg, coll=coll, starts=starts,
                                  base_data=d0, expert_fallback="baseline")
                nets[(arm, beta, seed)] = r["net"]
                new = [e for e in r.get("data", [])][len(d0):]
                row = {"arm": arm, "beta": r["beta"], "seed": seed, "init": r["init_hash"], "final": r["final_hash"],
                       "queries": r["queries"], "examples": r["examples"], "new_examples": len(new),
                       "new_distinct": len({e["state_key"] for e in new}), "new_informative": sum(1 for e in new if not e["opt"].all()),
                       "new_strict": sum(1 for e in new if e["pairs"]), "label_cpu": round(gt.spent, 2), "fail": r["fail"],
                       "fail_visited": dict(coll.fail), "agree_held_pairs": agreement(r["net"], held_pairs), "agree_train_pairs": agreement(r["net"], train_pairs)}
                out["runs"].append(row)
                print(arm, beta, seed, {k: row[k] for k in ("queries", "new_examples", "new_strict", "label_cpu")}, row["agree_held_pairs"], flush=True)
    out["init_agree_held_pairs"] = {s: agreement(L.Net(s, 8), held_pairs) for s in (0, 1, 2)}
    out["baseline_preferred_in_pairs"] = [sum(1 for i, j, w in e["pairs"] if i == e["base"]) for e in held_pairs]
    json.dump(out, open(a.out, "w"), indent=1, default=str)
    if a.no_episodes:
        return
    ep = {}
    t0 = time.process_time()
    with A.LedgerRun("diag_episodes", "w5_learn_diag.py episodes", planned=EPISODE_CAP):
        for pid in HELD:
            for name, net in [("init", L.Net(0, 8))] + [(f"{k[0]}{k[1]}", n) for k, n in nets.items() if k[2] == 0]:
                if time.process_time() - t0 > EPISODE_CAP:
                    ep[f"{pid}:{name}"] = {"skipped": "episode cap"}
                    continue
                st = L.Student(net, tag=name)
                try:
                    sts, recs = LP.run_episode(gen, st, W.root_state(puz[pid]), {"menu_max": 8}, episode=f"diag:{name}")
                    _, info = W.finish(puz[pid], sts[-1])
                    kinds = [next(p["kind"] for p in r["menu"] if p["plan_id"] == r["chosen"]) for r in recs]
                    ep[f"{pid}:{name}"] = {"decisions": len(recs), "nonbaseline": sum(k != "baseline" for k in kinds),
                                           "committed": len(sts[-1].prefix), "replayed_len": info["replayed_len"],
                                           "incumbent": INC[pid], "delta": info["replayed_len"] - INC[pid]}
                except Exception as e:
                    ep[f"{pid}:{name}"] = {"fail": "transition/generation:" + type(e).__name__ + str(e)[:80]}
                print(pid, name, ep[f"{pid}:{name}"], flush=True)
    out["episodes"] = ep
    json.dump(out, open(a.out, "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
