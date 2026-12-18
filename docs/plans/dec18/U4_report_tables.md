| parent | start | repair | LNS | repair saved | LNS saved | adv (LNS-repair) | repair acc (strata) | repair CPU | LNS CPU | queries k4/k3/low | flags/errors |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0075 | 173 | 173 | 173 | 0 | 0 | +0 | 0 (-) | 300.0 | 297.9 | 14/13/13 | - |
| 0158 | 197 | 197 | 193 | 0 | 4 | -4 | 0 (-) | 300.0 | 297.4 | 12/12/12 | - |
| 0111 | 151 | 151 | 151 | 0 | 0 | +0 | 0 (-) | 300.0 | 299.2 | 14/14/13 | - |
| 0094 | 121 | 121 | 118 | 0 | 3 | -3 | 0 (-) | 300.0 | 298.4 | 15/15/14 | - |
| 0046 | 251 | 251 | 250 | 0 | 1 | -1 | 0 (-) | 300.0 | 299.6 | 11/11/10 | - |
| 0059 | 109 | 109 | 109 | 0 | 0 | +0 | 0 (-) | 300.0 | 299.4 | 15/14/14 | - |
| 0007 | 78 | 78 | 78 | 0 | 0 | +0 | 0 (-) | 300.0 | 299.3 | 15/15/14 | - |
| 0060 | 226 | 226 | 226 | 0 | 0 | +0 | 0 (-) | 300.0 | 299.4 | 12/12/11 | - |
| 0012 | 222 | 222 | 221 | 0 | 1 | -1 | 0 (-) | 300.0 | 299.3 | 12/12/12 | - |

{
 "parents_complete": 9,
 "missing": [],
 "start_total_complete": 1528,
 "repair_retained_savings": 0,
 "lns_savings": 9,
 "repair_pct_of_1528": 0.0,
 "matched_lns_advantage_total": -9,
 "wins": [],
 "losses": [
  "0158",
  "0094",
  "0046",
  "0012"
 ],
 "ties": 5,
 "leave_largest_out": -9,
 "repair_cpu": 2700.2,
 "lns_cpu": 2690.0,
 "cpu_per_saved_write_repair": null,
 "cpu_per_saved_write_lns": 298.9,
 "gates": {
  "savings>=10%": false,
  "wins>=3": false,
  "positive_excl_largest": false
 },
 "decision": "not a primary candidate: preserve useful rows, stop scaling",
 "programs_replayed": 4,
 "program_hash_mismatches": 0,
 "events_by_stratum_status": {
  "k3/unknown": 118,
  "k4/unknown": 120,
  "low/infeasible": 100,
  "low/unknown": 13
 },
 "query_cpu_by_stratum": {
  "k4": 1195.5,
  "k3": 1150.4,
  "low": 349.8
 }
}

| parent | ceiling |∪N∖D| | attempted | resolved | attempted k3/4 | resolved k3/4 | queries | feasible | infeasible | unknown | unknown at 10 s cap | cache hits | later-regen queries |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0075 | 126 | 61 | 27 | 58 | 0 | 40 | 0 | 13 | 27 | 26 | 0 | 0 |
| 0158 | 143 | 65 | 22 | 59 | 0 | 36 | 0 | 10 | 26 | 25 | 0 | 0 |
| 0111 | 105 | 46 | 20 | 40 | 0 | 41 | 0 | 13 | 28 | 27 | 0 | 0 |
| 0094 | 79 | 47 | 23 | 41 | 0 | 44 | 0 | 14 | 30 | 29 | 0 | 0 |
| 0046 | 198 | 68 | 9 | 59 | 0 | 32 | 0 | 4 | 28 | 27 | 0 | 0 |
| 0059 | 62 | 43 | 21 | 40 | 0 | 43 | 0 | 14 | 29 | 28 | 0 | 0 |
| 0007 | 41 | 30 | 20 | 27 | 0 | 44 | 0 | 14 | 30 | 29 | 0 | 0 |
| 0060 | 174 | 61 | 15 | 56 | 0 | 35 | 0 | 8 | 27 | 26 | 0 | 0 |
| 0012 | 174 | 63 | 22 | 53 | 0 | 36 | 0 | 10 | 26 | 25 | 0 | 0 |
{
 "coverage_totals": {
  "ceiling": 1102,
  "attempted": 484,
  "resolved": 179,
  "attempted_k34": 433,
  "resolved_k34": 0,
  "untraced": 0,
  "q_total": 351,
  "q_cache_hit": 0,
  "q_unknown": 251,
  "q_unknown_at_10s_cap": 242,
  "q_infeasible": 100
 }
}
