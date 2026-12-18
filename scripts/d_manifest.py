"""Write the frozen lane D manifest (docs/plans/frontier/D_manifest.json, mode x)."""
import datetime as dt
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from santa import frontier_d as F  # noqa: E402

spec = importlib.util.spec_from_file_location("fd", ROOT / "scripts/frontier_d.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def sha(p):
    return hashlib.sha256((ROOT / p).read_bytes()).hexdigest()


man = dict(
    lane="D", lock="santa-pr1-frontier-dagger-v1/D.lock", branch="frontier/d-dagger", base="0adc905",
    directives=["owner 7838862482 (### D)", "recovery design 7838745938",
                "amendment 7838876145 (no concurrent D compute; D after E)",
                "owner 7839104377 (shallow MLP policy, collection)",
                "owner 7839191077 (data decision, feature allowlist)"],
    frozen_utc=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    code={p: sha(p) for p in ["src/santa/frontier_d.py", "scripts/frontier_d.py", "scripts/d_run.py",
                              "tests/test_frontier_d.py"]},
    command="python3 scripts/d_run.py D_main -- python3 scripts/frontier_d.py all --until 15:40 --eval-until 15:50",
    tests=("tests/test_frontier_d.py: 7 passed on seeded synthetic tiny puzzles (R=3,4,48): L<=BFS<=U and "
           "exact==BFS vs an independent physical BFS; every suffix of an exact optimum optimal at its state; "
           "canonicalization keeps length; MLP gradient check; stripping certificate fields leaves "
           "features/scores/proposal bit-identical"),
    isolation=dict(
        cores=("core 0 only: taskset -c 0 chrt --idle 0 prlimit --as=3221225472; all thread env vars 1; "
               "PYTHONHASHSEED=0; D compute only after E drains"),
        data=("data/practice_puzzles.csv rows for E_split train+eval IDs only; lower_bound never read; "
              "sealed/validation/reserved/scored/v19b never opened"),
        e_inputs=[
            ("E_certified.jsonl: split=train AND parent in E_split.train only; replay_sha + check_program + U==L "
             "re-verified; sliced at prefix_len (only the certified suffix is labelled; R rows carry the unproved "
             "prefix); canonicalized and length re-verified; overlapping suffixes deduplicated (longest kept)"),
            "E_split.json",
            "E_inc/<id>.json (builder incumbents: eval baseline and eval prefixes, read-only)",
            "E_transitions.jsonl: row counts by split only, as a cross-check of D's train writes (eval rows unused)"],
        sealed=("eval-split certificates/transitions sealed from fitting, normalization and query selection; "
                "E files never modified")),
    harness=dict(
        state="ordered registers incl. empties, remaining (unseen) targets, goals seen even if overwritten, limit, "
              "prefix, cost",
        arithmetic="all legal results from live values, canonical commutative operands (a<=b), one canonical recipe "
                   "per result value (op order + * - /); results already live dropped",
        destinations="if an empty register exists only the canonical lowest empty (weakly dominates every "
                     "overwrite); else the canonical duplicate copy if any; else the 4 unique values with lowest "
                     "(one-step reach, bits, value). Expert writes off the menu retained and logged",
        candidate="one scalar per legal candidate write (arith x destination)",
        features=dict(arith=list(F.ARITH_FEAT), dest=list(F.DEST_FEAT), allowlist=list(F.OBS_FIELDS),
                      excluded="prefix, cost, values ever held, optimal_remaining, proof metadata, boundary "
                               "position, recorded expert result (enforced by observation() + test)")),
    model=dict(
        arch="shared MLP 20->64 ReLU->32 ReLU->1, masked softmax over the state's candidates, greedy deterministic",
        impl="numpy (torch not installed offline; nothing downloaded)",
        loss="-log sum_{known optimal, certified ties merged} p + 0.1 * mean pairwise logistic over proven strict "
             "pairs U(a)<L(b) in the batch (0 if none); unknown alternatives never negatives",
        optim="AdamW lr 1e-3 wd 1e-4, batch 32 states sampled parent-uniformly, 10 epochs = 10*ceil(N/32) updates "
              "per fit, fresh init seed 20261218 each fit",
        normalization="mean/std of continuous features over the initial train candidate set, frozen for later fits",
        static="same network/loss/optimizer/normalization; expert-state labels only; extra expert-state "
               "alternative queries until its expert CPU matches DAgger's round query CPU; same number of updates "
               "as DAgger's final fit"),
    labels=dict(
        exact="each suffix state of a verified certificate is exact with r = remaining certified length",
        residual="deviated state: L = n + relaxed exact helper lower bound on (live values, remaining targets); "
                 "U = relaxed witness scheduled onto the actual registers, replayed by check_program on "
                 "prefix+suffix; exact iff U==L; old suffix never transplanted; only exact results cached, keyed by "
                 "exact (registers, remaining, limit)",
        alternative="successor s_b of exact s: worse iff L(s_b) >= r(s) (1+L(b) > U(s)); tie iff 1+U(s_b)==r(s); "
                    "else unknown and masked",
        alts_per_state=m.PROTO["alts_per_state"], alt_cap_s=m.PROTO["alt_cap_s"],
        alt_selection="half fixed state-only rule (hit, reach, closeness), half stable hash; 2 dest alternatives "
                      "only when no empty register",
        origins="W initial-state certificates, R late-suffix certificates (E residual cohort), DW/DR "
                "learner-visited states: reported separately"),
    dagger=dict(
        betas=list(m.PROTO["betas"]), coin="sha256(parent|round|step) < beta, only when the expert action is certified",
        logged="round, policy_version, proposal before mixing, expert label or abstention, executed action, next "
               "state, query L/U/stop",
        fresh_query=dict(cap_cpu_s=120, checkpoints_s=[5, 30], kmax=30, gate="only when <= 8 targets remain",
                         priority="until the first executed mistake, then first mistake + next three decisions; "
                                  "beyond: abstain"),
        episode_cap="2*r(start)+4 decisions (declared, below the 4096 legal cap)",
        forced_mistake="if an episode made no natural executed error: execute the learner's top-scoring "
                       "certified-worse write at the first expert state with one; counted separately",
        recovery="mistaken prefix held fixed; learner continuation vs exact residual of the successor; actual "
                 "recovery iff continuation == r(successor); natural and forced separate; demonstrations count as "
                 "zero recoveries",
        categories=["agree", "tie", "natural_error", "prevention", "forced_mistake", "abstention",
                    "recovery_natural", "recovery_forced"]),
    evaluation=dict(
        items="E internal-eval parents (whole) + E eval residual instances (incumbent prefix fixed), shortest "
              "incumbent first, item-major across policies",
        policies=["dagger (final fit)", "static", "initial imitation", "builder (E incumbent)"],
        expert_at_inference=False,
        cap="2*U_incumbent+4 decisions; fallback = E builder incumbent (whole or suffix) length",
        metrics=["valid completion rate (check_program replay)", "total replayed length incl. fallback",
                 "distinct labels", "natural recovery count",
                 "savings vs continuing the same mistaken prefix (round-time learner vs final learner)"],
        gates="advance only if natural recoveries on >=3 distinct parents AND positive savings excluding the best "
              "AND dagger total < static total; else report bottleneck, preserve dataset"),
    schedule=dict(expected_window="E drain ~14:15 UTC -> ~85 min", admission_cutoff="15:40 UTC",
                  eval_wall_limit="15:50 UTC", hard_stop="16:00 UTC Dec 18 incl. reporting",
                  phase_fractions_of_window=dict(label0=0.25, round1=0.40, round2=0.55, round3=0.70, static=0.80,
                                                 eval=1.0)),
    outputs=["docs/plans/frontier/D_run/{events,decisions,episodes,labels,queries}.jsonl, final.json, eval.json, "
             "savings.json, first_correction.json",
             "docs/plans/frontier/D_weights_{initial,round1,round2,round3,static}.json",
             "docs/plans/frontier/D_ledger.jsonl"],
    deviations=["numpy MLP (no torch offline)",
                "destination dominance reduction + 4-value overwrite shortlist when registers are full",
                "fresh residual gate <= 8 remaining targets; declared episode/eval caps",
                "forced mistakes only when an episode made no natural error",
                "late-suffix harvest = E residual-cohort certificates; D runs no own harvest search",
                "phase deadlines as window fractions; eval may be truncated at 15:50 (n evaluated reported)"],
    pre_freeze_compute="smoke tests and dry runs on synthetic puzzles only (D_ledger.jsonl); no learner outcome on E data",
    practice_note="practice results only, separate from progress toward 136,746",
)

with open(ROOT / "docs/plans/frontier/D_manifest.json", "x") as f:
    json.dump(man, f, indent=1)
print("ok", man["frozen_utc"])
