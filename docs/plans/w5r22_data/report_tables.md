## Coverage per round and arm

| round/arm | visits | distinct states | strict pairs | ties | p wins | prevention corr. | 2nd-decision corr. | fresh Qrolls | cache hits/reuse | missing labels | retained rows |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r0 shared | 9 | 9 | 22 | - | - | - | - | 1 | 24 | 0 | - |
| r1 S | 9 | 16 | 12 | 4 | 5 | 2 | 1 | 14 | 18 | 0 | 16 |
| r1 D | 9 | 16 | 12 | 4 | 5 | 2 | 1 | 2 | 30 | 0 | 16 |
| r2 S | 9 | 16 | 14 | 2 | 4 | 1 | 0 | 7 | 25 | 0 | 16 |
| r2 D | 9 | 16 | 13 | 3 | 5 | 2 | 3 | 9 | 23 | 0 | 16 |

## Round-0 sign table

| parent | menu | baseline | alt lens | improves | worse |
|---|---|---|---|---|---|
| practice_0075 | 7 | 184 | [185, 184] | False | True |
| practice_0158 | 7 | 221 | [213, 214] | True | False |
| practice_0111 | 8 | 167 | [163, 164] | True | False |
| practice_0094 | 8 | 129 | [132, 130] | False | True |
| practice_0046 | 1 | 254 | [] | False | False |
| practice_0059 | 8 | 135 | [136, 136] | False | True |
| practice_0007 | 8 | 93 | [98, 94] | False | True |
| practice_0060 | 7 | 238 | [237, 232] | True | False |
| practice_0012 | 7 | 234 | [233, 228] | True | False |

parents improving 4, parents worse 4, gate pass True

## Checkpoints and coefficients

| ckpt | hash | pairs | obj0 | obj400 | length | direct | efficiency | setup | chained | existing_reuse | size | newly_reachable | best_helper | shared_helpers | progress_cost | progress_reach |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| w0 | e76f2f7bb377 | 22 | 0.6931 | 0.6141 | -0.149 | 0.015 | 0.13 | -0.13 | -0.119 | 0.0 | -0.032 | 0.0 | 0.0 | 0.0 | -0.149 | 0.0 |
| S_w1 | e08d0f52b5ec | 34 | 0.6931 | 0.6178 | -0.132 | 0.011 | 0.154 | -0.154 | -0.075 | 0.008 | -0.024 | 0.0 | 0.0 | 0.0 | -0.132 | 0.0 |
| D_w1 | ce254dc70975 | 34 | 0.6931 | 0.6419 | -0.104 | -0.015 | 0.087 | -0.087 | -0.133 | 0.013 | -0.07 | 0.0 | 0.0 | 0.0 | -0.103 | 0.0 |
| S_w2 | f5ab701c3b87 | 48 | 0.6931 | 0.6503 | -0.104 | -0.018 | 0.084 | -0.084 | -0.087 | 0.005 | -0.081 | 0.0 | 0.0 | 0.0 | -0.104 | 0.0 |
| D_w2 | 04c7955f91f3 | 47 | 0.6931 | 0.647 | -0.088 | 0.006 | 0.116 | -0.116 | -0.096 | 0.018 | -0.05 | 0.0 | 0.0 | 0.0 | -0.088 | 0.0 |

## Same-parent trace: practice_0075

| round | arm | depth | ckpt | proposal/exec | queried (idx, reason, len, prov) | status | state |
|---|---|---|---|---|---|---|---|
| 0 | shared | 1 | - | - | [(0, 184, 'cache_disk'), (1, 185, 'cache_disk'), (2, 184, 'cache_disk')] | - | - |
| 1 | D | 1 | e76f2f7b | p#3 e#3 mix=proposal | [(0, 'baseline', 184, 'cache_disk'), (3, 'proposal', 184, 'cache_disk')] | p_tie | b0c4fd50 |
| 1 | D | 2 | e76f2f7b | p#0 e#- mix=- | [(0, 'baseline', 184, 'reused_from_root_Q(s,e)'), (1, 'hash_challenger', 184, 'fresh')] | p_equals_baseline | 4a86c854 |
| 1 | S | 1 | e76f2f7b | p#3 e#0 mix=baseline | [(0, 'baseline', 184, 'cache_disk'), (3, 'proposal', 184, 'fresh')] | p_tie | b0c4fd50 |
| 1 | S | 2 | e76f2f7b | p#0 e#- mix=- | [(0, 'baseline', 184, 'reused_from_root_Q(s,e)'), (3, 'hash_challenger', 186, 'fresh')] | p_equals_baseline | 69c7e4a8 |
| 2 | D | 1 | ce254dc7 | p#3 e#3 mix=proposal | [(0, 'baseline', 184, 'cache_disk'), (3, 'proposal', 184, 'cache_disk')] | p_tie | b0c4fd50 |
| 2 | D | 2 | ce254dc7 | p#2 e#- mix=- | [(0, 'baseline', 184, 'reused_from_root_Q(s,e)'), (2, 'proposal', 184, 'fresh')] | p_tie | 4a86c854 |
| 2 | S | 1 | e08d0f52 | p#3 e#0 mix=baseline | [(0, 'baseline', 184, 'cache_disk'), (3, 'proposal', 184, 'cache_disk')] | p_tie | b0c4fd50 |
| 2 | S | 2 | e08d0f52 | p#0 e#- mix=- | [(0, 'baseline', 184, 'reused_from_root_Q(s,e)'), (5, 'hash_challenger', 183, 'fresh')] | p_equals_baseline | 69c7e4a8 |

recovery-after-mistake traces observed: none

## Check parents: paired raw replay lengths

| parent | B | U0 | U1 | U2 | S2 | D2 | D-root | incumbent | B==incumbent sha |
|---|---|---|---|---|---|---|---|---|---|
| practice_0120 | 144 | 147 | 149 | 155 | 146 | 146 | 146 | 144 | True |
| practice_0052 | 192 | 196 | 194 | 188 | 197 | 197 | 191 | 192 | True |
| practice_0048 | 117 | 113 | 114 | 117 | 115 | 115 | 113 | 117 | True |
| practice_0028 | 213 | 216 | 217 | 216 | 210 | 210 | 213 | 213 | True |
- S2 vs B: W/T/L 2/0/2; retained savings 5.00; without largest win 2.00
- D2 vs B: W/T/L 2/0/2; retained savings 5.00; without largest win 2.00
- D-root vs B: W/T/L 2/1/1; retained savings 5.00; without largest win 1.00
- U vs B: W/T/L 1/0/3; retained savings 2.33; without largest win 0.00

## Ledger CPU by phase

| phase | cpu_s |
|---|---|
| budget | 0 |
| tests | 0.56 |
| offline | 288.73 |
| checks | 169.34 |
| TOTAL | 458.63 |
