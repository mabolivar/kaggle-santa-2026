### Per pair

| pair | seed | parent | first | T (s) | R0 pre | ctl pre | R0 post | ctl post | save pre | save post | W/T/L post | valid |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | 0188 | R0 | 77.3 | 200 | 203 | 194 | 199 | +3 | +5 | W | yes |
| 1 | 0 | 0155 | control | 49.7 | 142 | 143 | 139 | 137 | +1 | -2 | L | yes |
| 2 | 0 | 0135 | R0 | 102.4 | 303 | 313 | 299 | 309 | +10 | +10 | W | yes |
| 3 | 0 | 0023 | control | 54.8 | 172 | 174 | 168 | 168 | +2 | +0 | T | yes |
| 4 | 0 | 0127 | R0 | 52.3 | 174 | 175 | 170 | 171 | +1 | +1 | W | yes |
| 5 | 1 | 0188 | control | 77.3 | 200 | 203 | 192 | 200 | +3 | +8 | W | yes |
| 6 | 1 | 0155 | R0 | 49.7 | 142 | 143 | 138 | 136 | +1 | -2 | L | yes |
| 7 | 1 | 0135 | control | 102.4 | 303 | 309 | 299 | 306 | +6 | +7 | W | yes |
| 8 | 1 | 0023 | R0 | 54.8 | 172 | 173 | 169 | 170 | +1 | +1 | W | yes |
| 9 | 1 | 0127 | control | 52.3 | 174 | 175 | 170 | 172 | +1 | +2 | W | yes |
| 10 | 2 | 0188 | R0 | 77.3 | 200 | 203 | 194 | 198 | +3 | +4 | W | yes |
| 11 | 2 | 0155 | control | 49.7 | 142 | 142 | 139 | 134 | +0 | -5 | L | yes |
| 12 | 2 | 0135 | R0 | 102.4 | 303 | 312 | 300 | 309 | +9 | +9 | W | yes |
| 13 | 2 | 0023 | control | 54.8 | 172 | 173 | 167 | 170 | +1 | +3 | W | yes |
| 14 | 2 | 0127 | R0 | 52.3 | 174 | 174 | 170 | 170 | +0 | +0 | T | yes |

### Per parent (seed means)

| parent | incumbent | n | R0 pre | ctl pre | R0 post | ctl post | save pre | save post | W/T/L pre | W/T/L post | pair W/T/L post |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0188 | 203 | 3 | 200.00 | 203.00 | 193.33 | 199.00 | +3.00 | +5.67 | W | W | 3/0/0 |
| 0155 | 143 | 3 | 142.00 | 142.67 | 138.67 | 135.67 | +0.67 | -3.00 | W | L | 0/0/3 |
| 0135 | 313 | 3 | 303.00 | 311.33 | 299.33 | 308.00 | +8.33 | +8.67 | W | W | 3/0/0 |
| 0023 | 174 | 3 | 172.00 | 173.33 | 168.00 | 169.33 | +1.33 | +1.33 | W | W | 2/1/0 |
| 0127 | 181 | 3 | 174.00 | 174.67 | 170.00 | 171.00 | +0.67 | +1.00 | W | W | 2/1/0 |

### Sums

| quantity | pre-LNS | post-LNS |
|---|---|---|
| parent-level summed saving (seed means) | +14.00 | +13.67 |
| ... excluding largest parent win (governing) | +5.67 (dropped 8.333333333333314) | +5.00 (dropped 8.666666666666686) |
| pair-level summed saving | +42 | +41 |
| ... excluding largest pair win | +32 (dropped 10) | +31 (dropped 10) |
| parents won by R0 (of 5) | 5 | 4 |
| pair W/T/L post-LNS | | 10/2/3 |

### Frozen decision rule

- all 15 pairs valid: **True** (15 valid rows, 0 missing)
- R0 wins >= 3 of 5 parents after LNS: **True** (4)
- parent-level post-LNS saving excluding largest win > 0: **True** (+5.00)

**Verdict: ADVANCE to a larger proposal**
