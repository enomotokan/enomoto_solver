"""粗い見: 連続列の締めの規則 (幅の 30% 以上だけ採る、ENOMOTO_T_MIP_S3PROP_CONT_FRAC) が大 M の順序の式に効いているか。
順序の型 (prec) の大 M の行が多い 12 問 × {def (既定), cf0 (ENOMOTO_T_MIP_S3PROP_CONT_FRAC=0: 連続列も細かい締めを採る)} × 1T × 種 1 × 60 秒。
python analysis/bigm_20261209/plan_cf.py <build> → shards_cf.json。回し方: python analysis/lcgdup_20261208/run_c4.py 0 analysis/bigm_20261209/shards_cf.json analysis/bigm_20261209/res_cf.jsonl"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
PS = ["neos-1456979", "supportcase26", "glass4", "neos-3004026-krka", "neos-4338804-snowy", "neos-3046615-murg", "traininstance2",
      "traininstance6", "supportcase33", "fhnw-binpack4-48", "graphdraw-domain", "neos-5107597-kakapo"]
cfgs = {"def_t1": {}, "cf0_t1": {"ENOMOTO_T_MIP_S3PROP_CONT_FRAC": "0"}}
if __name__ == "__main__":
    rows = [[p, c, 1, 60, "prec"] for p in PS for c in cfgs]
    (D / "shards_cf.json").write_text(json.dumps({"build": sys.argv[1], "cfgs": cfgs, "shards": [rows]}, ensure_ascii=False, indent=1))
