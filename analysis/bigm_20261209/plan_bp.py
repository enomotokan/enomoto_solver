"""試作 (i) ENOMOTO_MIP_BIGMPROP の粗い見: 順序の型の 12 問 (plan_cf.py と同じ) × {def, y (=y), yc (=yc)} × 1T × 種 1 × 60 秒。
python analysis/bigm_20261209/plan_bp.py <build> → shards_bp.json。回し方: python analysis/bigm_20261209/run.py 0 analysis/bigm_20261209/shards_bp.json analysis/bigm_20261209/res_bp.jsonl"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D))
from plan_cf import PS  # noqa: E402
cfgs = {"def_t1": {}, "y_t1": {"ENOMOTO_MIP_BIGMPROP": "y"}, "yc_t1": {"ENOMOTO_MIP_BIGMPROP": "yc"}}
rows = [[p, c, 1, 60, "prec"] for p in PS for c in cfgs]
(D / "shards_bp.json").write_text(json.dumps({"build": sys.argv[1], "cfgs": cfgs, "shards": [rows]}, ensure_ascii=False, indent=1))
