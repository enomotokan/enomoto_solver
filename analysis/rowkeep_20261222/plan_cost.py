"""試作 ENOMOTO_MIP_ROWKEEP_COST (HEAD5 の依頼 2026-12-23、利用者の了承済み) を off・rk と比べる分担表。版は ../es_draft の c1b99e0d9a (枝の先 d07acd9cef + 試作)。
腕: off = ENOMOTO_MIP_ROWKEEP=0、rk = 既定、cost = ENOMOTO_MIP_ROWKEEP_COST=1。診断 ENOMOTO_DEBUG_TICKSUM=1 (道筋は変えない)。
問題: 段 2 で損の多かった 6 問 (neos5・rout・timtab1・noswot・misc07・qiu) と得の大きい 4 問 (neos-911970・30n20b8・mc11・mik-250-20-75-4)。
1T・300 秒・種 1〜3。同じ (問題, 種) の 3 腕は続けて、腕の順は組ごとに回す。run3l.py で回し、標準エラーを logs_cost/ に残す。
python analysis/rowkeep_20261222/plan_cost.py → shards_cost.json"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent
P = ["neos5", "rout", "timtab1", "noswot", "misc07", "qiu", "neos-911970", "30n20b8", "mc11", "mik-250-20-75-4"]
DG = {"ENOMOTO_DEBUG_TICKSUM": "1"}
CFGS = {"off_t1": {**DG, "ENOMOTO_MIP_ROWKEEP": "0"}, "rk_t1": dict(DG), "cost_t1": {**DG, "ENOMOTO_MIP_ROWKEEP_COST": "1"}}
names = list(CFGS)
rows, i = [], 0
for s in (1, 2, 3):
    for p in P:
        rows += [[p, names[(i + j) % 3], s, 300, "cost"] for j in range(3)]
        i += 1
(D / "shards_cost.json").write_text(json.dumps({"build": "c1b99e0d9a", "cfgs": CFGS, "shards": [rows]}, indent=1, ensure_ascii=False))
print(len(rows))
