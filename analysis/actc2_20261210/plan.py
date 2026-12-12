"""LCGACT actc の確かめ直しの分担を作る: python plan.py <分担の数> → shards.json
親の依頼 (利用者の承認、2026-12-10): 今の先端の既定の上で def と actc (LCGACT=c) を比べる。
- 4T: lcgproof 19 問 (lcgdup の picked.json) 300 秒 種 1〜6、P58 (scipslow の shards_P.json) 60 秒 種 1〜3。
- 1T: lcgproof 300 秒 種 1〜3、P58 60 秒 種 1〜3。
仕事の単位は (組, 問題, スレッド) で、その種と 2 つの腕を全部同じ分担で回す。
見積り (1 回の秒): 前回の 4T の計測 (analysis/lcgtree_20261209/res_a*_{p,l}.jsonl、def・actc) の平均。1T は 4T の 2 倍 (上限まで)。足し 8 秒。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
P = sorted({x[0] for s in json.loads((WT / "analysis/scipslow_20261119/shards_P.json").read_text())["shards"] for x in s})
L = [x["problem"] for x in json.loads((WT / "analysis/lcgdup_20261208/picked.json").read_text())["picked"]]
prev = {}
for suf in ("p", "l"):
    for f in sorted((WT / "analysis/lcgtree_20261209").glob(f"res_a?_{suf}.jsonl")):
        for l in open(f):
            r = json.loads(l)
            if r["cfg"] in ("def", "actc"): prev.setdefault((suf, r["problem"]), []).append(r["time"])
def est(suf, p, th, tl, ns):
    v = prev.get((suf, p))
    t = sum(v) / len(v) if v else tl
    if th == 1: t = min(2 * t, tl)
    return 2 * ns * (t + 8)
jobs = [("p", p, 4, est("p", p, 4, 60, 3)) for p in P] + [("l", p, 4, est("l", p, 4, 300, 6)) for p in L] \
     + [("p", p, 1, est("p", p, 1, 60, 3)) for p in P] + [("l", p, 1, est("l", p, 1, 300, 3)) for p in L]
n = int(sys.argv[1])
sh = [[] for _ in range(n)]; load = [0.0] * n
for j in sorted(jobs, key=lambda j: -j[3]):
    k = load.index(min(load)); sh[k].append(j[:3]); load[k] += j[3]
json.dump({"P58": P, "lcgproof": L, "shards": sh, "est_h": [round(x / 3600, 2) for x in load]}, open(D / "shards.json", "w"), indent=1)
print(len(P), len(L), "見積り (時間)", [round(x / 3600, 2) for x in load], "計", round(sum(load) / 3600, 1))
