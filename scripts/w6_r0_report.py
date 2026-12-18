"""Wave 6 R0 confirmation: decision tables from docs/plans/w6_r0/rows.jsonl (frozen with the protocol).

saving = control length - R0 length (positive = R0 shorter). An invalid arm counts at the frozen practice
fallback (w5_manifest incumbent) and makes its pair invalid. Missing pairs are reported as missing (no fill-in).
Governing decision (manifest `decision`): all 15 pairs valid AND R0 wins >= 3 of 5 parents on post-LNS seed means
AND the parent-level summed post-LNS saving stays > 0 after dropping the parent with the largest saving.
Pair-level sums (dropping the largest single-pair saving) are reported alongside, not governing.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from w6_r0_confirm import EVAL_PARENTS, SEEDS  # noqa: E402


def wtl(d):
    return "W" if d > 0 else ("L" if d < 0 else "T")


def drop_largest(vals):
    if not vals:
        return 0.0, None
    m = max(vals)
    if m <= 0:
        return sum(vals), None
    v = list(vals)
    v.remove(m)
    return sum(v), m


def main(path=ROOT / "docs/plans/w6_r0/rows.jsonl"):
    rows = [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()] if Path(path).exists() else []
    R = {(r["seed"], r["parent"]): r for r in rows}
    out = []
    out.append("### Per pair\n")
    out.append("| pair | seed | parent | first | T (s) | R0 pre | ctl pre | R0 post | ctl post | save pre | save post |"
               " W/T/L post | valid |")
    out.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    idx = 0
    missing = []
    for s in SEEDS:
        for pid in EVAL_PARENTS:
            r = R.get((s, pid))
            if r is None:
                missing.append((idx, s, pid))
                out.append(f"| {idx} | {s} | {pid[-4:]} | | | | | | | | | missing | no |")
            else:
                out.append(f"| {idx} | {s} | {pid[-4:]} | {r['first']} | {r['matched_T']:.1f} | {r['R0']['pre_len']} | "
                           f"{r['control']['pre_len']} | {r['R0']['post_len']} | {r['control']['post_len']} | "
                           f"{r['save_pre']:+d} | {r['save_post']:+d} | {wtl(r['save_post'])} | "
                           f"{'yes' if r['valid'] else 'NO'} |")
            idx += 1
    out.append("\n### Per parent (seed means)\n")
    out.append("| parent | incumbent | n | R0 pre | ctl pre | R0 post | ctl post | save pre | save post |"
               " W/T/L pre | W/T/L post | pair W/T/L post |")
    out.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    par_pre, par_post, wins_post, wins_pre = [], [], 0, 0
    for pid in EVAL_PARENTS:
        rs = [R[(s, pid)] for s in SEEDS if (s, pid) in R]
        if not rs:
            out.append(f"| {pid[-4:]} | | 0 | | | | | | | | | |")
            continue
        m = lambda arm, st: sum(r[arm][st] for r in rs) / len(rs)  # noqa: E731
        sp, so = m("control", "pre_len") - m("R0", "pre_len"), m("control", "post_len") - m("R0", "post_len")
        par_pre.append(sp)
        par_post.append(so)
        wins_post += so > 0
        wins_pre += sp > 0
        pw = [wtl(r["save_post"]) for r in rs]
        out.append(f"| {pid[-4:]} | {rs[0]['incumbent']} | {len(rs)} | {m('R0','pre_len'):.2f} | "
                   f"{m('control','pre_len'):.2f} | {m('R0','post_len'):.2f} | {m('control','post_len'):.2f} | "
                   f"{sp:+.2f} | {so:+.2f} | {wtl(sp)} | {wtl(so)} | "
                   f"{pw.count('W')}/{pw.count('T')}/{pw.count('L')} |")
    pre_x, pre_big = drop_largest(par_pre)
    post_x, post_big = drop_largest(par_post)
    pair_pre = [r["save_pre"] for r in rows]
    pair_post = [r["save_post"] for r in rows]
    ppx, ppb = drop_largest(pair_pre)
    pox, pob = drop_largest(pair_post)
    n_valid = sum(r["valid"] for r in rows)
    pw = [wtl(x) for x in pair_post]
    out.append("\n### Sums\n")
    out.append("| quantity | pre-LNS | post-LNS |")
    out.append("|---|---|---|")
    out.append(f"| parent-level summed saving (seed means) | {sum(par_pre):+.2f} | {sum(par_post):+.2f} |")
    out.append(f"| ... excluding largest parent win (governing) | {pre_x:+.2f} (dropped {pre_big}) | "
               f"{post_x:+.2f} (dropped {post_big}) |")
    out.append(f"| pair-level summed saving | {sum(pair_pre):+d} | {sum(pair_post):+d} |")
    out.append(f"| ... excluding largest pair win | {ppx:+.0f} (dropped {ppb}) | {pox:+.0f} (dropped {pob}) |")
    out.append(f"| parents won by R0 (of 5) | {wins_pre} | {wins_post} |")
    out.append(f"| pair W/T/L post-LNS | | {pw.count('W')}/{pw.count('T')}/{pw.count('L')} |")
    all_valid = n_valid == len(SEEDS) * len(EVAL_PARENTS) and not missing
    c1, c2, c3 = all_valid, wins_post >= 3, post_x > 0
    out.append("\n### Frozen decision rule\n")
    out.append(f"- all {len(SEEDS) * len(EVAL_PARENTS)} pairs valid: **{c1}** ({n_valid} valid rows, "
               f"{len(missing)} missing)")
    out.append(f"- R0 wins >= 3 of 5 parents after LNS: **{c2}** ({wins_post})")
    out.append(f"- parent-level post-LNS saving excluding largest win > 0: **{c3}** ({post_x:+.2f})")
    out.append(f"\n**Verdict: {'ADVANCE to a larger proposal' if (c1 and c2 and c3) else 'STOP scaling R0'}**")
    print("\n".join(out))


if __name__ == "__main__":
    main(*(sys.argv[1:]))
