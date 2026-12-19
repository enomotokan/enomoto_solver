"""配分の物差しの試作 `ENOMOTO_MIP_LCGTHREAD` の k (13 節) の分担表 shards_k.json を作る: python analysis/lcgdup_20261208/plan_k.py BUILD
- 親の段階の絞り込みに合わせて、まず狙いの数問と P58 の種 1 で粗く見る。
- 狙い: wachplan (c5 で LCG に時間を回しすぎた)・bnatt500 (c5 の大きな勝ちを保つか)・milo-v12-6-r2-40-1・neos-3555904-turama・mas74
  × 種 1・2 × 4T × 300 秒 (集合 proof)。
- 見張り: P58 × 4T × 種 1 × 60 秒 (集合 p58)。k は 4T の役の入れ替え (段 2) でだけ効くので 4T。
- 腕: c5 = ENOMOTO_MIP_LCGCONT=5、c5k = c5 + ENOMOTO_MIP_LCGTHREAD=efizok (既定の efizo に k を足す)。どちらも診断 ENOMOTO_MIP_LCGDUP=1。
- 同じ (問題, 種) の 2 腕は続けて回す。腕の順は問題と種でずらす。分担は 1 つ。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
T = ["wachplan", "bnatt500", "milo-v12-6-r2-40-1", "neos-3555904-turama", "mas74"]
P58 = json.loads((D / "p58.json").read_text())
CF = ["c5_t4", "c5k_t4"]
rows = []
for i, p in enumerate(T):
    for s in (1, 2):
        k = (i + s) % 2
        for c in CF[k:] + CF[:k]:
            rows.append([p, c, s, 300, "proof"])
for i, p in enumerate(P58):
    k = i % 2
    for c in CF[k:] + CF[:k]:
        rows.append([p, c, 1, 60, "p58"])
dg = {"ENOMOTO_MIP_LCGDUP": "1", "ENOMOTO_MIP_LCGCONT": "5"}
cfgs = {"c5_t4": dict(dg), "c5k_t4": {**dg, "ENOMOTO_MIP_LCGTHREAD": "efizok"}}
(D / "shards_k.json").write_text(json.dumps({"build": sys.argv[1], "cfgs": cfgs, "shards": [rows]}, ensure_ascii=False, indent=1))
print(len(rows), "回")
