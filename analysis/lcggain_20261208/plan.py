"""分担表 shards.json を作る: python analysis/lcggain_20261208/plan.py BUILD
- 本計測: analysis/lcgproof_20261207 と同じ 19 問 (picked.json) × {def, g} × 4 スレッド × 種 1・2、300 秒 (集合 proof)。
- 見張り: P58 (p58.json、analysis/bigbound_20261207 の runp58.cmd の 58 問) × {def, g} × 4 スレッド × 種 1、60 秒 (集合 p58)。
- 腕: def = 既定 (LCGTHREAD は efizo)、g = ENOMOTO_MIP_LCGTHREAD=efizog (成果の物差しを同じにする文字 g を足す)。
- 同じ (問題, 種) の 2 腕は続けて回す (同じ機械)。腕の順は問題ごとに入れ替える。分担は 1 つ (J4XT で回す)。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
P = [p["problem"] for p in json.loads((D / "picked.json").read_text())["picked"]]
P58 = json.loads((D / "p58.json").read_text())
CF = ["def_t4", "g_t4"]
rows = []
for i, p in enumerate(P):
    for s in (1, 2):
        for c in (CF if (i + s) % 2 == 0 else CF[::-1]):
            rows.append([p, c, s, 300, "proof"])
for i, p in enumerate(P58):
    for c in (CF if i % 2 == 0 else CF[::-1]):
        rows.append([p, c, 1, 60, "p58"])
cfgs = {"def_t4": {}, "g_t4": {"ENOMOTO_MIP_LCGTHREAD": "efizog"}}
(D / "shards.json").write_text(json.dumps({"build": sys.argv[1], "cfgs": cfgs, "shards": [rows]}, ensure_ascii=False, indent=1))
print(len(rows), "回")
