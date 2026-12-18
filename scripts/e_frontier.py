"""Lane E (santa-pr1-frontier-dagger-v1): frontier of physical optimality with exact Pulse, E300 sample.

Owner directive 7838862482 section E, amended by 7838876145 and 7838909230 (E300): cohort W = every eligible
practice whole puzzle; cohort R = nonterminal residual states along the replayed builder trajectories of those
parents, up to 300 instances in total. Common 120 CPU-s tier (checkpoints 5/30/120), 24 preselected nontrivial
instances continue to 600 CPU-s in the same process. Search cap 47,520 CPU-s.

Subcommands
  eligible    freeze eligible practice IDs and exclusions -> docs/plans/frontier/E_eligible.json
  incumbents  replay the builder incumbent (split_beam.construct K=128 -> schedule_squeeze -> check_program)
  freeze      build the 300 instances, split, extension subset and queue -> E_manifest.json, E_split.json
  one         one instance, one process, one continuous search (pulse_scale.run_one, unchanged oracle)
  worker      claim queue entries with O_EXCL per-instance locks, run `one` as a child, ledger, certify, stream

Only data/practice_puzzles.csv is read.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

FR = ROOT / "docs/plans/frontier"
PRACTICE = ROOT / "data/practice_puzzles.csv"
LOCKS = Path("/home/user/wt3/queue/locks/santa-pr1-frontier-dagger-v1/ids")
LEDGER = FR / "E_ledger.jsonl"
CERTS = FR / "E_certified.jsonl"
RESULTS = FR / "E_results.jsonl"
P_DONE = ["practice_0075", "practice_0158", "practice_0111", "practice_0094", "practice_0046", "practice_0059",
          "practice_0007", "practice_0060", "practice_0012"]
DEBUG = {"practice_0038": "debug parent (J/S smoke tests, w5 pilot plumbing; w5r21 spec excludes 0058/0106/0038 'for debug only')",
         "practice_0058": "debug parent (U4 debug, w5 milestone parent; w5r21 spec debug exclusion)",
         "practice_0106": "debug parent (U4 debug, w5 pilot parent; w5r21 spec debug exclusion)"}
SEALED = {x: ("sealed internal check (w5 fit 16 per owner 7826263740: 9 development + 3 debug + 4 sealed internal "
              "checks; rule in docs/plans/r22_specs/w5r21-spec@5ea2a4b.md, IDs in docs/plans/w5r22_results.md on "
              "frontier/d-dagger)") for x in ("practice_0120", "practice_0052", "practice_0048", "practice_0028")}
BANDS = [(0, 0), (1, 2), (3, 4), (5, 6), (7, 9), (10, 12), (13, 10**9)]
SPLIT_SALT = "E-split-v1|"
SEED = 20261218
TOTAL = 300
N_EXT = 24
BASE_CAP = 120.0
EXT_CAP = 600.0
SEARCH_CAP_TOTAL = 47520.0
ADMIT_UNTIL = dt.datetime(2026, 12, 18, 15, 40, tzinfo=dt.timezone.utc)
HARD_STOP = dt.datetime(2026, 12, 18, 16, 0, tzinfo=dt.timezone.utc)
EXT_FINISH_BY = dt.datetime(2026, 12, 18, 15, 48, tzinfo=dt.timezone.utc)


def band_of(gap: int) -> str:
    for lo, hi in BANDS:
        if lo <= gap <= hi:
            return f"{lo}" if lo == hi else (f"{lo}-{hi}" if hi < 10**9 else f"{lo}+")
    raise ValueError(gap)


BAND_NAMES = [band_of(lo) for lo, _ in BANDS]


def replay_sha(prog) -> str:
    return hashlib.sha256(json.dumps([list(i) for i in prog], separators=(",", ":")).encode()).hexdigest()


def file_sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def puzzle_hash(p) -> str:
    return hashlib.sha256(json.dumps(dict(id=p.id, starts=list(p.starting_values), targets=list(p.targets),
                                          limit=p.value_limit, registers=p.registers),
                                     separators=(",", ":")).encode()).hexdigest()


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def append_line(path: Path, obj) -> None:
    """One JSON line per single write() on an O_APPEND fd: atomic for concurrent appenders."""
    data = (json.dumps(obj, separators=(",", ":")) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        os.write(fd, data)
        os.fsync(fd)
    finally:
        os.close(fd)


def ledger(label, cpu_s, **kw):
    append_line(LEDGER, dict(label=label, cpu_s=round(float(cpu_s), 3), utc=now_utc().isoformat(timespec="seconds"),
                             **kw))


def mem_available() -> int:
    for line in open("/proc/meminfo"):
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) * 1024
    return 0


def load(ids):
    from santa.io import load_puzzles
    want = set(ids)
    P = {p.id: p for p in load_puzzles(PRACTICE) if p.id in want}
    assert want == P.keys(), sorted(want - P.keys())
    return P


# ----------------------------------------------------------------------------------------------- residuals
def replay_regs(p, prog):
    """Register vector after each prefix (index t = after t instructions) and produced-target sets."""
    regs = [None] * p.registers
    for k, v in enumerate(p.starting_values):
        regs[k] = v
    T = set(p.targets)
    rem = T - set(p.starting_values)
    states = [(tuple(regs), frozenset(rem))]
    for op, i, j, d in prog:
        a, b = regs[i], regs[j]
        v = a + b if op == "+" else a - b if op == "-" else a * b if op == "*" else a // b
        regs[d] = v
        rem.discard(v)
        states.append((tuple(regs), frozenset(rem)))
    return states


def residual_puzzle(p, regs, rem, t):
    """Synthetic puzzle for the residual after t instructions, plus the register bijection.
    Synthetic register k <- k-th occupied actual register (in register order), then the empty actual registers.
    The live register contents are reproduced exactly (duplicates included), so a program on the synthetic
    puzzle maps one-to-one onto the actual registers."""
    from santa.io import Puzzle
    occ = [r for r, v in enumerate(regs) if v is not None]
    emp = [r for r, v in enumerate(regs) if v is None]
    s2a = occ + emp
    q = Puzzle(id=f"{p.id}@{t}", starting_values=tuple(regs[r] for r in occ),
               targets=tuple(sorted(rem)), value_limit=p.value_limit, registers=p.registers,
               family=p.family, design_tier=p.design_tier)
    return q, s2a


def to_synth(prog, s2a):
    a2s = {a: s for s, a in enumerate(s2a)}
    return [(op, a2s[i], a2s[j], a2s[d]) for op, i, j, d in prog]


def to_actual(prog, s2a):
    return [(op, s2a[i], s2a[j], s2a[d]) for op, i, j, d in prog]


def instance(inst_id, el=None):
    """(original puzzle, search puzzle, incumbent program on the search puzzle, prefix, s2a or None)."""
    inc_id, _, t = inst_id.partition("@")
    inc = json.load(open(FR / "E_inc" / f"{inc_id}.json"))
    p = load([inc_id])[inc_id]
    prog = [tuple(i) for i in inc["program"]]
    if not t:
        return p, p, prog, [], None
    t = int(t)
    regs, rem = replay_regs(p, prog)[t]
    q, s2a = residual_puzzle(p, regs, rem, t)
    return p, q, to_synth(prog[t:], s2a), prog[:t], s2a


# ----------------------------------------------------------------------------------------------- eligible
def find_key(d, key):
    if isinstance(d, dict):
        for k, v in d.items():
            if k == key:
                return v
            x = find_key(v, key)
            if x is not None:
                return x
    return None


def cmd_eligible(a):
    rows = list(csv.DictReader(open(PRACTICE)))
    rk = json.load(open(ROOT / "docs/plans/rank_manifest.json"))["splits"]
    train_pool, val_pool = rk["train_pool"], set(rk["val_pool"])
    pvo = set(find_key(json.load(open(ROOT / "docs/plans/w4_manifest.json")), "practice_val_once"))
    assert pvo <= val_pool
    tiny_rows = [(i, r["id"]) for i, r in enumerate(rows) if r["family"] == "tiny"]
    tiny_train = [pid for i, pid in tiny_rows if i % 4 != 0]
    tiny_val = [pid for i, pid in tiny_rows if i % 4 == 0]
    nontiny = [r["id"] for r in rows if r["family"] != "tiny"]
    assert set(train_pool) | val_pool == set(nontiny) and not set(train_pool) & val_pool
    assert all(x in train_pool for x in P_DONE)
    assert all(x in train_pool for x in list(DEBUG) + list(SEALED))
    nt_elig = [x for x in train_pool if x not in P_DONE and x not in DEBUG and x not in SEALED]
    fam = {r["id"]: r["family"] for r in rows}
    tier = {r["id"]: r["design_tier"] for r in rows}
    out = dict(
        source="data/practice_puzzles.csv sha256 " + file_sha(PRACTICE),
        rule=("tiny: practice family=='tiny' rows with original 0-based row index % 4 != 0 (the original DAgger "
              "training rule); non-tiny: rank_manifest splits.train_pool (row index % 4 != 0); excluded: val_pool "
              "(48, contains practice_val_once 12), tiny rows with index % 4 == 0, the nine completed lane-P "
              "parents (listed, not recomputed), the 3 debug parents and the 4 sealed internal checks. Scored/sealed/reserved/fresh IDs are not in the practice file "
              "and are never opened."),
        tiny_eligible=tiny_train, nontiny_eligible=nt_elig,
        excluded=dict(tiny_validation_index=tiny_val, nontiny_val_pool=sorted(val_pool),
                      practice_val_once_subset=sorted(pvo), p_completed_not_recomputed=P_DONE,
                      debug=DEBUG, sealed_internal_checks=SEALED,
                      other_sealed=("w5_manifest sealed list: practice_val_once (inside val_pool, excluded), scored, "
                                    "v19b, reserved, exposed-40 and fresh IDs (none are practice rows; never opened)")),
        counts=dict(practice_total=len(rows), tiny_total=len(tiny_rows), tiny_eligible=len(tiny_train),
                    tiny_excluded_val=len(tiny_val), nontiny_total=len(nontiny), nontiny_train_pool=len(train_pool),
                    nontiny_val_pool_excluded=len(val_pool), p_completed_excluded=len(P_DONE),
                    debug_excluded=len(DEBUG), sealed_internal_checks_excluded=len(SEALED),
                    nontiny_eligible=len(nt_elig), eligible=len(tiny_train) + len(nt_elig)),
        family={x: fam[x] for x in tiny_train + nt_elig}, design_tier={x: tier[x] for x in tiny_train + nt_elig},
        prior_optima=("no verified physical optimum exists for these practice parents in the repository; the "
                      "historical 16 certified optima (pulse-progress Milestone 6/7b) are scored IDs, context only"),
        exposure=("all practice IDs were previously exposed in development (DAgger pi4..pi7 training, rank/w4/w5 "
                  "pilots); acceptable for development, disclosed"))
    with open(FR / "E_eligible.json", "x") as f:
        json.dump(out, f, indent=1)
        f.write("\n")
    print(json.dumps(out["counts"]))


# ----------------------------------------------------------------------------------------------- incumbents
def cmd_incumbents(a):
    from santa.pulse_types import Query
    from pulse_scale import build_incumbent
    el = json.load(open(FR / "E_eligible.json"))
    ids = el["tiny_eligible"] + el["nontiny_eligible"]
    k, m = map(int, a.shard.split("/"))
    ids = [x for i, x in enumerate(ids) if i % m == k]
    P = load(ids)
    c_start = time.process_time()
    for pid in ids:
        out = FR / "E_inc" / f"{pid}.json"
        if out.exists():
            continue
        p = P[pid]
        c0 = time.process_time()
        prog, U = build_incumbent(p)
        T = frozenset(p.targets)
        n = Query(frozenset(p.starting_values), T, T, p.value_limit).n_writes
        rec = dict(id=pid, U=U, n=n, gap=U - n, maxbits=max(int(t).bit_length() for t in p.targets),
                   family=el["family"][pid], replay_sha=replay_sha(prog), puzzle_hash=puzzle_hash(p),
                   cpu_s=round(time.process_time() - c0, 3), program=[list(i) for i in prog])
        with open(out, "x") as f:
            json.dump(rec, f, separators=(",", ":"))
            f.write("\n")
        print(pid, U, n, U - n, rec["cpu_s"], flush=True)
    ledger(f"incumbents:{a.shard}", time.process_time() - c_start, phase="prep_incumbents")


# ----------------------------------------------------------------------------------------------- freeze
def stable(x: str) -> str:
    return hashlib.sha256((SPLIT_SALT + x).encode()).hexdigest()


def cmd_freeze(a):
    c_start = time.process_time()
    el = json.load(open(FR / "E_eligible.json"))
    parents = el["tiny_eligible"] + el["nontiny_eligible"]
    tier = {x: "tiny" for x in el["tiny_eligible"]} | {x: "nontiny" for x in el["nontiny_eligible"]}
    P = load(parents)
    inst, seen, cands = {}, {}, []
    for pid in parents:
        inc = json.load(open(FR / "E_inc" / f"{pid}.json"))
        p = P[pid]
        prog = [tuple(i) for i in inc["program"]]
        assert replay_sha(prog) == inc["replay_sha"] and puzzle_hash(p) == inc["puzzle_hash"]
        states = replay_regs(p, prog)
        U = inc["U"]
        seen[(states[0][0], states[0][1], p.value_limit, p.registers)] = pid
        inst[pid] = dict(id=pid, cohort="W", parent=pid, t=0, tier=tier[pid], family=inc["family"], U=U,
                         n=inc["n"], gap=U - inc["n"], band=band_of(U - inc["n"]), maxbits=inc["maxbits"])
        for t in range(1, U):
            regs, rem = states[t]
            if not rem:
                break                    # terminal: nothing outstanding
            key = (regs, rem, p.value_limit, p.registers)
            if key in seen:
                continue
            seen[key] = f"{pid}@{t}"
            Ur, nr = U - t, len(rem)
            cands.append(dict(id=f"{pid}@{t}", cohort="R", parent=pid, t=t, tier=tier[pid], family=inc["family"],
                              U=Ur, n=nr, gap=Ur - nr, band=band_of(Ur - nr),
                              maxbits=max(int(v).bit_length() for v in rem)))
    nR = TOTAL - len(inst)
    rng = random.Random(SEED)
    by_band = {b: [c for c in cands if c["band"] == b] for b in BAND_NAMES}
    populated = [b for b in BAND_NAMES if by_band[b]]
    quota = {b: 0 for b in populated}
    if "0" in quota:
        quota["0"] = min(3, len(by_band["0"]))
    left = nR - sum(quota.values())
    nontriv = [b for b in populated if b != "0"]
    while left > 0:
        moved = False
        for b in nontriv:
            if left > 0 and quota[b] < len(by_band[b]):
                quota[b] += 1
                left -= 1
                moved = True
        if not moved:
            break
    if left > 0 and "0" in quota:
        extra = min(left, len(by_band["0"]) - quota["0"])
        quota["0"] += extra
        left -= extra
    shortfall = max(left, 0)
    prank = {x: i for i, x in enumerate(rng.sample(parents, len(parents)))}
    count = {x: 0 for x in parents}
    chosen = []
    pools = {b: {} for b in populated}
    for b in populated:
        for c in by_band[b]:
            pools[b].setdefault(c["parent"], []).append(c)
        for v in pools[b].values():
            rng.shuffle(v)
    # bands visited round-robin one pick at a time; each pick takes the least-used parent overall
    need = dict(quota)
    while any(need.values()):
        for b in populated:
            if need[b] <= 0:
                continue
            avail = [x for x, v in pools[b].items() if v]
            x = min(avail, key=lambda x: (count[x], prank[x]))
            chosen.append(pools[b][x].pop())
            count[x] += 1
            need[b] -= 1
    for c in chosen:
        inst[c["id"]] = c
    split_parent = {}
    for t in ("tiny", "nontiny"):
        for b in BAND_NAMES:
            ids = sorted((x for x in parents if tier[x] == t and inst[x]["band"] == b), key=stable)
            for i, x in enumerate(ids):
                split_parent[x] = "eval" if i % 5 == 0 else "train"
    for v in inst.values():
        v["split"] = split_parent[v["parent"]]
    # extension subset: up to 4 per nontrivial band, alternating cohorts W/R in seeded order, refilled round-robin
    ext_pool = {}
    for b in BAND_NAMES[1:]:
        ext_pool[b] = {}
        for co in ("W", "R"):
            lst = sorted((v["id"] for v in inst.values() if v["band"] == b and v["cohort"] == co))
            rng.shuffle(lst)
            ext_pool[b][co] = lst
    ext = []
    per = {b: 0 for b in ext_pool}
    for limit in (4, 10**9):
        progress = True
        while len(ext) < N_EXT and progress:
            progress = False
            for b in ext_pool:
                if len(ext) >= N_EXT or per[b] >= limit:
                    continue
                order = ("W", "R") if per[b] % 2 == 0 else ("R", "W")
                for co in order:
                    if ext_pool[b][co]:
                        ext.append(ext_pool[b][co].pop())
                        per[b] += 1
                        progress = True
                        break
    for v in inst.values():
        v["extension"] = v["id"] in ext
        v["cap"] = EXT_CAP if v["extension"] else BASE_CAP
    queue = sorted(inst.values(), key=lambda v: (v["gap"], v["n"], v["maxbits"], v["cohort"] != "W", v["id"]))

    def cnt(f):
        return {b: sum(1 for v in inst.values() if f(v) and v["band"] == b) for b in BAND_NAMES}
    man = dict(
        lane="E", dispatch_key="santa-pr1-frontier-dagger-v1",
        directive=dict(base="owner comment 7838862482 section E", amendments=["7838876145", "7838909230 (E300)"],
                       copy_sha256=file_sha("/home/user/wt3/w5i/docs/plans/wave6/owner-comment-7838862482.md")),
        base_commit="131c50b (night/pulse-whole)", branch="frontier/e-pulse-tiers",
        frozen_utc=now_utc().isoformat(timespec="seconds"), frozen_before_outcomes=True,
        runner=("scripts/e_frontier.py worker -> one -> scripts/pulse_scale.run_one (unchanged exact relaxed oracle "
                "santa.helper_pulse._Search; kmax = U-n-1; trivial U == n closes immediately)"),
        tests="tests/test_e_frontier.py",
        eligible="docs/plans/frontier/E_eligible.json", split="docs/plans/frontier/E_split.json",
        incumbents="docs/plans/frontier/E_inc/<id>.json (split_beam.construct K=128 -> schedule_squeeze -> check_program)",
        cohorts=dict(
            W=dict(rule="every eligible practice whole puzzle (E_eligible.json)",
                   size=sum(v["cohort"] == "W" for v in inst.values()), parents=len(parents),
                   bands=cnt(lambda v: v["cohort"] == "W"),
                   bands_tiny=cnt(lambda v: v["cohort"] == "W" and v["tier"] == "tiny"),
                   bands_nontiny=cnt(lambda v: v["cohort"] == "W" and v["tier"] == "nontiny")),
            R=dict(rule=("nonterminal residual states (after t >= 1 instructions of the replayed builder incumbent, "
                         "outstanding goals nonempty) of the W parents; prefix immutable; U = remaining replayed "
                         "suffix length; n = unseen targets (all absent from live registers); Pulse starts from the "
                         "live values only; dedup by (register vector, outstanding goals, limit, register count), "
                         "whole-puzzle start states excluded; seed 20261218; quota: band 0 at most 3, the rest "
                         "evenly over populated nontrivial bands (spill when a band runs out); bands visited "
                         "round-robin, each pick takes the parent with the fewest picks so far (ties by seeded "
                         "parent permutation) and a seeded random t of that parent within the band"),
                   size=len(chosen), parents=len({c["parent"] for c in chosen}),
                   candidates=len(cands), candidates_by_band={b: len(by_band[b]) for b in BAND_NAMES},
                   bands=cnt(lambda v: v["cohort"] == "R"), shortfall=shortfall,
                   max_per_parent=max(count.values()))),
        total=len(inst),
        tiers=dict(base_cap_cpu_s=BASE_CAP, checkpoints=[5, 30, 120], extension_cap_cpu_s=EXT_CAP,
                   extension_checkpoints=[5, 30, 120, 600],
                   extension_rule=("24 nontrivial instances: up to 4 per nontrivial band (1-2 .. 13+), alternating "
                                   "cohorts W/R in seeded order (seed 20261218), refilled round-robin from bands that "
                                   "still have instances; they continue to 600 CPU-s in the same process. At claim "
                                   "time an extension is downgraded to 120 (logged ext_skipped) if search CPU used + "
                                   "in-flight caps + 600 + 120 x other unclaimed > 47,520, or if 600 + 120 x other "
                                   "unclaimed exceeds 4 x seconds left before 15:40, or if it would end after "
                                   "15:48 UTC"),
                   extension_ids=ext, search_cap_total_cpu_s=SEARCH_CAP_TOTAL),
        schedule=dict(admit_until_utc=ADMIT_UNTIL.isoformat(), hard_stop_utc=HARD_STOP.isoformat(),
                      workers=("cores 0-3, one pinned worker each (taskset), single thread, PYTHONHASHSEED=0, "
                               "prlimit --as 2.5 GiB per search process, RSS guard 2.2 GiB, new starts pause while "
                               "MemAvailable < 4 GiB"),
                      claims=("dynamic: each worker takes the first queue entry whose lock ids/E_<instance>.lock "
                              "('@' written as '_at_') it can create with O_EXCL; queue ascending difficulty "
                              "(U-n, n, max target bits, W before R, id)")),
        certification=("physical optimum = legal replay (check_program on the ORIGINAL puzzle; residuals: immutable "
                       "prefix + suffix mapped to the actual registers) with U == L, and the admissible relaxed "
                       "lower bound (exact Pulse, unlimited registers) excluding every shorter length; relaxed "
                       "witness without matching physical schedule = unresolved; timeout = unknown; a residual proof "
                       "is never a whole-puzzle proof"),
        queue=[dict(id=v["id"], cap=v["cap"]) for v in queue],
        instances={v["id"]: v for v in queue})
    with open(FR / "E_manifest.json", "x") as f:
        json.dump(man, f, indent=1)
        f.write("\n")
    sp = dict(rule=("whole parent IDs; stratum = (tier tiny/nontiny, band of the whole-puzzle U-n); within a "
                    f"stratum sort by sha256('{SPLIT_SALT}'+id) hex; positions 0,5,10,... -> eval, others -> train; "
                    "every residual instance and every descendant state inherits its parent's split"),
              train=sorted(x for x, s in split_parent.items() if s == "train"),
              eval=sorted(x for x, s in split_parent.items() if s == "eval"),
              instances={v["id"]: v["split"] for v in queue}, p_completed_not_in_E=P_DONE)
    with open(FR / "E_split.json", "x") as f:
        json.dump(sp, f, indent=1)
        f.write("\n")
    ledger("freeze", time.process_time() - c_start, phase="prep_freeze")
    print(json.dumps(dict(total=man["total"], W=man["cohorts"]["W"]["size"], R=man["cohorts"]["R"]["size"],
                          R_parents=man["cohorts"]["R"]["parents"], R_cands=len(cands), shortfall=shortfall,
                          maxpp=man["cohorts"]["R"]["max_per_parent"],
                          Wt=man["cohorts"]["W"]["bands_tiny"], Wn=man["cohorts"]["W"]["bands_nontiny"],
                          Rb=man["cohorts"]["R"]["bands"], Rcand=man["cohorts"]["R"]["candidates_by_band"], ext=ext,
                          ext_bands=[inst[e]["band"] + inst[e]["cohort"] for e in ext],
                          eval=len(sp["eval"]), train=len(sp["train"]))))


# ----------------------------------------------------------------------------------------------- one
def cmd_one(a):
    import pulse_scale as ps
    p, q, prog, prefix, s2a = instance(a.id)
    ps.RSS_CAP = int(a.rss_gib * (1 << 30))
    cps = tuple(c for c in (5.0, 30.0, 120.0, 300.0, 600.0) if c <= a.cpu_cap)
    t0 = now_utc().isoformat(timespec="seconds")
    captured = {}
    _orig_sched = ps.schedule_witness

    def _capture(pz, recipes):
        res = _orig_sched(pz, recipes)
        captured["recipes"] = [list(r) if isinstance(r, (tuple, list)) else
                               [r.op, r.left, r.right, r.result] for r in recipes]
        captured["sched"] = res
        return res
    ps.schedule_witness = _capture
    rows, final, wits = ps.run_one(q, prog, replay_sha(prog), cpu_cap=a.cpu_cap, checkpoints=cps,
                                   rss_cap=ps.RSS_CAP)
    full_inc = prefix + (to_actual(prog, s2a) if s2a else prog)
    final.update(attempt=a.attempt, instance=a.id, start_utc=t0, cpu_cap=a.cpu_cap, puzzle_hash=puzzle_hash(p),
                 search_puzzle_hash=puzzle_hash(q), incumbent_replay_sha=replay_sha(full_inc),
                 prefix_len=len(prefix))
    if wits:
        best = min(wits, key=lambda x: (wits[x]["len"], x))
        suf = [tuple(i) for i in wits[best]["program"]]
        final["new_program_full"] = [list(i) for i in prefix + (to_actual(suf, s2a) if s2a else suf)]
        final["new_alloc"] = best
    final["process_cpu_s"] = round(time.process_time(), 3)
    witnesses = []
    for name, v in (captured.get("sched") or {}).items():
        w = dict(alloc=name, ok=v.get("ok"), error=v.get("error"), len=v.get("len"))
        if v.get("ok"):
            suf = [tuple(i) for i in v["program"]]
            w["suffix_actual"] = [list(i) for i in (to_actual(suf, s2a) if s2a else suf)]
        witnesses.append(w)
    with open(a.out, "x") as f:
        for r in sorted(rows, key=lambda r: r["checkpoint_s"]) + [final]:
            f.write(json.dumps(r) + "\n")
        f.flush()
        os.fsync(f.fileno())
    try:
        write_path_record(a.id, p, prefix, full_inc[len(prefix):], final, witnesses, captured.get("recipes"),
                          source="live", attempt=a.attempt)
    except Exception as e:  # noqa: BLE001 - the result file is already durable; record and continue
        try:
            dump = dict(instance=a.id, error=repr(e)[:300], witnesses=witnesses, recipes=captured.get("recipes"),
                        prefix=[list(i) for i in prefix], incumbent_suffix=[list(i) for i in full_inc[len(prefix):]])
            with open(FR / "E_runs" / f"{a.id}.a{a.attempt}.paths_fallback.json", "w") as f:
                json.dump(dump, f, separators=(",", ":"))
        except Exception:  # noqa: BLE001
            pass


def certify(inst_id, final, meta):
    """Physical optimum: legal replay on the ORIGINAL puzzle with U == L (U counted on the searched part) and
    the admissible relaxed lower bound. Returns a certificate row or None."""
    from santa.verify import check_program
    if not final.get("proved"):
        return None
    p, q, prog, prefix, s2a = instance(inst_id)
    if final.get("new_program_full"):
        full = [tuple(i) for i in final["new_program_full"]]
        kind = "newly_shorter_proven"
    else:
        full = prefix + (to_actual(prog, s2a) if s2a else prog)
        kind = "trivial" if final["stop"] == "trivial" else "newly_certified_existing_incumbent"
    assert full[:len(prefix)] == prefix
    total = check_program(p, full)
    U = total - len(prefix)
    L = final["L"]
    if U != L or U != final["U"]:
        return None
    if final["stop"] == "trivial":
        basis = f"trivial: U == n == {final['n']} mandatory distinct outstanding goal writes"
    elif final["stop"] == "exhausted_search":
        basis = (f"exact relaxed Pulse (helper_pulse._Search, unlimited registers, admissible) exhausted helper "
                 f"budgets 0..{final['exhausted']}: every length < {L} excluded")
    else:
        basis = (f"exact relaxed Pulse optimum with {final['witness']['helpers']} helpers (budgets 0.."
                 f"{final['exhausted']} excluded), matched by physical schedule {final.get('new_alloc')} of "
                 f"length {U}")
    return dict(id=inst_id, cohort=meta["cohort"], parent=meta["parent"], t=meta["t"], split=meta["split"],
                tier=meta["tier"], band=meta["band"], kind=kind, U=U, L=L, n=final["n"], U_before=meta["U"],
                program=[list(i) for i in full], replay_sha=replay_sha(full),
                suffix_sha=replay_sha(full[len(prefix):]), prefix_len=len(prefix), puzzle_hash=final["puzzle_hash"],
                search_puzzle_hash=final["search_puzzle_hash"], proof_basis=basis,
                excluded_helper_budgets=final["exhausted"], nodes=(final.get("stats") or {}).get("nodes"),
                cpu_s=final.get("cpu_s"), peak_rss_mb=final.get("peak_rss_mb"), stop=final["stop"],
                utc=now_utc().isoformat(timespec="seconds"))


# ----------------------------------------------------------------------------------------------- paths
PATHS = Path(os.environ.get("E_PATHS_DIR", str(FR / "E_paths")))


def write_path_record(inst_id, p, prefix, inc_suffix, final, witnesses, recipes, source, attempt=1):
    """Durable replayable record of one instance (owner 7839104377 'E persistence now'); atomic rename."""
    man = json.load(open(FR / "E_manifest.json"))
    meta = man["instances"].get(inst_id) or dict(cohort="DEBUG", parent=p.id, split="debug", tier=None, band=None,
                                                 U=final.get("U_in"), n=final.get("n"))
    proved = bool(final.get("proved"))
    scope = ("whole" if meta["cohort"] == "W" else "residual_suffix")
    rec = dict(
        schema="E_paths-v1", attempt=attempt, instance=inst_id, cohort=meta["cohort"], parent=meta["parent"], split=meta["split"],
        tier=meta["tier"], band=meta["band"],
        puzzle=dict(ref="data/practice_puzzles.csv", csv_sha256=file_sha(PRACTICE), id=p.id,
                    starting_values=[str(v) for v in p.starting_values], targets=[str(v) for v in p.targets],
                    value_limit=str(p.value_limit), registers=p.registers, puzzle_hash=puzzle_hash(p)),
        rules=dict(ops=["+", "-", "*", "/"], write="(op, src_i, src_j, dst): regs[dst] = regs[src_i] op regs[src_j]; "
                   "exact division, 0 < value <= value_limit, sources defined; a target counts once produced",
                   literals="none (instructions use register indices only)", cpu_cap=final.get("cpu_cap")),
        boundary=len(prefix), prefix=[list(i) for i in prefix], incumbent_suffix=[list(i) for i in inc_suffix],
        U_in=meta["U"], n=meta["n"], L=final.get("L"), U=final.get("U"), exhausted=final.get("exhausted"),
        status=final.get("status"), stop=final.get("stop"), proved=proved,
        proof_scope=(scope if proved else "none"),
        certified_suffix=(final.get("new_program_full", [])[len(prefix):] if final.get("new_program_full")
                          else [list(i) for i in inc_suffix]) if proved else None,
        witnesses=witnesses, relaxed_recipes=recipes,
        feasible_improvements=[w for w in witnesses if w.get("ok") and w.get("len") is not None
                               and w["len"] < meta["U"]],
        source=source, utc=now_utc().isoformat(timespec="seconds"))
    PATHS.mkdir(exist_ok=True)
    out = PATHS / f"{inst_id.replace('@', '_at_')}{'' if attempt == 1 else '.retry'}.json"
    tmp = out.with_suffix(f".tmp{os.getpid()}")
    with open(tmp, "w") as f:
        json.dump(rec, f, separators=(",", ":"))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, out)
    return out


def cmd_backfill(a):
    """Recover path records for finished rows from retained artifacts only (no search)."""
    man = json.load(open(FR / "E_manifest.json"))
    done = {json.loads(x)["id"] for x in open(RESULTS)}
    n_new = n_flag = 0
    for iid in sorted(done):
        out = PATHS / f"{iid.replace('@', '_at_')}.json"
        if out.exists():
            continue
        rp = FR / "E_runs" / f"{iid}.jsonl"
        if not rp.exists():
            continue
        final = [json.loads(x) for x in rp.read_text().splitlines()][-1]
        p, q, prog, prefix, s2a = instance(iid)
        full_inc = prefix + (to_actual(prog, s2a) if s2a else prog)
        witnesses = []
        wit = final.get("witness")
        if wit:
            for name, v in (wit.get("sched") or {}).items():
                w = dict(alloc=name, ok=v.get("ok"), error=v.get("error"), len=v.get("len"))
                if final.get("new_alloc") == name and final.get("new_program_full"):
                    w["suffix_actual"] = final["new_program_full"][len(prefix):]
                elif v.get("ok"):
                    w["missing_path"] = "physical schedule not retained (only len/sha); not rerun"
                    n_flag += 1
                witnesses.append(w)
        write_path_record(iid, p, prefix, full_inc[len(prefix):], final, witnesses, None, source="backfill")
        n_new += 1
    print(json.dumps(dict(backfilled=n_new, witness_schedules_missing=n_flag)))


# ----------------------------------------------------------------------------------------------- worker
def lock_path(inst_id):
    return LOCKS / f"E_{inst_id.replace('@', '_at_')}.lock"


def claim(inst_id, info) -> bool:
    try:
        fd = os.open(lock_path(inst_id), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError:
        return False
    os.write(fd, json.dumps(info).encode())
    os.close(fd)
    return True


def budget_state(man):
    used = 0.0
    if LEDGER.exists():
        for line in open(LEDGER):
            r = json.loads(line)
            if r.get("phase") == "search":
                used += r["cpu_s"]
    done = {json.loads(x)["id"] for x in open(RESULTS)} if RESULTS.exists() else set()
    inflight, claimed = 0.0, set()
    for ent in man["queue"]:
        lp = lock_path(ent["id"])
        if lp.exists():
            claimed.add(ent["id"])
            if ent["id"] not in done:
                try:
                    inflight += json.loads(lp.read_text()).get("cap", ent["cap"])
                except Exception:  # noqa: BLE001
                    inflight += ent["cap"]
    unclaimed = sum(1 for e in man["queue"] if e["id"] not in claimed)
    return used, inflight, unclaimed


def cmd_worker(a):
    man = json.load(open(FR / "E_manifest.json"))
    runs = FR / "E_runs"
    c_start = time.process_time()
    for ent in man["queue"]:
        iid, cap = ent["id"], ent["cap"]
        if lock_path(iid).exists():
            continue
        now = now_utc()
        if now >= ADMIT_UNTIL:
            print("STOP admission closed", flush=True)
            break
        while mem_available() < (4 << 30):
            print("PAUSE memory", mem_available() >> 20, flush=True)
            time.sleep(15)
        used, inflight, unclaimed = budget_state(man)
        note = None
        if cap > BASE_CAP:
            left_cpu = 4 * (ADMIT_UNTIL - now).total_seconds()
            if (used + inflight + cap + BASE_CAP * (unclaimed - 1) > SEARCH_CAP_TOTAL
                    or cap + BASE_CAP * (unclaimed - 1) > left_cpu
                    or now + dt.timedelta(seconds=cap * 1.1) > EXT_FINISH_BY):
                cap, note = BASE_CAP, "ext_skipped"
        if used + inflight + cap > SEARCH_CAP_TOTAL:
            print("STOP search budget", used, inflight, flush=True)
            break
        if not claim(iid, dict(worker=a.name, pid=os.getpid(), cap=cap, utc=now.isoformat(timespec="seconds"))):
            continue
        out = runs / f"{iid}.jsonl"
        cmd = ["prlimit", f"--as={int(2.5 * (1 << 30))}", sys.executable, str(Path(__file__)), "one", "--id", iid,
               "--out", str(out), "--cpu-cap", str(cap)]
        t0 = time.monotonic()
        proc = subprocess.Popen(cmd, cwd=ROOT)
        _, status, ru = os.wait4(proc.pid, 0)
        cpu = ru.ru_utime + ru.ru_stime
        rc = os.waitstatus_to_exitcode(status)
        ledger(f"search:{iid}", cpu, phase="search", rc=rc, cap=cap, note=note,
               wall_s=round(time.monotonic() - t0, 1), maxrss_mb=round(ru.ru_maxrss / 1024, 1), worker=a.name)
        c0 = time.process_time()
        final, cert = None, None
        if out.exists():
            final = [json.loads(x) for x in out.read_text().splitlines()][-1]
            try:
                cert = certify(iid, final, man["instances"][iid])
            except Exception as e:  # noqa: BLE001 - recorded, never counted as proof
                final["certify_error"] = repr(e)[:300]
            if cert:
                append_line(CERTS, cert)
        final = final or {}
        wit = final.get("witness") or {}
        meta = man["instances"][iid]
        summ = dict(id=iid, cohort=meta["cohort"], tier=meta["tier"], band=meta["band"], split=meta["split"],
                    rc=rc, cap=cap, note=note, stop=final.get("stop", f"process rc={rc}"), L=final.get("L"),
                    U=final.get("U"), U_in=meta["U"], n=meta["n"], proved=bool(cert),
                    kind=cert["kind"] if cert else None, proved_raw=final.get("proved"),
                    exhausted=final.get("exhausted"), relaxed_len=wit.get("relaxed_len"),
                    best_physical=wit.get("best_physical"), cpu_s=round(cpu, 2),
                    peak_rss_mb=final.get("peak_rss_mb"), certify_error=final.get("certify_error"),
                    checkpoints={str(r["checkpoint_s"]): r["L"] for r in
                                 ([json.loads(x) for x in out.read_text().splitlines()][:-1] if out.exists() else [])},
                    worker=a.name, utc=now_utc().isoformat(timespec="seconds"))
        append_line(RESULTS, summ)
        ledger(f"certify:{iid}", time.process_time() - c0, phase="replay_certify", worker=a.name)
        print(json.dumps(summ), flush=True)
    ledger(f"worker:{a.name}", time.process_time() - c_start, phase="worker_overhead", worker=a.name)


# ----------------------------------------------------------------------------------------------- amendments
# 7839494365: caps 300 regular / 600 hard (13+ band U original 24 extensions), counting time already spent.
# 7839507835: one longer attempt for snapshot IDs that finished unresolved below the new cap (fresh search:
#             the Pulse frontier is in-memory only and cannot be resumed), separate attempt records.
AMEND = "7839494365"
RETRY_AMEND = "7839507835"
REG_CAP, HARD_CAP = 300.0, 600.0
JOB_END_BY = dt.datetime(2026, 12, 18, 15, 52, tzinfo=dt.timezone.utc)
RETRY_RESULTS = FR / "E_retry_results.jsonl"
RETRY_SNAPSHOT = FR / "E_retry_snapshot.json"


def hard_ids(man):
    return {i for i, v in man["instances"].items() if v["band"] == "13+"} | set(man["tiers"]["extension_ids"])


def results_map():
    return {json.loads(x)["id"]: json.loads(x) for x in open(RESULTS)} if RESULTS.exists() else {}


def retry_map():
    return {json.loads(x)["id"]: json.loads(x) for x in open(RETRY_RESULTS)} if RETRY_RESULTS.exists() else {}


def retry_lock(iid):
    return LOCKS / f"E_{iid.replace('@', '_at_')}.retry.lock"


def run_name(iid, attempt):
    return iid if attempt == 1 else f"{iid}.retry"


def retry_status(man, hard, res=None):
    """Per snapshot ID: (status, target cap). status: pending | eligible | excluded:<reason>."""
    snap = json.load(open(RETRY_SNAPSHOT))
    res = results_map() if res is None else res
    out = {}
    for s in snap["ids"]:
        iid = s["id"]
        target = HARD_CAP if iid in hard else REG_CAP
        r = res.get(iid)
        if r is None:
            out[iid] = ("pending", target)
        elif r["proved"]:
            out[iid] = ("excluded:proved", target)
        elif r["rc"] or r.get("certify_error"):
            out[iid] = ("excluded:invalid", target)
        elif float(r["cap"]) >= target:
            out[iid] = ("excluded:had_full_new_budget", target)
        else:
            out[iid] = ("eligible", target)
    return out


def live_children():
    """{run name: (pid, cpus)} of running `e_frontier.py one` processes."""
    out = {}
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            argv = [x.decode(errors="replace") for x in open(f"/proc/{d}/cmdline", "rb").read().split(b"\0") if x]
        except OSError:
            continue
        if len(argv) > 3 and argv[1].endswith("e_frontier.py") and argv[2] == "one":
            iid = argv[argv.index("--id") + 1]
            att = int(argv[argv.index("--attempt") + 1]) if "--attempt" in argv else 1
            try:
                out[run_name(iid, att)] = (int(d), os.sched_getaffinity(int(d)))
            except OSError:
                pass
    return out


def finalize(man, iid, cap, note, rc, cpu, wall, maxrss, worker, adopted=False, cap_target=None, truncated=None,
             attempt=1):
    """Ledger, certify, stream and summarise one finished search (exactly once, guarded by an O_EXCL marker)."""
    rn = run_name(iid, attempt)
    try:
        os.close(os.open(FR / "E_runs" / f"{rn}.finalized", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644))
    except FileExistsError:
        return None
    out = FR / "E_runs" / f"{rn}.jsonl"
    lines = [json.loads(x) for x in out.read_text().splitlines()] if out.exists() else []
    final = lines[-1] if lines else {}
    if adopted:
        cpu = final.get("process_cpu_s", cpu)
    ledger(f"search:{rn}", cpu, phase="search", attempt=attempt, rc=rc, cap=cap, note=note, wall_s=wall,
           maxrss_mb=maxrss, worker=worker, adopted=adopted,
           cpu_source=("child process_cpu_s (adopted orphan)" if adopted else "wait4 rusage"))
    c0 = time.process_time()
    cert = None
    if final:
        try:
            cert = certify(iid, final, man["instances"][iid])
        except Exception as e:  # noqa: BLE001
            final["certify_error"] = repr(e)[:300]
        if cert:
            cert["attempt"] = attempt
            append_line(CERTS, cert)
    wit = final.get("witness") or {}
    meta = man["instances"][iid]
    summ = dict(id=iid, cohort=meta["cohort"], tier=meta["tier"], band=meta["band"], split=meta["split"],
                rc=rc, cap=cap, note=note, stop=final.get("stop", f"process rc={rc}"), L=final.get("L"),
                U=final.get("U"), U_in=meta["U"], n=meta["n"], proved=bool(cert),
                kind=cert["kind"] if cert else None, proved_raw=final.get("proved"),
                exhausted=final.get("exhausted"), relaxed_len=wit.get("relaxed_len"),
                best_physical=wit.get("best_physical"), cpu_s=round(cpu, 2), peak_rss_mb=final.get("peak_rss_mb"),
                certify_error=final.get("certify_error"),
                checkpoints={str(r["checkpoint_s"]): r["L"] for r in lines[:-1]},
                amendment=(AMEND if attempt == 1 else RETRY_AMEND), cap_target=cap_target, cap_actual=cap,
                cpu_used=round(cpu, 2), truncated=truncated, adopted=adopted, attempt=attempt,
                resume="fresh search (Pulse frontier is in-memory only, not resumable)" if attempt == 2 else None,
                worker=worker, utc=now_utc().isoformat(timespec="seconds"))
    append_line(RESULTS if attempt == 1 else RETRY_RESULTS, summ)
    ledger(f"certify:{rn}", time.process_time() - c0, phase="replay_certify", worker=worker)
    print(json.dumps(summ), flush=True)
    return summ


def reserve_state(man):
    """(search CPU used, in-flight reserved caps, unclaimed first-pass count)."""
    used = 0.0
    for line in open(LEDGER):
        r = json.loads(line)
        if r.get("phase") == "search":
            used += r["cpu_s"]
    done, rdone = set(results_map()), set(retry_map())
    inflight, unclaimed = 0.0, 0
    for ent in man["queue"]:
        iid = ent["id"]
        lp = lock_path(iid)
        if not lp.exists():
            unclaimed += 1
        elif iid not in done:
            try:
                inflight += float(json.loads(lp.read_text()).get("cap", ent["cap"]))
            except Exception:  # noqa: BLE001
                inflight += ent["cap"]
        rl = retry_lock(iid)
        if rl.exists() and iid not in rdone:
            try:
                inflight += float(json.loads(rl.read_text()).get("cap", HARD_CAP))
            except Exception:  # noqa: BLE001
                inflight += HARD_CAP
    return used, inflight, unclaimed


def adopt_orphans(man, core):
    """Collect finished searches whose launching worker is gone (any owner, both attempts). The O_EXCL
    .finalized marker makes collection exactly-once even if the owner is still alive."""
    res, rres = results_map(), retry_map()
    live = live_children()
    for ent in man["queue"]:
        iid = ent["id"]
        for att, lk, done in ((1, lock_path(iid), iid in res), (2, retry_lock(iid), iid in rres)):
            if done or not lk.exists() or run_name(iid, att) in live:
                continue
            out = FR / "E_runs" / f"{run_name(iid, att)}.jsonl"
            if not out.exists() or time.time() - out.stat().st_mtime < 20:
                continue                   # still starting, or its owner is collecting it right now
            try:
                info = json.loads(lk.read_text())
            except Exception:  # noqa: BLE001
                continue
            if str(info.get("worker", "")).startswith(("w2", "w3")) and pid_alive(info.get("pid")):
                continue                   # its worker is alive and will collect it
            finalize(man, iid, info.get("cap", ent["cap"]),
                     "pre_amendment_cap_fixed_at_launch" if att == 1 and "amendment" not in info else "adopted_after_worker_restart",
                     0, 0.0, None, None, f"w3core{core}", adopted=True, cap_target=info.get("cap_target", info.get("cap")),
                     truncated=info.get("truncated"), attempt=att)


def pid_alive(pid):
    if not pid:
        return False
    try:
        os.kill(int(pid), 0)
    except OSError:
        return False
    try:
        return "worker" in open(f"/proc/{int(pid)}/cmdline").read()
    except OSError:
        return False


def inflight_remaining(man, now):
    """Sum over active attempts of (reserved cap - wall seconds since claim), floored at 0."""
    res, rres = results_map(), retry_map()
    tot = 0.0
    for ent in man["queue"]:
        iid = ent["id"]
        for lk, done in ((lock_path(iid), iid in res), (retry_lock(iid), iid in rres)):
            if lk.exists() and not done:
                try:
                    info = json.loads(lk.read_text())
                    t0 = dt.datetime.fromisoformat(info["utc"])
                    tot += max(0.0, float(info.get("cap", ent["cap"])) - (now - t0).total_seconds())
                except Exception:  # noqa: BLE001
                    tot += float(ent["cap"])
    return tot


def next_job(man, hard, now):
    """Merged ascending-difficulty queue: unclaimed first-pass entries and eligible one-time retries.
    First-pass coverage (120 s per unclaimed first-pass case) is reserved before any extension or retry."""
    res = results_map()
    rs = retry_status(man, hard, res)
    live = live_children()
    used, inflight, unclaimed = reserve_state(man)
    left_wall = 4 * max(0.0, (ADMIT_UNTIL - now).total_seconds())
    inflight_rem = inflight_remaining(man, now)
    end_cap = (JOB_END_BY - now).total_seconds() / 1.1
    deferred = []
    for ent in man["queue"]:
        iid = ent["id"]
        target = HARD_CAP if iid in hard else REG_CAP
        if not lock_path(iid).exists():
            others = BASE_CAP * (unclaimed - 1)
            slack = min(SEARCH_CAP_TOTAL - used - inflight - others, left_wall - others - inflight_rem, end_cap)
            cap = float(int(max(BASE_CAP, min(target, slack))))
            if used + inflight + cap > SEARCH_CAP_TOTAL:
                return None, deferred
            tr = None if cap >= target else dict(target=target, actual=cap, slack=round(slack))
            return dict(id=iid, attempt=1, cap=cap, target=target, truncated=tr), deferred
        if rs.get(iid, ("",))[0] == "eligible" and not retry_lock(iid).exists() and lock_path(iid).exists() \
                and iid not in live and (FR / "E_runs" / f"{iid}.jsonl").exists():
            # durable: the original run file exists and its E_results row is written (status eligible needs it);
            # pre-amendment rows were collected by the old workers without a .finalized marker
            others = BASE_CAP * unclaimed
            slack = min(SEARCH_CAP_TOTAL - used - inflight - others, left_wall - others - inflight_rem, end_cap)
            if slack >= target:
                return dict(id=iid, attempt=2, cap=target, target=target, truncated=None), deferred
            deferred.append(iid)           # not enough slack for the full fresh budget now; may run later
    return None, deferred


def cmd_worker2(a):
    man = json.load(open(FR / "E_manifest.json"))
    hard = hard_ids(man)
    core = a.core
    c_start = time.process_time()
    idle_since = None
    while True:
        while any(pc[1] == {core} for pc in live_children().values()):
            time.sleep(2)                  # an orphaned pre-amendment search still holds this core
        adopt_orphans(man, core)
        now = now_utc()
        if now >= ADMIT_UNTIL:
            print("STOP admission closed", flush=True)
            break
        while mem_available() < (4 << 30):
            time.sleep(15)
        import fcntl
        alloc = open(LOCKS.parent / "E_alloc.flock", "a")
        fcntl.flock(alloc, fcntl.LOCK_EX)
        try:
            job, deferred = next_job(man, hard, now)
            claimed = False
            if job is not None:
                iid, att = job["id"], job["attempt"]
                lk = lock_path(iid) if att == 1 else retry_lock(iid)
                claimed = claim_path(lk, dict(worker=f"w3core{core}", pid=os.getpid(), cap=job["cap"],
                                              cap_target=job["target"], truncated=job["truncated"], attempt=att,
                                              amendment=AMEND if att == 1 else RETRY_AMEND,
                                              utc=now.isoformat(timespec="seconds")))
        finally:
            fcntl.flock(alloc, fcntl.LOCK_UN)
            alloc.close()
        if job is not None and not claimed:
            continue
        if job is None:
            # nothing admissible now; wait while others may finish (pending snapshot IDs, released reservations)
            if not deferred and not any(v[0] == "pending" for v in retry_status(man, hard).values()) \
                    and all(lock_path(e["id"]).exists() for e in man["queue"]):
                if not live_children():
                    print("STOP nothing left", flush=True)
                    break
            idle_since = idle_since or time.monotonic()
            time.sleep(10)
            continue
        idle_since = None
        rn = run_name(iid, att)
        out = FR / "E_runs" / f"{rn}.jsonl"
        cmd = ["prlimit", f"--as={int(2.5 * (1 << 30))}", sys.executable, str(Path(__file__)), "one", "--id", iid,
               "--out", str(out), "--cpu-cap", str(job["cap"]), "--attempt", str(att)]
        t0 = time.monotonic()
        proc = subprocess.Popen(cmd, cwd=ROOT)
        _, status, ru = os.wait4(proc.pid, 0)
        finalize(man, iid, job["cap"], "amended_cap" if att == 1 else "retry_fresh_full_budget",
                 os.waitstatus_to_exitcode(status), ru.ru_utime + ru.ru_stime, round(time.monotonic() - t0, 1),
                 round(ru.ru_maxrss / 1024, 1), f"w3core{core}", cap_target=job["target"],
                 truncated=job["truncated"], attempt=att)
    ledger(f"worker2:core{core}", time.process_time() - c_start, phase="worker_overhead")


def claim_path(lp, info) -> bool:
    try:
        fd = os.open(lp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError:
        return False
    os.write(fd, json.dumps(info).encode())
    os.close(fd)
    return True


def progress_snapshot(man):
    res = results_map()
    rres = retry_map()
    hard = hard_ids(man)
    used, inflight, unclaimed = reserve_state(man)
    live = live_children()
    inst = man["instances"]

    def best(iid):
        """Count each ID once: proved if either attempt proved."""
        r1, r2 = res.get(iid), rres.get(iid)
        return (r1 and r1["proved"]) or (r2 and r2["proved"]), (r2 if r2 and r2["proved"] else r1)

    def beyond(r, c):
        cp = (r or {}).get("checkpoints") or {}
        v = cp.get(f"{float(c)}")
        return bool(r and r["proved"] and r["stop"] != "trivial" and v is not None and v < r["U"])
    coh = {}
    rs = retry_status(man, hard, res)
    for co in ("W", "R"):
        ids = [i for i, v in inst.items() if v["cohort"] == co]
        done = [i for i in ids if i in res]
        proved = [i for i in done if best(i)[0]]
        rel = [i for i in ids if i in rs]
        coh[co] = dict(
            of=len(ids), done=len(done), proofs=len(proved),
            newly_shorter=sum(1 for i in proved if best(i)[1].get("kind") == "newly_shorter_proven"),
            shorter_feasible_unproved=sum(1 for i in done if not best(i)[0] and best(i)[1]["U"] is not None
                                          and best(i)[1]["U"] < inst[i]["U"]),
            timeouts_unresolved=sum(1 for i in done if not best(i)[0]
                                    and (rres.get(i) or res[i])["stop"] == "cpu_timeout"),
            retry=dict(eligible=sum(1 for i in rel if rs[i][0] == "eligible"),
                       pending_in_flight=sum(1 for i in rel if rs[i][0] == "pending"),
                       restarted=sum(1 for i in rel if retry_lock(i).exists()),
                       resumed=0, newly_proved=sum(1 for i in rel if rres.get(i, {}).get("proved")),
                       unresolved=sum(1 for i in rel if i in rres and not rres[i]["proved"]),
                       in_flight=sum(1 for i in rel if retry_lock(i).exists() and i not in rres),
                       deferred=sum(1 for i in rel if rs[i][0] == "eligible" and not retry_lock(i).exists()),
                       excluded={k: sum(1 for i in rel if rs[i][0] == k) for k in
                                 ("excluded:proved", "excluded:had_full_new_budget", "excluded:invalid")},
                       retry_cpu=round(sum(r["cpu_s"] for r in rres.values() if inst[r["id"]]["cohort"] == co), 1)))
    by_band = {}
    for r in res.values():
        by_band.setdefault(r["band"], []).append(r["cpu_s"] / max(r["cap"], 1.0))
    rem = 0.0
    for e in man["queue"]:
        if not lock_path(e["id"]).exists():
            tgt = HARD_CAP if e["id"] in hard else REG_CAP
            fr = by_band.get(inst[e["id"]]["band"])
            rem += tgt * (sum(fr) / len(fr) if fr else 1.0)
    rem += sum(t for s_, t in rs.values() if s_ == "eligible") * 0.9 + 0.5 * inflight
    rem = min(rem, max(0.0, SEARCH_CAP_TOTAL - used))
    eta = now_utc() + dt.timedelta(seconds=rem / 4)
    allr = list(res.values())
    rres_ids = set(rres)
    running, awaiting = [], []
    for ent in man["queue"]:
        iid = ent["id"]
        for att, lk, done in ((1, lock_path(iid), iid in res), (2, retry_lock(iid), iid in rres_ids)):
            if lk.exists() and not done:
                (running if run_name(iid, att) in live else awaiting).append(run_name(iid, att))
    adopted = []
    for iid in ("practice_0067@158", "practice_0147@165", "practice_0062@281", "practice_0030@125"):
        r = res.get(iid)
        st = "collected" if r else ("running" if iid in running else "awaiting_collection")
        adopted.append(dict(id=iid, state=st, stop=(r or {}).get("stop"), proved=(r or {}).get("proved"),
                            cap=(r or {}).get("cap")))
    snapshot_ids = {x["id"] for x in json.load(open(RETRY_SNAPSHOT))["ids"]}
    return dict(
        unclaimed=unclaimed, running=len(running), running_ids=running, awaiting_collection=len(awaiting),
        awaiting_ids=awaiting, claimed_first_pass=len(inst) - unclaimed, adopted=adopted,
        snapshot_started=len(snapshot_ids), started_after_snapshot=len(inst) - unclaimed - len(snapshot_ids),
        utc=now_utc().isoformat(timespec="seconds"), active_workers=len(live), done=len(res), total=len(inst),
        whole=dict(done=coh["W"]["done"], of=coh["W"]["of"], proofs=coh["W"]["proofs"],
                   newly_shorter=coh["W"]["newly_shorter"], detail=coh["W"]),
        residual=dict(done=coh["R"]["done"], of=coh["R"]["of"], proofs=coh["R"]["proofs"],
                      newly_shorter=coh["R"]["newly_shorter"], detail=coh["R"]),
        timeouts=coh["W"]["timeouts_unresolved"] + coh["R"]["timeouts_unresolved"],
        unresolved_no_physical_match=sum(1 for r in allr + list(rres.values())
                                         if r["stop"] == "relaxed_optimum_no_matching_physical"),
        failures=sum(1 for r in allr + list(rres.values()) if r["rc"] or r.get("certify_error")),
        proofs_beyond_120=sum(1 for i in inst if beyond(best(i)[1], 120)),
        proofs_beyond_300=sum(1 for i in inst if beyond(best(i)[1], 300)),
        search_cpu_used=round(used, 1), inflight_reserved=round(inflight, 1),
        cpu_remaining=round(SEARCH_CAP_TOTAL - used, 1), unclaimed_first_pass=unclaimed,
        eta_utc=min(eta, HARD_STOP).isoformat(timespec="seconds"),
        caps=dict(regular=REG_CAP, hard=HARD_CAP, amendments=[AMEND, RETRY_AMEND]),
        note=("proofs = physical replay (check_program) with matching bounds; each ID counted once across attempts; "
              "residual proofs never count as whole-puzzle proofs; retries are fresh searches (resumed=0)"))


def cmd_progress(a):
    man = json.load(open(FR / "E_manifest.json"))
    c0 = time.process_time()
    last = time.monotonic()
    while True:
        try:
            snap = progress_snapshot(man)
            tmp = FR / "E_progress.json.tmp"
            tmp.write_text(json.dumps(snap, indent=1) + "\n")
            os.replace(tmp, FR / "E_progress.json")
        except Exception as e:  # noqa: BLE001
            print("progress error", repr(e), flush=True)
        if time.monotonic() - last > 600:
            ledger("progress", time.process_time() - c0, phase="progress")
            c0, last = time.process_time(), time.monotonic()
        if a.once or now_utc() > HARD_STOP:
            break
        time.sleep(30)
    ledger("progress", time.process_time() - c0, phase="progress")



def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("eligible")
    s = sub.add_parser("incumbents")
    s.add_argument("--shard", required=True)
    sub.add_parser("freeze")
    s = sub.add_parser("one")
    s.add_argument("--id", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--cpu-cap", type=float, default=BASE_CAP)
    s.add_argument("--rss-gib", type=float, default=2.2)
    s.add_argument("--attempt", type=int, default=1)
    sub.add_parser("backfill")
    s = sub.add_parser("worker2")
    s.add_argument("--core", type=int, required=True)
    s = sub.add_parser("progress")
    s.add_argument("--once", action="store_true")
    s = sub.add_parser("worker")
    s.add_argument("--name", required=True)
    a = ap.parse_args()
    dict(eligible=cmd_eligible, incumbents=cmd_incumbents, freeze=cmd_freeze, one=cmd_one,
         worker=cmd_worker, backfill=cmd_backfill, worker2=cmd_worker2,
         progress=cmd_progress)[a.cmd](a)


if __name__ == "__main__":
    main()
