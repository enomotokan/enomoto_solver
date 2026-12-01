"""計測 (a) の集計 (python summ.py)。res_s*.jsonl を読み、問題 × スレッド × 設定ごとに種 3 つの結果をまとめる。
出すもの: 最適の数、時間の幾何平均 (10 秒ずらし、解けなければ上限の 60 秒)、暫定解・下界の平均、既知の最適値 (miplib2017-v31.solu) との差。"""
import collections
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOLU = {}
for l in (HERE.parents[2] / "scripts/miplib2017-v31.solu").read_text().splitlines():
    t = l.split()
    if len(t) >= 3 and t[0] in ("=opt=", "=best="):
        SOLU[t[1]] = float(t[2])
rows = [json.loads(l) for f in sorted(HERE.glob("res_s*.jsonl")) for l in f.read_text().splitlines()]
g = collections.defaultdict(list)
for r in rows:
    g[(r["problem"], r["threads"], r["cfg"])].append(r)
CF = ["def", "c1", "cr"]
probs = sorted({r["problem"] for r in rows})
print(f"行 {len(rows)}、問題 {len(probs)}")
tot = {(th, c): [] for th in (1, 4) for c in CF}
for th in (1, 4):
    print(f"\n## {th} スレッド (種 3 つ: 最適の数 / 時間の幾何平均 (10 秒ずらし) / 暫定解の平均 / 下界の平均)")
    print("| 問題 | 既知 | " + " | ".join(CF) + " |")
    print("|---|---|" + "---|" * len(CF))
    for p in probs:
        cells = []
        for c in CF:
            rs = g.get((p, th, c), [])
            if not rs:
                cells.append("-")
                continue
            res = [r["result"] or {} for r in rs]
            nopt = sum(1 for x in res if x.get("status") == "optimal")
            ts = [x["time"] if x.get("status") in ("optimal", "infeasible") else 60.0 for x in res]
            sgm = math.exp(sum(math.log(t + 10) for t in ts) / len(ts)) - 10
            tot[(th, c)] += ts
            objs = [x.get("objective") for x in res if x.get("objective") is not None]
            bds = [x.get("bound") for x in res if x.get("bound") is not None and math.isfinite(x.get("bound"))]
            o = f"{sum(objs)/len(objs):.6g}" if objs else "-"
            b = f"{sum(bds)/len(bds):.6g}" if len(bds) == len(res) else ("-inf" if not bds else f"{sum(bds)/len(bds):.6g}*")
            cells.append(f"{nopt}/{len(res)} {sgm:.1f}s {o} / {b}")
        print(f"| {p} | {SOLU.get(p, '-')} | " + " | ".join(cells) + " |")
print("\n## 全体の時間の幾何平均 (10 秒ずらし、問題 × 種)")
for th in (1, 4):
    print(f"{th}T: " + ", ".join(f"{c} {math.exp(sum(math.log(t + 10) for t in tot[(th, c)]) / max(1, len(tot[(th, c)]))) - 10:.2f}s (n={len(tot[(th, c)])})" for c in CF))
print("(下界の * は -inf の回を除いた平均)")
