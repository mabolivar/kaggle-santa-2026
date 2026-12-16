import sys, time, json
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
from santa.verify import check_program
from santa import bd_mitm, path_relinking, value_lns, virtual_registers as vr
mode, T = sys.argv[1], float(sys.argv[2]); ids = sys.argv[3:]
P = {p.id: p for p in load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')}
v11 = load_submission('/home/user/kaggle-santa-2026/submissions/v11.csv')
pub = json.load(open('/tmp/claude-0/s/919499637705/scratchpad/pub_len.json'))   # lengths only
for pid in ids:
    p = P[pid]; row = dict(id=pid, v11=len(v11[pid]), pub=pub[pid])
    if 'A' in mode:
        t = time.time(); base = bd_mitm.solve(p, configs=bd_mitm.SEARCH_CONFIGS, time_limit=60)
        row['bd48'] = len(base); row['bd48_s'] = round(time.time() - t, 1)
        for R in (96, 128):
            t = time.time(); best = None; fit = 0; n = 0; vbest = None
            for (th, cap, jq, xw, lk) in bd_mitm.SEARCH_CONFIGS:
                cfg = (th, cap + R - 48, jq, xw, lk); info = {}
                try:
                    vp_prog = []
                    def pol(vp, cfg=cfg):
                        pr = bd_mitm.solve(vp, configs=[cfg], time_limit=60); vp_prog.append(len(pr)); return pr
                    prog = vr.plan_virtual(p, pol, R, info)
                except Exception as e:
                    continue
                n += 1; fit += bool(info.get('exact_fit'))
                if vp_prog and (vbest is None or vp_prog[0] < vbest): vbest = vp_prog[0]
                if prog is not None:
                    check_program(p, prog)
                    if best is None or len(prog) < len(best): best = prog
            row[f'virt{R}_plan'] = vbest; row[f'virt{R}_48'] = len(best) if best else None
            row[f'virt{R}_fit'] = f'{fit}/{n}'; row[f'virt{R}_s'] = round(time.time() - t, 1)
            if R == 128 and best is not None and 'L' in mode:
                st = {}; q = value_lns.improve(p, best, T, stats=st); check_program(p, q); row['virt128_lns'] = len(q)
    if 'B' in mode:
        t = time.time(); q, info = path_relinking.improve(p, [v11[pid]], time_limit=T); check_program(p, q)
        row['pr_again'] = len(q); row['pr_s'] = round(time.time() - t, 1)
        st = {}; t = time.time(); q = value_lns.improve(p, v11[pid], T, stats=st); check_program(p, q)
        row['lns'] = len(q); row['lns_s'] = round(time.time() - t, 1); row['lns_stats'] = st
    print(json.dumps(row), flush=True)
