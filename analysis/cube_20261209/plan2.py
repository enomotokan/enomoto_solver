"""段 1 の追い (揺れの確かめ) の分担表 shards2.json を作る: python analysis/cube_20261209/plan2.py BUILD
- 段 1 で依頼 0 の mas74 が cube で 3〜7 割遅く、wachplan の種 2 も cube で解けなかった。4T の揺れか cube の副作用かを見る。
- 腕: def (既定) と cube (`ENOMOTO_MIP_CUBE=1`)。4T、300 秒。mas74 は種 3〜6、wachplan は種 3・4。
- 同じ (問題, 種) の 2 腕は続けて回し、腕の順は種ごとに入れ替える。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
CFGS = {"def_t4": {}, "cube_t4": {"ENOMOTO_MIP_CUBE": "1"}}
sh = []
for p, seeds in (("mas74", (3, 4, 5, 6)), ("wachplan", (3, 4))):
    for s in seeds:
        arms = ["def_t4", "cube_t4"] if s % 2 == 0 else ["cube_t4", "def_t4"]
        sh += [[p, a, s, 300, "cube2"] for a in arms]
(D / "shards2.json").write_text(json.dumps({"build": sys.argv[1], "cfgs": CFGS, "shards": [sh]}, ensure_ascii=False, indent=1))
print(len(sh), "回")
