"""ROWKEEP の直しの段 1 (HEAD5 の依頼 2026-12-23): (i') 分離で戻った行も c̄ に入れる (文字 c) を本命に、(i) 外す側の費用 R (文字 r)・LU_EXTEND を重ねた形を
off・rk と比べる。版は ../es_draft (枝の先 + r・c の試作)。
腕: off = ENOMOTO_MIP_ROWKEEP=0、rk = 既定、rkc = 1c、rkrc = 1rc、rkrcx = 1rc + ENOMOTO_MIP_LU_EXTEND=1。診断 ENOMOTO_DEBUG_TICKSUM=1 (道筋は変えない)。
問題: 遅れの出た 7 問 + ROWKEEP の得の大きい 6 問。1T・300 秒・種 1・2。同じ (問題, 種) の 5 腕は続けて、腕の順は組ごとに回す。
python analysis/rowkeep_20261222/plan_s1.py <build> → shards_s1.json"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
SLOW = ["timtab1", "noswot", "rout", "neos-3627168-kasai", "eil33-2", "30n20b8", "neos-933966"]
GAIN = ["mik-250-20-75-4", "neos-911970", "roll3000", "mc11", "rococoC10-001000", "neos-2978193-inde"]
DG = {"ENOMOTO_DEBUG_TICKSUM": "1"}
ARMS = {"off": {"ENOMOTO_MIP_ROWKEEP": "0"}, "rk": {}, "rkc": {"ENOMOTO_MIP_ROWKEEP": "1c"}, "rkrc": {"ENOMOTO_MIP_ROWKEEP": "1rc"},
        "rkrcx": {"ENOMOTO_MIP_ROWKEEP": "1rc", "ENOMOTO_MIP_LU_EXTEND": "1"}}
CFGS = {f"{a}_t1": {**DG, **v} for a, v in ARMS.items()}
names = list(ARMS)
rows, i = [], 0
for s in (1, 2):
    for p in SLOW + GAIN:
        rows += [[p, f"{names[(i + j) % 5]}_t1", s, 300, "s1"] for j in range(5)]
        i += 1
(D / "shards_s1.json").write_text(json.dumps({"build": sys.argv[1], "cfgs": CFGS, "shards": [rows]}, indent=1, ensure_ascii=False))
print(len(rows))
