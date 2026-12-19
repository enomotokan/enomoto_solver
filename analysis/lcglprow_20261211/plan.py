"""LCGLPROW (RCROW の文字) の計測の分担を作る: python plan.py <分担の数> → shards.json
親の依頼 (利用者の承認、2026-12-11、案 B): 今の先端で def・rc (RCROW=1、前からの形)・rcre (RCROW=re、根の LP だけ + 木の根のノード) を比べる。
- l: lcgproof 19 問 (analysis/lcgproof_20261207/picked.json)、1T・4T、種 1・2、300 秒
- s: analysis/lcg_20261202 の 30 節の 10 問、1T、種 1・2、300 秒
- p: P58 (analysis/scipslow_20261119/shards_P.json)、1T・4T、種 1〜3、60 秒
仕事の単位は (組, 問題, スレッド) で、その種と 3 つの腕を全部同じ分担で続けて回す。
見積り (1 回の秒): 前の計測の def の平均 (l は analysis/rcrow_20261208/res.jsonl、p は analysis/lcgtree_20261209/res_a*_p.jsonl の 4T)。
1T は 4T の 2 倍 (上限まで)。s と前の記録のないものは上限。足し 8 秒。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
P = sorted({x[0] for s in json.loads((WT / "analysis/scipslow_20261119/shards_P.json").read_text())["shards"] for x in s})
L = [x["problem"] for x in json.loads((WT / "analysis/lcgproof_20261207/picked.json").read_text())["picked"]]
S = ["sct2", "tr12-30", "reblock115", "bppc4-08", "mas74", "assign1-5-8", "glass-sc", "neos-3627168-kasai", "supportcase26", "neos-2657525-crna"]
prev = {}
for l in open(WT / "analysis/rcrow_20261208/res.jsonl"):
    r = json.loads(l)
    if r["cfg"].startswith("def_"): prev.setdefault(("l", r["problem"], int(r["threads"])), []).append(r["result"].get("time") or 300)
for f in sorted((WT / "analysis/lcgtree_20261209").glob("res_a?_p.jsonl")):
    for l in open(f):
        r = json.loads(l)
        if r["cfg"] == "def": prev.setdefault(("p", r["problem"], 4), []).append(r["time"])
def est(st, p, th, tl, ns):
    v = prev.get((st, p, th)) or ([min(2 * x, tl) for x in prev[(st, p, 4)]] if th == 1 and (st, p, 4) in prev else None)
    t = sum(v) / len(v) if v else tl
    return 3 * ns * (t + 8)
SETS = {"l": (L, [1, 4], [1, 2], 300), "s": (S, [1], [1, 2], 300), "p": (P, [1, 4], [1, 2, 3], 60)}
jobs = [(st, p, th, est(st, p, th, tl, len(sd))) for st, (ps, ths, sd, tl) in SETS.items() for p in ps for th in ths]
n = int(sys.argv[1])
sh = [[] for _ in range(n)]; load = [0.0] * n
for j in sorted(jobs, key=lambda j: -j[3]):
    k = load.index(min(load)); sh[k].append(j[:3]); load[k] += j[3]
json.dump({"sets": {k: {"probs": v[0], "threads": v[1], "seeds": v[2], "tl": v[3]} for k, v in SETS.items()}, "shards": sh,
           "est_h": [round(x / 3600, 2) for x in load]}, open(D / "shards.json", "w"), indent=1)
print(len(P), len(L), len(S), "見積り (時間)", [round(x / 3600, 2) for x in load], "計", round(sum(load) / 3600, 1))
