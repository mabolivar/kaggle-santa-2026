"""R1 baseline controls for the pairwise-ranking wave (opt-in research adapter; no core code changed).

* U7 controls (anchor / exact / extra-compute), the solve()-style pool-96 retry ("cond96") and the separate
  "both widths" control, all built from checked-in functions and verified with check_program.
* pi7 inference (explicit load_pol(name="pi7"), dagger.solve_vr) with an instrumented-vs-plain comparison.
* A minimal persistent DAgger collection (JSONL, no pickle, no scratch paths) and a pairwise logistic fit
  that writes weights to a NEW file (never to dagger_weights.json).
* Pure pair-loss helpers used by the tests (zero correction, pair/sign swap invariance, toy fit).
"""
from __future__ import annotations

import hashlib
import json
import random
import time

import numpy as np

from . import dagger
from .io import Program, Puzzle
from .pulse_sbalt import construct_alt, program_of
from .split_beam import construct
from .verify import check_program

WINDOW = 3
EXTRA_LIST = [dict(K=96), dict(K=112), dict(K=144), dict(K=128, seed=1), dict(K=128, seed=2),
              dict(K=128, seed=3)]                     # same order as U7's control-extra


def psha(prog: Program) -> str:
    return hashlib.sha256(json.dumps([list(i) for i in prog], separators=(",", ":")).encode()).hexdigest()


def file_sha(path) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


# ------------------------------------------------------------------------------------------ U7 controls
def build_pool(puzzle: Puzzle, arm: str, K: int = 128, seed: int | None = None):
    """arm 'anchor' = split_beam.construct (== construct_alt nalt=1); 'exact' = construct_alt nalt=8 exact."""
    if arm == "anchor":
        return construct(puzzle, K, seed=seed)
    if arm == "exact":
        return construct_alt(puzzle, K, nalt=8, mode="exact", window=WINDOW)
    raise ValueError(arm)


def run_control(puzzle: Puzzle, arm: str, K: int = 128, seed: int | None = None) -> dict:
    """One construction + squeeze + check_program. CPU = process time, split build / squeeze+verify."""
    c0 = time.process_time()
    try:
        pool = build_pool(puzzle, arm, K, seed)
        c1 = time.process_time()
        prog, info = program_of(puzzle, pool)
        c2 = time.process_time()
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "err": repr(e)[:200], "cpu_build": None, "cpu_squeeze": None, "cpu": time.process_time() - c0}
    r = {"ok": prog is not None, "virtual": len(pool.defs), "exact_fit": info.get("exact_fit"),
         "cpu_build": c1 - c0, "cpu_squeeze": c2 - c1, "cpu": c2 - c0}
    if prog is not None:
        r.update(physical=len(prog), prog=[list(i) for i in prog], sha=psha(prog))
    else:
        r["err"] = "squeeze failed"
    return r


def replay_ok(puzzle: Puzzle, prog) -> bool:
    try:
        check_program(puzzle, [tuple(i) for i in prog])
        return True
    except Exception:  # noqa: BLE001
        return False


def combine(rows: list[dict], rule: str) -> dict | None:
    """rows: run rows of one (puzzle, arm) with keys K, seed (None), ok, physical, cpu, exact_fit.
    rule: 'k128' | 'cond96' | 'both' | 'extra'. Returns the entering program's summary, charging every run used."""
    base = next((r for r in rows if r["K"] == 128 and r.get("seed") is None), None)
    if base is None:
        return None
    used = [base]
    if rule == "cond96" and base.get("exact_fit") is not True:
        used += [r for r in rows if r["K"] == 96 and r.get("seed") is None]
    elif rule == "both":
        used += [r for r in rows if r["K"] == 96 and r.get("seed") is None]
    elif rule == "extra":
        used += [r for r in rows if not (r["K"] == 128 and r.get("seed") is None)
                 and (r.get("_extra") or (r["K"] == 96 and r.get("seed") is None))]
    ok = [r for r in used if r.get("ok")]
    if not ok:
        return None
    best = min(ok, key=lambda r: (r["physical"], used.index(r)))
    return dict(physical=best["physical"], virtual=best["virtual"], exact_fit=best.get("exact_fit"), sha=best["sha"],
                K_path=[(r["K"], r.get("seed")) for r in used], K_used=(best["K"], best.get("seed")),
                cpu=sum(r["cpu"] for r in used), cpu_build=sum(r["cpu_build"] or 0 for r in used),
                cpu_squeeze=sum(r["cpu_squeeze"] or 0 for r in used), n_runs=len(used))


# ------------------------------------------------------------------------------------------ pi7
PI7_SETTINGS = dict(name="pi7", widths=(128, 96), policy_fn="dagger.solve_vr",
                    note="alpha, M, gate, mu are read from the weights entry; report/dagger.md selects alpha=1.5")


def load_pi7(path: str | None = None) -> dict:
    pol = dagger.load_pol(name="pi7") if path is None else dagger.load_pol(path, name="pi7")
    return pol


def run_pi7(puzzle: Puzzle, pol: dict, trace: dict | None = None) -> dict:
    c0 = time.process_time()
    prog = dagger.solve_vr(puzzle, pol, widths=(128, 96), trace=trace)
    cpu = time.process_time() - c0
    check_program(puzzle, prog)
    return dict(ok=True, physical=len(prog), cpu=cpu, sha=psha(prog), prog=[list(i) for i in prog])


