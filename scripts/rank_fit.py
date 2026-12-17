"""R6 driver: pairwise ranker fit/eval on schema-v1 rows.

  python scripts/rank_fit.py smoke
  python scripts/rank_fit.py pilot --rows <teacher_rows.jsonl> --teacher R3 --task plan --kind certified \
         [--scope fixed_lists] [--manifest /home/user/wt2/rank_manifest.json] [--ablate sharing pressure] \
         [--feature-names a b c ...] [--out docs/plans/rank_fit-data]

`pilot` fits the linear control (dagger.fit) and the frozen challenger (CatBoost PairLogit; ExpansionRanker if
catboost is missing) on the SAME train examples, evaluates both and the base policy on the val split, and appends a
record to <out>/results.jsonl (skips if the same config+rows hash is already recorded).  New files only; never
touches src/santa/dagger_weights.json.  Phase 1: do not run `pilot` on real labels until a teacher passes its gate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402

from santa import rank_fit as rf  # noqa: E402
from santa import rank_manifest as rm  # noqa: E402

DEFAULT_MANIFEST = "/home/user/wt2/rank_manifest.json"


def sha256(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def smoke(a) -> int:
    import random
    rng = random.Random(0)
    man = {"manifest_hash": "mh", "splits": {"pilot_train": ["t1", "t2", "t3"], "pilot_val": ["v1", "v2"]}}
    rows = []
    for p in ("t1", "t2", "t3", "v1", "v2"):
        for s in range(5):
            for k in range(4):
                phi = [rng.uniform(0, 4), rng.uniform(-1, 1)]
                v = float(round(2 * phi[0] + 1))
                rows.append(rm.make_row(manifest="mh", puzzle=p, split="val" if p[0] == "v" else "train", policy="p",
                                        iteration=0, state=f"{p}{s}", task="plan", action=f"a{k}", candidates="c",
                                        witness=None, features=phi, teacher="T", scope="fixed_lists",
                                        units="window_writes", lb=v, ub=v, status="optimal", continuation="c",
                                        cpu_s=0.0, seed=0, verified=True))
    rf.check_rows(rows, man)
    ex = rf.certified_queries(rows, "T", "plan")
    lin, ch = rf.LinearRanker().fit(ex), rf.make_challenger().fit(ex)
    val = rf.labelled_queries(rows, "T", "plan", split="val")
    out = {n: {k: v for k, v in rf.evaluate(val, s).items() if k != "per_puzzle"}
           for n, s in (("base", None), ("linear", lin.score), (ch.name, ch.score))}
    print(json.dumps({"pairs": ex.report["pairs"], "eval": out}, indent=1))
    ok = out["linear"]["regret"] < out["base"]["regret"] and out[ch.name]["regret"] < out["base"]["regret"]
    print("SMOKE", "OK" if ok else "FAIL")
    return 0 if ok else 1


def pilot(a) -> int:
    man = rf.load_manifest(a.manifest)
    rows = rm.read_rows(a.rows)
    rf.check_rows(rows, man)
    names = a.feature_names
    if names is None:
        from santa.dagger import FEAT
        nf = len(next(r["features"] for r in rows if isinstance(r.get("features"), list)))
        names = list(FEAT) if nf == len(FEAT) else [f"f{i}" for i in range(nf)]
    rows = rf.rows_with_names(rows, names)
    cfg = {"rows_sha": sha256(a.rows), "manifest": man["manifest_hash"], "teacher": a.teacher, "task": a.task,
           "kind": a.kind, "scope": a.scope, "ablate": sorted(a.ablate), "min_gap": a.min_gap,
           "linear": rf.LINEAR_PARAMS, "catboost": rf.CATBOOST_PARAMS, "beam": a.beam}
    key = hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:12]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    res = out / "results.jsonl"
    if res.exists() and any(json.loads(l).get("key") == key for l in res.read_text().splitlines() if l.strip()):
        print(f"already recorded: {key}")
        return 0
    build = rf.certified_queries if a.kind == "certified" else rf.empirical_queries
    kw = {"min_sep" if a.kind == "certified" else "min_gap": a.min_gap}
    ex = rf.with_names(build(rows, a.teacher, a.task, a.scope, "train", **kw), names)
    val = rf.labelled_queries(rows, a.teacher, a.task, a.scope, "val", a.kind)
    models, rec = {}, {"key": key, "config": cfg, "train_report": ex.report, "n_val_queries": len(val)}
    for m in (rf.LinearRanker(a.ablate), rf.make_challenger(a.ablate)):
        t0 = time.process_time()
        m.fit(ex)
        fit_cpu = time.process_time() - t0
        models[m.name] = m
        t0 = time.process_time()
        r = rf.evaluate(val, m.score, a.beam)
        rec[m.name] = {"fit_cpu_s": fit_cpu, "infer_cpu_s": time.process_time() - t0, "eval": r}
        if m.name == "linear":
            wp = out / f"weights_{key}.json"
            wp.write_text(json.dumps({"feature_names": names, "w": m.raw_weights().tolist(), "config": cfg}))
            rec["linear"]["weights_file"] = str(wp)
    rec["base"] = {"eval": rf.evaluate(val, None, a.beam)}
    ch = [k for k in models if k != "linear"][0]
    rec["paired_vs_linear"] = rf.paired_bootstrap(rec[ch]["eval"], rec["linear"]["eval"])
    rec["paired_linear_vs_base"] = rf.paired_bootstrap(rec["linear"]["eval"], rec["base"]["eval"])
    with open(res, "a") as fh:
        fh.write(json.dumps(rec) + "\n")
    print(json.dumps({k: v for k, v in rec.items() if k != "config"}, default=str)[:4000])
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="mode", required=True)
    sub.add_parser("smoke", help="deterministic synthetic end-to-end check (seconds)").set_defaults(fn=smoke)
    p = sub.add_parser("pilot", help="fit linear + challenger on train rows, evaluate on val (resumable/append)")
    p.add_argument("--rows", required=True)
    p.add_argument("--teacher", required=True)
    p.add_argument("--task", required=True, choices=rm.TASKS)
    p.add_argument("--kind", default="certified", choices=("certified", "empirical"))
    p.add_argument("--scope")
    p.add_argument("--manifest", default=DEFAULT_MANIFEST)
    p.add_argument("--ablate", nargs="*", default=[], help="drop feature groups: sharing pressure or substrings")
    p.add_argument("--feature-names", nargs="*")
    p.add_argument("--min-gap", type=float, default=0.0)
    p.add_argument("--beam", type=int, default=3)
    p.add_argument("--out", default=str(ROOT / "docs/plans/rank_fit-data"))
    p.set_defaults(fn=pilot)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
