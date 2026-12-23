"""ROWKEEP の直し (i) 外す側の費用 R (文字 r) と (i') 分離で戻った行も c̄ に入れる (文字 c) を、rk・off・LU_EXTEND と比べる分担表
(HEAD5 の依頼 2026-12-23)。版は ../es_draft (枝の先 + r・c の試作、build は BUILD の commit に合わせる)。
腕: off = ENOMOTO_MIP_ROWKEEP=0、rk = 既定、rkr = ROWKEEP=1r、rkc = 1c、rkrc = 1rc、rkx = 既定 + ENOMOTO_MIP_LU_EXTEND=1。
問題: rb で 4 腕とも 120 秒で解けた 16 問。1T・4T × 種 1・2、120 秒。同じ (問題, 種, スレッド) の腕は続けて、腕の順は組ごとに回す。
python analysis/rowkeep_20261222/plan_ri.py <build> → shards_ri.json"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
R = {}
for l in (D / "res_rb_GGo5.jsonl").read_text().splitlines():
    e = json.loads(l); R.setdefault(e["problem"], {})[e["cfg"]] = e["result"]["status"]
probs = sorted(p for p, v in R.items() if all(v.get(c) == "optimal" for c in ("off_t1", "rk_t1", "rkx_t1", "offx_t1")))
ARMS = {"off": {"ENOMOTO_MIP_ROWKEEP": "0"}, "rk": {}, "rkr": {"ENOMOTO_MIP_ROWKEEP": "1r"}, "rkc": {"ENOMOTO_MIP_ROWKEEP": "1c"},
        "rkrc": {"ENOMOTO_MIP_ROWKEEP": "1rc"}, "rkx": {"ENOMOTO_MIP_LU_EXTEND": "1"}}
CFGS = {f"{a}_t{t}": dict(v) for t in (1, 4) for a, v in ARMS.items()}
rows, i = [], 0
names = list(ARMS)
for t in (1, 4):
    for s in (1, 2):
        for p in probs:
            for j in range(len(names)):
                rows.append([p, f"{names[(i + j) % len(names)]}_t{t}", s, 120, "ri"])
            i += 1
(D / "shards_ri.json").write_text(json.dumps({"build": sys.argv[1], "cfgs": CFGS, "shards": [rows]}, indent=1, ensure_ascii=False))
print(len(probs), probs, len(rows))
