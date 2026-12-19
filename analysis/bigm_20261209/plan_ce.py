"""BIGMCYC の e (節の分離を成果と手間で止める、README の 10 節) の分担表: python analysis/bigm_20261209/plan_ce.py <build>
- shards_ce4.json: 順序の型の 12 問 (plan_cf.py) × {def_t4, c2_t4, ce2_t4 (2ce), ce_t4 (ce)} × 4T × 種 1〜3 × 60 秒 (この台、1 分担)
- shards_p58ce.json: P58 × {def_t1, c2_t1, ce2_t1, ce_t1} × 1T × 種 1 × 60 秒 (手伝いの台 2 つ。問題で 2 つに分け、同じ (問題, 種) の腕は同じ台で)
回し方: python analysis/bigm_20261209/run.py 0 analysis/bigm_20261209/shards_ce4.json analysis/bigm_20261209/res_ce4.jsonl
        python analysis/bigm_20261209/run.py K analysis/bigm_20261209/shards_p58ce.json analysis/bigm_20261209/res_p58ce_sK.jsonl (K = 0, 1)"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(D))
from plan_cf import PS  # noqa: E402
b = sys.argv[1]
arms = {"def": {}, "c2": {"ENOMOTO_MIP_BIGMCYC": "2c"}, "ce2": {"ENOMOTO_MIP_BIGMCYC": "2ce"}, "ce": {"ENOMOTO_MIP_BIGMCYC": "ce"}}
c4 = {f"{k}_t4": v for k, v in arms.items()}
rows = [[p, c, s, 60, "prec"] for s in (1, 2, 3) for p in PS for c in c4]
(D / "shards_ce4.json").write_text(json.dumps({"build": b, "cfgs": c4, "shards": [rows]}, ensure_ascii=False, indent=1))
P = sorted({x[0] for s in json.loads((WT / "analysis/scipslow_20261119/shards_P.json").read_text())["shards"] for x in s})
c1 = {f"{k}_t1": v for k, v in arms.items()}
sh = [[[p, c, 1, 60, "p58"] for p in P[k::2] for c in c1] for k in (0, 1)]
(D / "shards_p58ce.json").write_text(json.dumps({"build": b, "cfgs": c1, "shards": sh}, ensure_ascii=False, indent=1))
print(len(rows), "rows (12 問)", [len(s) for s in sh], "rows (P58)")
