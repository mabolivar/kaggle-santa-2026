| parent | inc | plain R0 | A pre | B pre | B choice | T_B CPU | A restarts elig/run | A post s0/s1 (mean) | B post s0/s1 (mean) | save pre | save post | flags |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0075 | 184 | 183 | 180 | 179 | s2/alt/independent *2nd* | 162 | 14/15 | 173/176 (174.5) | 176/177 (176.5) | +1 | -2.0 | - |
| 0158 | 221 | 212 | 212 | 208 | s2/alt/independent *2nd* | 253 | 15/16 | 206/204 (205.0) | 197/203 (200.0) | +4 | +5.0 | - |
| 0111 | 167 | 161 | 158 | 161 | s1/root/independent | 163 | 14/15 | 154/153 (153.5) | 151/151 (151.0) | -3 | +2.5 | - |
| 0094 | 129 | 128 | 128 | 128 | s1/root/joint | 113 | 14/15 | 121/122 (121.5) | 121/122 (121.5) | +0 | +0.0 | same program (shared LNS) |
| 0046 | 254 | 254 | 254 | 254 | s1/root/baseline | 28 | 0/1 | 251/252 (251.5) | 251/252 (251.5) | +0 | +0.0 | same program (shared LNS) |
| 0059 | 135 | 132 | 129 | 129 | s2/alt/joint *2nd* | 117 | 14/15 | 109/113 (111.0) | 117/119 (118.0) | +0 | -7.0 | - |
| 0007 | 93 | 93 | 91 | 91 | s2/alt/independent *2nd* | 34 | 11/12 | 78/78 (78.0) | 82/78 (80.0) | +0 | -2.0 | - |
| 0060 | 238 | 229 | 229 | 229 | s1/root/joint | 220 | 14/15 | 226/226 (226.0) | 226/226 (226.0) | +0 | +0.0 | same program (shared LNS) |
| 0012 | 234 | 228 | 228 | 226 | s2/base/joint *2nd* | 221 | 15/16 | 226/226 (226.0) | 222/222 (222.0) | +2 | +4.0 | - |

- Parents complete: 9/9; missing: none; stop events: none
- Totals pre-LNS: plain R0 1620, A 1609, B 1605 (B vs plain R0 +15, B vs A +4)
- Totals post-LNS seed means: A 1547.0, B 1546.5; savings B vs A +0.5 (0.03% of A)
- Winning parents (B strictly better post-LNS mean): 3 ['0158', '0012', '0111']; losing: 3; ties: 3
- Savings without largest win (0158 +5.0): -4.5; without top two: -8.5
- B chose a genuine second choice (stage 2, nonbaseline second commitment) on 5/9 parents; savings on those parents: pre +7 of +4, post -2.0 of +0.5 (fraction -4.00)
- Branch failures: {'invalid': 0, 'finished_after_ceiling': 0, 'not_started_ceiling': 0}; LNS CPU/wall flags (>10%): 0; validity issues: 0; replay mismatches: 0 []
- Decision gates: >=3 wins True; positive without largest False; no validity issues True -> STOP deeper rollout expansion (no incremental gain)
- Ledger total process CPU (incl. this report): 3118.8 / 12,600
