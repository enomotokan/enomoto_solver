"""LCGCONT の形 4・形 5 の分担表 (種 3 を足す) shards_c5.json を作る: python analysis/lcgdup_20261208/plan_c5.py BUILD
- 本計測: 19 問 (picked.json) × {def, c4, c5} × 4 スレッド × 種 1〜3、300 秒 (集合 proof)。
- 見張り: P58 (p58.json) × {def, c4, c5} × 4 スレッド × 種 1〜3、60 秒 (集合 p58)。
- 腕: def = 既定、c4 = ENOMOTO_MIP_LCGCONT=4 (整数列の UIP まで遡る)、c5 = ENOMOTO_MIP_LCGCONT=5 (c4 + 浅い段の文字の再帰の縮約)。
  どの腕にも診断 ENOMOTO_MIP_LCGDUP=1 (学び直しの数・学んだ節の長さと LBD を数える。道筋は変えない) を付ける。
- 見張りは種ごとに 58 問を一巡する (途中で止めても種 1 がそろう)。同じ (問題, 種) の腕は続けて回す (同じ機械)。腕の順は問題ごとにずらす。分担は 1 つ。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
P = [p["problem"] for p in json.loads((D / "picked.json").read_text())["picked"]]
P58 = json.loads((D / "p58.json").read_text())
CF = ["def_t4", "c4_t4", "c5_t4"]
rows = []
for i, p in enumerate(P):
    for s in (1, 2, 3):
        k = (i + s) % 3
        for c in CF[k:] + CF[:k]:
            rows.append([p, c, s, 300, "proof"])
for s in (1, 2, 3):
    for i, p in enumerate(P58):
        k = (i + s) % 3
        for c in CF[k:] + CF[:k]:
            rows.append([p, c, s, 60, "p58"])
dg = {"ENOMOTO_MIP_LCGDUP": "1"}
cfgs = {"def_t4": dict(dg), "c4_t4": {**dg, "ENOMOTO_MIP_LCGCONT": "4"}, "c5_t4": {**dg, "ENOMOTO_MIP_LCGCONT": "5"}}
(D / "shards_c5.json").write_text(json.dumps({"build": sys.argv[1], "cfgs": cfgs, "shards": [rows]}, ensure_ascii=False, indent=1))
print(len(rows), "回")
