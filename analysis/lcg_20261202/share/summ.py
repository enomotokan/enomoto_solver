"""LCGSHARE の比べの集計: python summ.py [結果] → 標準出力 (既定 res.jsonl)。
(問題, 設定) ごとに、解けた回、時間 (解けない回は上限、ずらし 10 秒の幾何平均の def との比)、LCG の秒・引いた回数・当たり、
木から渡した節・行と、それが LCG で効いた数 (矛盾 / 締め付け) の種の平均。"""
import json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
F = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "res.jsonl"
R = {}
for l in F.read_text().splitlines():
    if l.strip():
        r = json.loads(l); R[(r["problem"], r["cfg"].rsplit("_", 1)[0], r["seed"])] = r
CF = ["def", "c", "cb", "cbp"]
def solved(r): return str(r["result"].get("status")) in ("optimal", "infeasible")
def t(r): return min(r["result"].get("time") or r["tl"], r["tl"]) if solved(r) else r["tl"]
probs = sorted({k[0] for k in R}, key=lambda p: list(dict.fromkeys(k[0] for k in R)).index(p))
print("| 問題 | 設定 | 解けた | 時間 (種ごと) | 比/def | 目的値 | LCG 秒 | 引いた / 当たり | 渡した節 | 置き直し | 渡した行 | 節が効いた (矛盾/締め) | 行が効いた (矛盾/締め) |")
print("|---|---|---:|---|---:|---|---:|---|---:|---:|---:|---|---|")
for p in probs:
    sd = sorted({k[2] for k in R if k[0] == p})
    for c in CF:
        rs = [R[(p, c, s)] for s in sd if (p, c, s) in R]
        if not rs: continue
        v = [math.log((t(R[(p, c, s)]) + 10) / (t(R[(p, "def", s)]) + 10)) for s in sd if (p, c, s) in R and (p, "def", s) in R]
        ratio = f"{math.exp(sum(v) / len(v)):.2f}" if v else "—"
        sh = [r["result"].get("share") or {} for r in rs]
        m = lambda k: sum(x.get(k, 0) for x in sh) / len(sh)
        objs = ",".join(f"{r['result'].get('objective'):.6g}" if isinstance(r["result"].get("objective"), (int, float)) else "-" for r in rs)
        print(f"| {p} | {c} | {sum(map(solved, rs))}/{len(rs)} | {' '.join(f'{t(r):.0f}' + ('' if solved(r) else 't') for r in rs)} | {ratio} | {objs} | {m('lcg_secs'):.1f} | {m('pulls'):.0f} / {m('hits'):.0f} | {m('clauses_in'):.0f} | {m('resets'):.0f} | {m('rows_in'):.0f} | {m('clause_conf'):.0f} / {m('clause_tight'):.0f} | {m('row_conf'):.0f} / {m('row_tight'):.0f} |")
