"""LCGCONT の形 4 の分担表 shards_c4.json を作る: python analysis/lcgdup_20261208/plan_c4.py BUILD
- 本計測: 19 問 (picked.json) × {def, c1, c4} × 4 スレッド × 種 1・2、300 秒 (集合 proof)。
- 見張り: P58 (p58.json) × {def, c1, c4} × 4 スレッド × 種 1、60 秒 (集合 p58)。
- 腕: def = 既定、c1 = ENOMOTO_MIP_LCGCONT=1 (決定を打ち消す節)、c4 = ENOMOTO_MIP_LCGCONT=4 (整数列の UIP まで遡る)。
  どの腕にも診断 ENOMOTO_MIP_LCGDUP=1 (学び直しの数・学んだ節の長さと LBD を数える。道筋は変えない) を付ける。
- 同じ (問題, 種) の腕は続けて回す (同じ機械)。腕の順は問題ごとにずらす。分担は 1 つ。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
P = [p["problem"] for p in json.loads((D / "picked.json").read_text())["picked"]]
P58 = json.loads((D / "p58.json").read_text())
CF = ["def_t4", "c1_t4", "c4_t4"]
rows = []
for i, p in enumerate(P):
    for s in (1, 2):
        k = (i + s) % 3
        for c in CF[k:] + CF[:k]:
            rows.append([p, c, s, 300, "proof"])
for i, p in enumerate(P58):
    k = i % 3
    for c in CF[k:] + CF[:k]:
        rows.append([p, c, 1, 60, "p58"])
dg = {"ENOMOTO_MIP_LCGDUP": "1"}
cfgs = {"def_t4": dict(dg), "c1_t4": {**dg, "ENOMOTO_MIP_LCGCONT": "1"}, "c4_t4": {**dg, "ENOMOTO_MIP_LCGCONT": "4"}}
(D / "shards_c4.json").write_text(json.dumps({"build": sys.argv[1], "cfgs": cfgs, "shards": [rows]}, ensure_ascii=False, indent=1))
print(len(rows), "回")
