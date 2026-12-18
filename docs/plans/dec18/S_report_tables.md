| parent | pool | pool lens (sources) | a in | b in | (a) s2/s3/s4 (mean) | (b) s2/s3/s4 (mean) | (c) s2/s3/s4 (mean) | (c) selected / final from | c vs a | c vs b | flags |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0075 | 3 | 179 (B), 183 (plain_R0), 180 (A) | 179 | 180 | 176/176/176 (176.00) | 175/175/176 (175.33) | 177/176/176 (176.33) | 180:pf1ecf0be2211/179:continuation/179:continuation | -0.33 | -1.00 | - |
| 0158 | 2 | 212 (plain_R0/A), 208 (B) | 208 | 212 | 202/203/200 (201.67) | 207/206/206 (206.33) | 201/204/198 (201.00) | 208:continuation/208:continuation/208:continuation | +0.67 | +5.33 | - |
| 0111 | 2 | 161 (plain_R0/B), 158 (A) | 158 | 158 | 153/153/153 (153.00) | 153/153/153 (153.00) | 154/150/154 (152.67) | 158:pdceb94f92c20/161:continuation/158:continuation | +0.33 | +0.33 | a=b shared |
| 0094 | 1 | 128 (plain_R0/A/B) | 128 | 128 | 117/118/120 (118.33) | 117/118/120 (118.33) | 117/118/120 (118.33) | 128:a (shared)/128:a (shared)/128:a (shared) | +0.00 | +0.00 | a=b shared; c=a singleton |
| 0046 | 1 | 254 (plain_R0/A/B) | 254 | 254 | 252/252/249 (251.00) | 252/252/249 (251.00) | 252/252/249 (251.00) | 254:a (shared)/254:a (shared)/254:a (shared) | +0.00 | +0.00 | a=b shared; c=a singleton |
| 0059 | 3 | 129 (A), 132 (plain_R0), 129 (B) | 129 | 129 | 112/116/114 (114.00) | 112/116/114 (114.00) | 112/105/111 (109.33) | 129:continuation/132:continuation/129:continuation | +4.67 | +4.67 | a=b shared |
| 0007 | 3 | 91 (B), 93 (plain_R0), 91 (A) | 91 | 91 | 82/81/78 (80.33) | 78/81/80 (79.67) | 79/77/78 (78.00) | 91:continuation/91:continuation/91:continuation | +2.33 | +1.67 | - |
| 0060 | 1 | 229 (plain_R0/A/B) | 229 | 229 | 226/226/226 (226.00) | 226/226/226 (226.00) | 226/226/226 (226.00) | 229:a (shared)/229:a (shared)/229:a (shared) | +0.00 | +0.00 | a=b shared; c=a singleton |
| 0012 | 2 | 228 (plain_R0/A), 226 (B) | 226 | 228 | 221/221/222 (221.33) | 226/226/225 (225.67) | 222/222/221 (221.67) | 226:p837ae3521f8f/226:continuation/226:continuation | -0.33 | +4.00 | - |

- (c) vs (a): W/T/L 4/3/2; sum +7.33; excl. largest win +2.67; excl. top two +0.33; gate (>=3 wins and excl-largest > 0): True
- (c) vs (b): W/T/L 5/3/1; sum +15.00; excl. largest win +9.67; excl. top two +5.00; gate (>=3 wins and excl-largest > 0): True
- Complete valid parents: 9/9; missing/invalid: []; non-start events: []
- Totals of seed means: (a) 1541.67, (b) 1549.33, (c) 1534.33
- LNS CPU/wall/limit flags (>10%): 0; replayed programs: 120; replay mismatches: 0 []
- Common pool construction cost (from J rows, NOT charged to S): r0 484.9, A incl r0 1364.6, B incl r0 1310.6, union (A+B-r0) 2190.3 CPU-s; per parent union: 0075 275, 0158 420, 0111 267, 0094 189, 0046 52, 0059 197, 0007 55, 0060 368, 0012 368
- Advance rule (complete valid coverage AND gate vs (a) AND gate vs (b)): ADVANCE
- S ledger total process CPU (before this report): 1747.0 CPU-s; report CPU 0.0
