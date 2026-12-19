"""BIGMCYC=2c の 2 段目の分担表: python analysis/bigm_20261209/plan_cs2.py <build>
- shards_cs4.json: 順序の型の 12 問 (plan_cf.py) × {def_t4, c2_t4} × 4T × 種 1〜3 × 60 秒 (この台)
- shards_p58cs.json: P58 × {def_t1, c2_t1} × 1T × 種 1 × 60 秒 (手伝いの台。同じ (問題, 種) の 2 腕は同じ台で)
回し方: python analysis/bigm_20261209/run.py 0 analysis/bigm_20261209/shards_cs4.json analysis/bigm_20261209/res_cs4.jsonl
        python analysis/bigm_20261209/run.py 0 analysis/bigm_20261209/shards_p58cs.json analysis/bigm_20261209/res_p58cs.jsonl"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(D))
from plan_cf import PS  # noqa: E402
b = sys.argv[1]
c4 = {"def_t4": {}, "c2_t4": {"ENOMOTO_MIP_BIGMCYC": "2c"}}
rows = [[p, c, s, 60, "prec"] for s in (1, 2, 3) for p in PS for c in c4]
(D / "shards_cs4.json").write_text(json.dumps({"build": b, "cfgs": c4, "shards": [rows]}, ensure_ascii=False, indent=1))
P = sorted({x[0] for s in json.loads((WT / "analysis/scipslow_20261119/shards_P.json").read_text())["shards"] for x in s})
c1 = {"def_t1": {}, "c2_t1": {"ENOMOTO_MIP_BIGMCYC": "2c"}}
rows = [[p, c, 1, 60, "p58"] for p in P for c in c1]
(D / "shards_p58cs.json").write_text(json.dumps({"build": b, "cfgs": c1, "shards": [rows]}, ensure_ascii=False, indent=1))
print(len(P), "P58 problems")
