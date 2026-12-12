"""res_mcfdom.jsonl のまとめ (mcfdom_summ.txt)。問題 × スレッド × 腕ごとに、種 8 つの時間 (最適で終えなければ 60 秒) の幾何平均、
解き終えた数、既知の最適と違う最適の数。"""
import json
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SOLU = json.loads((REPO / "analysis/combo2_20261125/s2/solu.json").read_text())
SOLU.update({k: v for k, v in json.loads((REPO / "analysis/bighighs_20261201/c/pw/solu.json").read_text()).items() if k not in SOLU})
R = [json.loads(l) for l in (HERE / "res_mcfdom.jsonl").read_text().splitlines() if l.strip()]


def wrong(r):
    x, v = r["result"], SOLU.get(r["problem"])
    v = v.get("value") if isinstance(v, dict) and v.get("kind") == "opt" else None
    return x is not None and v is not None and x["status"] == "optimal" and abs(x["objective"] - v) > 1e-6 * (1 + abs(v))


print(f"{len(R)} 回、落ちた {sum(r['result'] is None for r in R)} 回、既知の最適と違う最適 {sum(map(wrong, R))} 回")
print(f"{'問題':14s} T  {'腕':7s} {'幾何平均':>8s} 解けた")
keys = []
for r in R:
    k = (r["problem"], r["threads"], r["arm"])
    if k not in keys:
        keys.append(k)
for k in keys:
    rs = [r for r in R if (r["problem"], r["threads"], r["arm"]) == k]
    ts = [r["result"]["time"] if r["result"] and r["result"]["status"] == "optimal" else 60.0 for r in rs]
    print(f"{k[0]:14s} {k[1]}  {k[2]:7s} {statistics.geometric_mean(ts):8.2f} {sum(t < 60 for t in ts)}/{len(ts)}")