# ------------------------------------------------------------------------------------------ pair loss
def pair_loss(X, b, sign, wt, w, lam: float = 1.0, T: float = 1.0) -> float:
    """sum wt * log(1 + exp(-sign * (b + X.w) / T)) + lam |w|^2, wt normalised to mean 1 like dagger.fit.
    sign=+1: the pair 'score(i) < score(j)' with X = phi_j - phi_i, b = base_j - base_i (dagger.fit's convention).
    Swapping a labeled pair and its sign (X, b, sign) -> (-X, -b, -sign) leaves the loss unchanged."""
    X, b, s, wt, w = (np.asarray(a, float) for a in (X, b, sign, wt, w))
    wt = wt / wt.sum() * len(wt)
    m = s * (b + X @ w) / T
    return float((wt * np.logaddexp(0, -m)).sum() + lam * w @ w)


def order_scores(base, X, w, alpha: float = 1.0):
    """base + alpha * X.w, ranked ascending (stable). alpha*w = 0 returns the base order."""
    sc = np.asarray(base, float) + alpha * (np.asarray(X, float) @ np.asarray(w, float))
    return sorted(range(len(sc)), key=lambda i: (sc[i], i))


# ------------------------------------------------------------------------------------------ collection
MST = 12


def collect_puzzle(puzzle: Puzzle, pol: dict | None, rnd: int = 0, nroot: int = 6, nrand: int = 6, kmax: int = 6,
                   kx: int = 2, H: int = 4) -> tuple[list[dict], dict]:
    """Minimal persistent B-state collection for one puzzle, from checked-in functions (mirrors the historical
    collect2.py logic, with JSON-serialisable records). Deterministic: rng seeded by (round, puzzle id).
    Returns (records, summary). Skips puzzles whose winning run was not an exact fit (as collect2 did)."""
    rng = random.Random(f"{rnd}:{puzzle.id}")
    tr: dict = {}
    c0 = time.process_time()
    prog = dagger.solve_vr(puzzle, pol, trace=tr)
    check_program(puzzle, prog)
    summ = dict(puzzle=puzzle.id, length=len(prog), exact=bool(tr.get("exact")))
    if not tr.get("exact") or not tr["rec"]:
        summ["skipped"] = "not exact fit"
        return [], summ
    limit = tr["vp"].value_limit
    kc = dagger.fit_ctg(tr)
    roots = [(r, n) for r, R in enumerate(tr["rec"]) for n, _ in R["decs"] if n == R["t"]]
    other = [(r, n) for r, R in enumerate(tr["rec"]) for n, _ in R["decs"] if n != R["t"]]
    sel = [(d, 1) for d in rng.sample(roots, min(nroot, len(roots)))] + \
          [(d, 0) for d in rng.sample(other, min(nrand, len(other)))]
    recs = []
    for (r, n), isroot in sel:
        R = tr["rec"][r]
        Sl = sorted(R["snap"][1])
        rem = R["snap"][4]
        pl = dagger.decision_planner(Sl, rem, limit)
        base = pl.gen(n)[:MST]
        d = dict(pid=puzzle.id, fam=puzzle.family, rnd=rnd, r=r, n=n, root=isroot,
                 base=[c[0] for c in base], X=[pl.phi(n, c) for c in base],
                 keys=[list(dagger.cand_key(c)) for c in base], logbase=pl.logbase)
        ch = [c for nn, c in R["decs"] if nn == n][0]
        d["chosen_key"] = [ch[0], ch[1], ch[2]]
        extra: list = []
        if kx:
            _, _, rank = dagger.lookahead(tr, r, n, pol, kmax=0, H=0, kc=kc)
            inv = sorted((j, i) for i, j in rank.items() if i < MST)
            cand = [i for j, i in inv if kmax <= j < (pol or {}).get("M", 10)]
            extra = rng.sample(cand, min(kx, len(cand)))
        _, Q, rank = dagger.lookahead(tr, r, n, pol, idx=extra, kmax=kmax, H=H, kc=kc)
        d["Q"] = {str(i): q for i, q in Q.items() if i < MST}
        d["rank"] = {str(i): j for i, j in rank.items()}
        recs.append(d)
    summ["states"] = len(recs)
    summ["cpu"] = time.process_time() - c0
    return recs, summ


def pairs_from_records(recs: list[dict], cap: float = 3.0):
    """Pairwise training data exactly as the historical train.py (B labels): want score(i) < score(j) when
    Q[i] < Q[j]; weight min(gap, cap) / #labelled candidates."""
    X, b, w = [], [], []
    for d in recs:
        Xd, base = np.array(d["X"]), d["base"]
        Q = {int(k): v for k, v in d.get("Q", {}).items()}
        ks = sorted(Q)
        for i in ks:
            for j in ks:
                if Q[i] < Q[j] - 1e-9:
                    X.append(Xd[j] - Xd[i])
                    b.append(base[j] - base[i])
                    w.append(min(Q[j] - Q[i], cap) / len(ks))
    return X, b, w


def fit_records(recs: list[dict], lam: float = 1.0) -> list[float]:
    X, b, w = pairs_from_records(recs)
    if not X:
        raise ValueError("no labelled pairs")
    return dagger.fit(X, b, w, lam=lam)


def write_weights(path: str, name: str, w, lam: float, n: int, alpha: float = 1.0) -> None:
    """New weights file only. Refuses to touch the packaged dagger_weights.json."""
    import os
    if os.path.abspath(path) == os.path.abspath(dagger.WEIGHTS_PATH):
        raise ValueError("refusing to write the packaged dagger_weights.json")
    d = {name: dict(w=list(w), alpha=alpha, M=10, gate=0.0, mu=0.0, lam=lam, wA=0.0, n=n)}
    with open(path, "w") as fh:
        json.dump(d, fh, indent=1)
