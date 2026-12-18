"""Write docs/plans/w6_t2_manifest.json (frozen protocol for lane T2). Run once at freeze."""
import hashlib
import json
import platform
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def h(p):
    return hashlib.sha256((ROOT / p).read_bytes()).hexdigest()


def main():
    pairs = json.loads((ROOT / "docs/plans/w6_t2/pairs.json").read_text())["pairs"]
    src = ["src/santa/w6_t2.py", "scripts/w6_t2_freeze.py", "scripts/w6_t2_worker.py", "scripts/w6_t2_driver.py",
           "scripts/w6_t2_report.py", "scripts/w6_t2_ledgered.sh", "scripts/w6_t2_manifest.py", "tests/test_w6_t2.py",
           "src/santa/w5_contract.py", "src/santa/w5_generate.py", "src/santa/w5_teacher.py", "src/santa/helper_pulse.py",
           "src/santa/pulse_types.py", "src/santa/value_lns.py", "src/santa/rank_schedule.py", "src/santa/split_beam.py",
           "src/santa/verify.py", "src/santa/io.py", "src/santa/w4_contract.py"]
    cpu = [ln for ln in open("/proc/cpuinfo") if ln.startswith("model name")][0].split(":")[1].strip()
    m = {
        "lane": "T2", "dispatch_key": "santa-pr1-teacher-cost-v1", "stem": "w6_t2",
        "frozen": "2026-12-18, before any completion or proof outcome on the nine dev IDs",
        "base_commit": "375e23b0be9f13106d1ee3770c76c7484cdfcd1a", "branch": "wave6/teacher-cost",
        "directive": {"comment": 7827206824, "copy": "docs/plans/wave6/owner-comment-7827206824.md",
                      "sha256": h("docs/plans/wave6/owner-comment-7827206824.md")},
        "objective_context": "portfolio 151,941 -> <= 136,746; this lane measures label value per CPU; it changes "
                             "no default and submits nothing",
        "data": {
            "dev_ids": ["practice_0075", "practice_0158", "practice_0111", "practice_0094", "practice_0046",
                        "practice_0059", "practice_0007", "practice_0060", "practice_0012"],
            "states": "per ID: root_state and apply(root, builder_step(root)) -> 18 states",
            "nature": "builder snapshots for calibration, NOT student-visited DAgger evidence",
            "sealed": ["data/puzzles.csv (scored)", "practice_val_once", "dev_eval", "reserved, fresh and exposed IDs",
                       "v19b artifacts", "downloaded notebooks"],
            "profiling_only": "tiny synthetic fixtures; fit parents practice_0058 and practice_0106 (not among the "
                              "nine) for profiling and the pipeline smoke test"},
        "pairs": {
            "file": "docs/plans/w6_t2/pairs.json", "sha256": h("docs/plans/w6_t2/pairs.json"),
            "counts": dict(Counter(p["status"] for p in pairs)),
            "not_supported": {p["pair_id"]: p.get("exclusion") for p in pairs if p["status"] != "supported"},
            "menu": "w5_generate.GroupGenerator (w5_group_generator_v1), caps {menu_max: 8}, fresh generator per state",
            "baseline": "w5_contract.builder_step(state) (K=128)",
            "option_rule": "first legal nonbaseline option in ascending menu_key; legal = check_plan and "
                           "is_alternative_shape per plan; every exclusion recorded with its reason; no replacement",
            "menu_key": "sha256(json.dumps({'writes': [canon_write(w) for w in plan.writes] (operand order kept), "
                        "'covers': sorted(covers)}, sort_keys=True, separators=(',', ':')))"},
        "residual_group_rule": "G = union over {baseline, alt} of w5_teacher._plan_group(plan, pre-decision state): "
                               "declared covers and meta group within remaining targets, plus remaining targets the "
                               "plan writes. Empty or |G| > 4 -> unsupported (no query; stays in all denominators).",
        "charged_cost": "C(a) = k_a + |G minus values(s'_a)| + H_G(s'_a); H_G = min non-G helper writes, relaxed "
                        "model: helper_pulse.decide(Query(values(s'), G, G, limit), KMAX, Limits(deadline=monotonic"
                        "+tier, max_nodes=1e12)). FEASIBLE -> [min(helper_lb, h), h]; INFEASIBLE -> [KMAX+1, inf); "
                        "interrupted -> [exhausted+1, inf).",
        "query": {"kmax": 12, "max_nodes": 10 ** 12,
                  "node_cap_note": "non-binding by design; Wave 5's 400k node cap would bind near 10 s "
                                   "(profiling: 35-62k nodes/s)",
                  "tiers_cpu_s": [2, 10, 30, 120],
                  "fresh": "one fresh pinned subprocess per (pair, action, tier); no cache, no warm start",
                  "tier_600s": "not run (separate decision)",
                  "deadline_clock": "time.monotonic on a pinned core; per-call process CPU recorded, "
                                    "mismatch > 10% flagged"},
        "separation_rule": "strict winner iff both exact and different, or strictly disjoint intervals "
                           "(hi_a < lo_b); equal exact values = certified tie (no winner); anything else "
                           "unresolved; the smaller upper bound is never a winner; a job error = unresolved "
                           "(reported). Policy at a tier: strict winner, else baseline.",
        "physical_reference": {
            "completion": "fresh w5_contract.Completion (unchanged builder K=128) from apply(state, plan)",
            "finish": "w5_contract.finish (rank_schedule.schedule_squeeze + check_program)",
            "lns": {"fn": "value_lns.improve(puzzle, program, time_limit=10.0, seed=s)", "seeds": [0, 1, 2],
                    "cpu_s_per_seed": 10, "params": "module defaults"},
            "scope": "all supported and unsupported pairs, both actions",
            "nature": "empirical, never proof"},
        "decision_rule": "frozen in the scripts/w6_t2_report.py docstring: gate on the extra-time policy (strict "
                         "winner from any tier > 2 s; tiers must agree) vs the 2-s policy: (1) >= 4 newly separated "
                         "pairs across >= 3 parents; (2) >= 75% of them agree strictly post-LNS (ties = "
                         "non-agreement); (3) post-LNS savings over the 2-s policy > 0 after removing the best "
                         "parent. Else prioritise physical rollouts. Missing planned rows, or a separated pair "
                         "without physical rows -> INCONCLUSIVE. Per-tier tables reported too. No fitting, no "
                         "scale-up. Group proofs never enter a full-program training set.",
        "order": "proof: tiers outermost (2, 10, 30, 120), pairs in pairs.json order, actions base then alt; "
                 "then physical: pairs in order, base then alt",
        "budget": {"cap_cpu_s": 10800, "directive_max_proof_cpu_s": 5832,
                   "planned_proof_max_cpu_s": 24 * 162, "reserve_tests_reporting_cpu_s": 1200,
                   "guard": "driver stops before a job if ledger + reservation > 9600",
                   "rules": "process CPU incl. failures, cold starts, fixtures and verification; no transfers, "
                            "extensions or reruns; resume only missing rows"},
        "ledger": "docs/plans/w6_t2/ledger.jsonl",
        "commands": {
            "tests": "scripts/w6_t2_ledgered.sh '<label>' python -m pytest -q tests/test_w6_t2.py",
            "freeze": "scripts/w6_t2_ledgered.sh '<label>' python scripts/w6_t2_freeze.py",
            "proof": "taskset -c 3 env PYTHONPATH=src OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 "
                     "python scripts/w6_t2_driver.py proof",
            "physical": "taskset -c 3 env PYTHONPATH=src OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 "
                        "python scripts/w6_t2_driver.py physical",
            "report": "scripts/w6_t2_ledgered.sh '<label>' python scripts/w6_t2_report.py"},
        "outputs": {"proof_rows": "docs/plans/w6_t2/proof_rows.jsonl",
                    "physical_rows": "docs/plans/w6_t2/physical_rows.jsonl (programs = witnesses, with "
                                     "check_program length and full sha256)",
                    "summary": "docs/plans/w6_t2/summary.json", "results": "docs/plans/w6_t2_results.md"},
        "source_sha256": {p: h(p) for p in src},
        "environment": {"python": sys.version.split()[0], "platform": platform.platform(), "cpu": cpu, "nproc": 4,
                        "core": "taskset -c 3", "threads": "OMP/MKL/OPENBLAS/NUMBA_NUM_THREADS=1"},
    }
    (ROOT / "docs/plans/w6_t2_manifest.json").write_text(json.dumps(m, indent=1) + "\n")
    print(json.dumps(m["pairs"]["counts"]))


if __name__ == "__main__":
    main()
