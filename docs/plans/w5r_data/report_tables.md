## Coverage per round and arm

| round/arm | visits | distinct states | strict pairs | ties | p wins | prevention corr. | 2nd-decision corr. | fresh Qrolls | cache hits/reuse | missing labels | retained rows |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r0 shared | 9 | 9 | 22 | - | - | - | - | 25 | 0 | 1 | - |

## Round-0 sign table

| parent | menu | baseline | alt lens | improves | worse |
|---|---|---|---|---|---|
| practice_0075 | 7 | 184 | [185, 184] | False | True |
| practice_0158 | 7 | 221 | [213, 214] | True | False |
| practice_0111 | 8 | 167 | [163, 164] | True | False |
| practice_0094 | 8 | 129 | [132, 130] | False | True |
| practice_0046 | 1 | None | [] | False | False |
| practice_0059 | 8 | 135 | [136, 136] | False | True |
| practice_0007 | 8 | 93 | [98, 94] | False | True |
| practice_0060 | 7 | 238 | [237, 232] | True | False |
| practice_0012 | 7 | 234 | [233, 228] | True | False |

parents improving 4, parents worse 4, gate pass False

## Same-parent trace: practice_0075

| round | arm | depth | ckpt | proposal/exec | queried (idx, reason, len, prov) | status | state |
|---|---|---|---|---|---|---|---|
| 0 | shared | 1 | - | - | [(0, 184, 'fresh'), (1, 185, 'fresh'), (2, 184, 'fresh')] | - | - |

recovery-after-mistake traces observed: none

## Ledger CPU by phase

| phase | cpu_s |
|---|---|
| fixtures | 54.9 |
| train | 199.87 |
| TOTAL | 254.77 |
