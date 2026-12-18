| # | case | band | n | U | E base (att, proved, L, cpu) | arm1 | arm2 | arm3 |
|---|---|---|---|---|---|---|---|---|
| 0 | practice_0175 | 1-2 | 3 | 5 | a1 P L=4 0.11s | P L=4 0.14s | P L=4 0.113s | P L=4 0.176s |
| 1 | practice_0174 | 1-2 | 1 | 2 | a1 P L=2 0.06s | P L=2 0.073s | P L=2 0.059s | P L=2 0.086s |
| 2 | practice_0050 | 1-2 | 2 | 3 | a1 P L=3 0.06s | P L=3 0.076s | P L=3 0.057s | P L=3 0.098s |
| 3 | practice_0072 | 1-2 | 4 | 5 | a1 P L=5 0.06s | P L=5 0.067s | P L=5 0.066s | P L=5 0.097s |
| 4 | practice_0172 | 1-2 | 1 | 2 | a1 P L=2 0.06s | P L=2 0.068s | P L=2 0.062s | P L=2 0.097s |
| 5 | practice_0039 | 1-2 | 4 | 6 | a1 P L=6 0.07s | P L=6 0.089s | P L=6 0.063s | P L=6 0.097s |
| 6 | practice_0020@104 | 1-2 | 1 | 3 | a1 P L=3 0.06s | P L=3 0.092s | P L=3 0.132s | P L=3 0.097s |
| 7 | practice_0086@141 | 3-4 | 1 | 4 | a1 P L=4 0.12s | P L=4 0.146s | P L=4 2.028s | P L=4 0.181s |
| 8 | practice_0055@308 (retry-sel) | 5-6 | 1 | 6 | a2 T L=4 300.09s | unsupported | unsupported | interrupted L=4 295.018s |
| 9 | practice_0042@168 | 1-2 | 1 | 3 | a1 P L=3 0.07s | P L=3 0.074s | P L=3 0.076s | P L=3 0.074s |
| 10 | practice_0183@250 (retry-sel) | 3-4 | 1 | 5 | a2 T L=4 300.08s | interrupted L=4 295.019s | unsupported | interrupted L=4 295.019s |
| 11 | practice_0176@283 (retry-sel) | 5-6 | 1 | 6 | a2 T L=4 300.1s | unsupported | unsupported | interrupted L=4 295.018s |
| 12 | practice_0044@200 | 1-2 | 1 | 2 | a1 P L=2 0.06s | P L=2 0.062s | P L=2 0.075s | P L=2 0.067s |
| 13 | practice_0032@121 (retry-sel) | 3-4 | 1 | 5 | a2 P L=5 166.07s | P L=5 162.752s | unsupported | P L=5 170.234s |
| 14 | practice_0171@250 (retry-sel) | 5-6 | 1 | 6 | a2 T L=4 300.07s | unsupported | unsupported | interrupted L=4 295.03s |
| 15 | practice_0104@203 | 1-2 | 1 | 2 | a1 P L=2 0.06s | P L=2 0.057s | P L=2 0.075s | P L=2 0.109s |
| 16 | practice_0040@177 (retry-sel) | 3-4 | 1 | 5 | a2 T L=4 300.1s | interrupted L=4 295.016s | unsupported | interrupted L=4 295.021s |
| 17 | practice_0024@24 | 5-6 | 4 | 10 | a1 T L=9 300.1s | unsupported | unsupported | interrupted L=9 295.234s |
{
 "primary": {
  "arm1": {
   "cases": 6,
   "supported": 2,
   "gained_proof": []
  },
  "arm2": {
   "cases": 6,
   "supported": 0,
   "gained_proof": []
  },
  "arm3": {
   "cases": 6,
   "supported": 6,
   "gained_proof": []
  }
 },
 "lost": {
  "arm1": [],
  "arm2": [],
  "arm3": []
 },
 "pairs": {
  "arm1_vs_arm2": {
   "matched": 11,
   "both_proved": 11,
   "a_only": [],
   "b_only": [],
   "cpu_both_proved": {
    "practice_0175": [
     0.14,
     0.113
    ],
    "practice_0174": [
     0.073,
     0.059
    ],
    "practice_0050": [
     0.076,
     0.057
    ],
    "practice_0072": [
     0.067,
     0.066
    ],
    "practice_0172": [
     0.068,
     0.062
    ],
    "practice_0039": [
     0.089,
     0.063
    ],
    "practice_0020@104": [
     0.092,
     0.132
    ],
    "practice_0086@141": [
     0.146,
     2.028
    ],
    "practice_0042@168": [
     0.074,
     0.076
    ],
    "practice_0044@200": [
     0.062,
     0.075
    ],
    "practice_0104@203": [
     0.057,
     0.075
    ]
   }
  },
  "arm1_vs_arm3": {
   "matched": 14,
   "both_proved": 12,
   "a_only": [],
   "b_only": [],
   "cpu_both_proved": {
    "practice_0175": [
     0.14,
     0.176
    ],
    "practice_0174": [
     0.073,
     0.086
    ],
    "practice_0050": [
     0.076,
     0.098
    ],
    "practice_0072": [
     0.067,
     0.097
    ],
    "practice_0172": [
     0.068,
     0.097
    ],
    "practice_0039": [
     0.089,
     0.097
    ],
    "practice_0020@104": [
     0.092,
     0.097
    ],
    "practice_0086@141": [
     0.146,
     0.181
    ],
    "practice_0042@168": [
     0.074,
     0.074
    ],
    "practice_0044@200": [
     0.062,
     0.067
    ],
    "practice_0032@121": [
     162.752,
     170.234
    ],
    "practice_0104@203": [
     0.057,
     0.109
    ]
   }
  },
  "arm2_vs_arm3": {
   "matched": 11,
   "both_proved": 11,
   "a_only": [],
   "b_only": [],
   "cpu_both_proved": {
    "practice_0175": [
     0.113,
     0.176
    ],
    "practice_0174": [
     0.059,
     0.086
    ],
    "practice_0050": [
     0.057,
     0.098
    ],
    "practice_0072": [
     0.066,
     0.097
    ],
    "practice_0172": [
     0.062,
     0.097
    ],
    "practice_0039": [
     0.063,
     0.097
    ],
    "practice_0020@104": [
     0.132,
     0.097
    ],
    "practice_0086@141": [
     2.028,
     0.181
    ],
    "practice_0042@168": [
     0.076,
     0.074
    ],
    "practice_0044@200": [
     0.075,
     0.067
    ],
    "practice_0104@203": [
     0.075,
     0.109
    ]
   }
  },
  "common_intersection": {
   "ids": [
    "practice_0175",
    "practice_0174",
    "practice_0050",
    "practice_0072",
    "practice_0172",
    "practice_0039",
    "practice_0020@104",
    "practice_0086@141",
    "practice_0042@168",
    "practice_0044@200",
    "practice_0104@203"
   ],
   "proved": {
    "arm1": 11,
    "arm2": 11,
    "arm3": 11
   },
   "cpu_s": {
    "arm1": 0.9,
    "arm2": 2.8,
    "arm3": 1.2
   }
  }
 },
 "totals": {
  "arm1": {
   "proved": 12,
   "unsupported": [
    "practice_0055@308",
    "practice_0176@283",
    "practice_0171@250",
    "practice_0024@24"
   ],
   "interrupted": [
    "practice_0183@250",
    "practice_0040@177"
   ],
   "not_run": [],
   "cpu_s": 753.7,
   "shorter": [
    "practice_0175"
   ],
   "discrepancies": []
  },
  "arm2": {
   "proved": 11,
   "unsupported": [
    "practice_0055@308",
    "practice_0183@250",
    "practice_0176@283",
    "practice_0032@121",
    "practice_0171@250",
    "practice_0040@177",
    "practice_0024@24"
   ],
   "interrupted": [],
   "not_run": [],
   "cpu_s": 2.8,
   "shorter": [
    "practice_0175"
   ],
   "discrepancies": []
  },
  "arm3": {
   "proved": 12,
   "unsupported": [],
   "interrupted": [
    "practice_0055@308",
    "practice_0183@250",
    "practice_0176@283",
    "practice_0171@250",
    "practice_0040@177",
    "practice_0024@24"
   ],
   "not_run": [],
   "cpu_s": 1941.8,
   "shorter": [
    "practice_0175"
   ],
   "discrepancies": []
  }
 },
 "ledger": {
  "E_cpu_s": 25801.2,
  "X_cpu_s": 2698.5,
  "remaining": 19020.3
 }
}
