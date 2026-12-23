"""ROWKEEP の戻した行の行方 (HEAD5 の依頼 2026-12-23): noswot・neos5 を rk (既定) で、行ごとの記録 ENOMOTO_MIP_ROWKEEP_TRACE=1
(外した・戻った行を RKT の行で出す。道筋は変えない) と TICKSUM を付けて解く。版は枝の先 b1fc542aa6 (../es_rk)。1T・300 秒・種 3・4。
run3l.py で回し、標準エラーを logs_tr/ に残す。python analysis/rowkeep_20261222/plan_tr.py → shards_tr.json"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent
CFGS = {"rkt_t1": {"ENOMOTO_MIP_ROWKEEP_TRACE": "1", "ENOMOTO_DEBUG_TICKSUM": "1"}}
rows = [[p, "rkt_t1", s, 300, "tr"] for p in ("noswot", "neos5") for s in (3, 4)]
(D / "shards_tr.json").write_text(json.dumps({"build": "b1fc542aa6", "cfgs": CFGS, "shards": [rows]}, indent=1, ensure_ascii=False))
print(len(rows))
