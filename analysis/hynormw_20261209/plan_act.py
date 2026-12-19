"""LCGACT の 4T の計測の分担を作る: python plan_act.py <分担の数> → shards_act.json
親 (利用者の承認) の追加: 腕 def・actc (LCGACT=c)・act (LCGACT=s)、P58 は 4T・種 1,2・60 秒、lcgproof 19 問は 4T・種 1,2・300 秒。
P58 = scipslow の shards_P.json の問題、lcgproof = lcgdup の picked.json。両方に入る問題は両方の条件で回す (結果のファイルが別)。
見積り (1 回の秒): r4t4 (4T・60 秒) の def で解けた時間、それ以外は上限。足し 8 秒。問題ごとの 6 回 (腕 3 × 種 2) を同じ分担で回す。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
P = sorted({x[0] for s in json.loads((WT / "analysis/scipslow_20261119/shards_P.json").read_text())["shards"] for x in s})
L = [x["problem"] for x in json.loads((WT / "analysis/lcgdup_20261208/picked.json").read_text())["picked"]]
t4 = {}
for l in open(WT / "analysis/lcgtree_20261209/res_r4t4.jsonl"):
    r = json.loads(l)
    if r["cfg"] == "def": t4.setdefault(r["problem"], []).append(r["time"] if r["status"] == "optimal" else None)
def est(p, tl):
    v = t4.get(p)
    t = tl if not v or None in v else sum(v) / len(v)
    return 6 * (t + 8)
jobs = [("p", p, est(p, 60)) for p in P] + [("l", p, est(p, 300)) for p in L]
n = int(sys.argv[1])
sh = [[] for _ in range(n)]; load = [0.0] * n
for j in sorted(jobs, key=lambda j: -j[2]):
    k = load.index(min(load)); sh[k].append(j[:2]); load[k] += j[2]
json.dump({"P58": P, "lcgproof": L, "shards": sh, "est_h": [round(x / 3600, 2) for x in load]}, open(D / "shards_act.json", "w"), indent=1)
print(len(P), len(L), "見積り (時間)", [round(x / 3600, 2) for x in load])
