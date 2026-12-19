"""段 1 の分担表 shards1.json を作る: python analysis/cube_20261209/plan1.py BUILD
- 腕: def (既定) と cube (`ENOMOTO_MIP_CUBE=1`)。4T、種 1・2、300 秒。
- 問題: 段 0 で証明の段に入った 6 問 (net12・noswot・ns1208400 はこの版では数秒で解けるので外す)。
- 同じ (問題, 種) の 2 腕は続けて回し、腕の順は問題ごとに入れ替える。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
PROBS = ["bnatt500", "wachplan", "neos-2978193-inde", "neos-3555904-turama", "mas74", "assign1-5-8"]
CFGS = {"def_t4": {}, "cube_t4": {"ENOMOTO_MIP_CUBE": "1"}}
sh = []
for s in (1, 2):
    for i, p in enumerate(PROBS):
        arms = ["def_t4", "cube_t4"] if (i + s) % 2 == 0 else ["cube_t4", "def_t4"]
        sh += [[p, a, s, 300, "cube1"] for a in arms]
(D / "shards1.json").write_text(json.dumps({"build": sys.argv[1], "cfgs": CFGS, "shards": [sh]}, ensure_ascii=False, indent=1))
print(len(sh), "回")
