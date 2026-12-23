"""timtab1・rout・noswot を off (ENOMOTO_MIP_ROWKEEP=0) と rk (既定) で種 1〜3 (1T・300 秒) で解き、1 反復の重さの分とノード・反復が増えた分を
秒に分ける分担表 (HEAD5 の依頼 2026-12-23)。版は枝の先 b1fc542aa (../es_rk)。診断 NODEPROF・TICKSUM・ROWSRC_LOG・REBUILD_DIAG (道筋は変えない)。
run3l.py で回し、標準エラーを logs_tn/ に残す。python analysis/rowkeep_20261222/plan_tn.py → shards_tn.json"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent
DG = {"ENOMOTO_MIP_NODEPROF": "1", "ENOMOTO_DEBUG_TICKSUM": "1", "ENOMOTO_MIP_ROWSRC_LOG": "1", "ENOMOTO_MIP_REBUILD_DIAG": "1"}
CFGS = {"off_t1": {**DG, "ENOMOTO_MIP_ROWKEEP": "0"}, "rk_t1": dict(DG)}
rows, i = [], 0
for s in (1, 2, 3):
    for p in ("timtab1", "rout", "noswot"):
        a = ["off_t1", "rk_t1"] if i % 2 == 0 else ["rk_t1", "off_t1"]
        i += 1
        rows += [[p, c, s, 300, "tn"] for c in a]
(D / "shards_tn.json").write_text(json.dumps({"build": "b1fc542aa6", "cfgs": CFGS, "shards": [rows]}, indent=1, ensure_ascii=False))
print(len(rows))
