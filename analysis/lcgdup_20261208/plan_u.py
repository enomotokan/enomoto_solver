"""文字 u の分担表 shards_u.json を作る: python analysis/lcgdup_20261208/plan_u.py BUILD
- 本計測: 19 問 (picked.json) × {def, g, gu} × 4 スレッド × 種 1・2、300 秒 (集合 proof)。
- 見張り: P58 (p58.json) × {def, gu} × 4 スレッド × 種 1、60 秒 (集合 p58)。
- 腕: def = 既定 (LCGTHREAD は efizo)、g = ENOMOTO_MIP_LCGTHREAD=efizog (lcggain の物差し、節の重みの和)、
  gu = efizogu (u: 節の重みを和集合の見積りの増分で数える)。
- 同じ (問題, 種) の腕は続けて回す (同じ機械)。腕の順は問題ごとにずらす。分担は 1 つ。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
P = [p["problem"] for p in json.loads((D / "picked.json").read_text())["picked"]]
P58 = json.loads((D / "p58.json").read_text())
CF = ["def_t4", "g_t4", "gu_t4"]
rows = []
for i, p in enumerate(P):
    for s in (1, 2):
        k = (i + s) % 3
        for c in CF[k:] + CF[:k]:
            rows.append([p, c, s, 300, "proof"])
for i, p in enumerate(P58):
    for c in (["def_t4", "gu_t4"] if i % 2 == 0 else ["gu_t4", "def_t4"]):
        rows.append([p, c, 1, 60, "p58"])
cfgs = {"def_t4": {}, "g_t4": {"ENOMOTO_MIP_LCGTHREAD": "efizog"}, "gu_t4": {"ENOMOTO_MIP_LCGTHREAD": "efizogu"}}
(D / "shards_u.json").write_text(json.dumps({"build": sys.argv[1], "cfgs": cfgs, "shards": [rows]}, ensure_ascii=False, indent=1))
print(len(rows), "回")
