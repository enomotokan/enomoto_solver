"""試作 ENOMOTO_MIP_BIGMCYC の `c` (節をカットの分離で足す) の粗い見: 順序の型の 12 問 × {def, c (BIGMCYC=c), c2 (BIGMCYC=2c: 2 つの節は行、
3 つの節は分離)} × 1T × 種 1 × 60 秒。python analysis/bigm_20261209/plan_cs.py <build> → shards_cs.json。
回し方: python analysis/bigm_20261209/run.py 0 analysis/bigm_20261209/shards_cs.json analysis/bigm_20261209/res_cs.jsonl"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D))
from plan_cf import PS  # noqa: E402
cfgs = {"def_t1": {}, "c_t1": {"ENOMOTO_MIP_BIGMCYC": "c"}, "c2_t1": {"ENOMOTO_MIP_BIGMCYC": "2c"}}
rows = [[p, c, 1, 60, "prec"] for p in PS for c in cfgs]
(D / "shards_cs.json").write_text(json.dumps({"build": sys.argv[1], "cfgs": cfgs, "shards": [rows]}, ensure_ascii=False, indent=1))
