"""分担表 shards.json を作る: python analysis/cube_20261209/plan.py BUILD
- 段 0 (PLAN.md の 1 節): 診断 ENOMOTO_MIP_CUBEDIAG だけを入れた 1 腕 (道筋は既定のまま。LCGCONT も既定)。
- 問題: analysis/lcgproof_20261207 の 6.4 節の候補 6 問と、向かない見込みの対照 3 問。
- 4T、種 1・2、300 秒。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
PROBS = ["bnatt500", "net12", "noswot", "neos-2978193-inde", "wachplan", "ns1208400", "mas74", "assign1-5-8", "neos-3555904-turama"]
CFGS = {"cubediag_t4": {"ENOMOTO_MIP_CUBEDIAG": "1"}}
sh = [[p, "cubediag_t4", s, 300, "cube"] for s in (1, 2) for p in PROBS]
(D / "shards.json").write_text(json.dumps({"build": sys.argv[1], "cfgs": CFGS, "shards": [sh]}, ensure_ascii=False, indent=1))
print(len(sh), "回")
