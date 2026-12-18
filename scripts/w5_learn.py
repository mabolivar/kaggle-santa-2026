"""w5_learn CLI. Run via: taskset -c 3 env OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src python scripts/w5_learn.py ...
Subcommands: fixture (all arms on the tiny table teacher)."""
import argparse
import json

from santa import w5_learn as L
from santa import w5_learn_arms as A
from santa import w5_stubs as S


def cmd_fixture(a):
    assert A.verify_tiny(), "tiny release SHA256 mismatch"
    gen = S.StubGenerator()
    if a.domain == "tiny":
        idx, roots, split = A.load_tiny()
        fit, ev = A.tiny_parents(roots, split)
        teacher = A.TableTeacher(idx)
    else:
        fit, ev = A.synth_parents()
        teacher = A.BFSTeacher()
    tf = lambda pid: teacher
    out = {"fit_parents": len(fit), "eval_parents": len(ev), "arms": []}
    arms = [("static", 1.0), ("dagger", 1.0), ("dagger", 0.5), ("dagger", 0.0), ("pairwise", 1.0), ("pairwise", 0.5),
            ("pairwise", 0.0)]
    cfg = {"iters": a.iters, "queries_per_iter": a.q}
    with A.LedgerRun("fixture_arms", f"w5_learn.py fixture --iters {a.iters} --q {a.q} --domain {a.domain}", note="tiny table teacher"):
        evcoll = L.Collector(gen, tf)
        out["init_student"] = {s: A.summarise_eval(A.evaluate(evcoll, L.make_student(seed=s), ev)) for s in (0, 1, 2)}
        for arm, beta in arms:
            for seed in (0, 1, 2):
                r = A.run_arm(arm, beta, seed, fit, gen, tf, cfg)
                if arm == "pairwise" and not r["pairs"]["weighted_meaningful"]:
                    out.setdefault("pairwise_degenerate", []).append({"beta": beta, "seed": seed, **r["pairs"]})
                student = L.Student(r["net"], tag=f"{arm}{beta}s{seed}")
                evs = A.summarise_eval(A.evaluate(evcoll, student, ev))
                out["arms"].append({"arm": arm, "beta": r["beta"], "seed": seed, "init": r["init_hash"],
                                    "final": r["final_hash"], "queries": r["queries"], "examples": r["examples"],
                                    "distinct": r["distinct_states"], "informative": r["informative"],
                                    "pairs": {k: v for k, v in r["pairs"].items()}, "eval": evs, "fail": r["fail"]})
    json.dump(out, open(a.out, "w"), indent=1, default=str)
    print("wrote", a.out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    f = sp.add_parser("fixture")
    f.add_argument("--domain", default="tiny")
    f.add_argument("--iters", type=int, default=3)
    f.add_argument("--q", type=int, default=40)
    f.add_argument("--out", default=None)
    f.set_defaults(fn=cmd_fixture)
    a = ap.parse_args()
    a.out = a.out or f"docs/plans/w5_learn-data/fixture_arms_{a.domain}.json"
    a.fn(a)
