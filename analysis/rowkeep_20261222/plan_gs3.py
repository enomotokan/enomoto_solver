"""gs2 の続き (HEAD5 の依頼 2026-12-22): neos-933966 を def/rkd で 1T 種 4〜8 と 4T 種 1〜3、kasai を 1T 種 1〜3 で区間計時つき
(ENOMOTO_MIP_NODEPROF=1・ENOMOTO_DEBUG_TICKSUM=1、どちらも道筋は変えない) で解き直す分担表。版 0926b0a8ac (def は ../es_k0、rkd は ../es_draft)。
300 秒。同じ (問題, 種, スレッド) の 2 腕は続けて解き、腕の順は組ごとに入れ替える。run3l.py で回し、標準エラーを logs_gs3/ に残す。
python analysis/rowkeep_20261222/plan_gs3.py → shards_gs3.json"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent
K0, DR = {"_PY": "/home/user/es_k0/python"}, {"_PY": "/home/user/es_draft/python"}
PROF = {"ENOMOTO_MIP_NODEPROF": "1", "ENOMOTO_DEBUG_TICKSUM": "1"}
CFGS = {"def_t1": K0, "rkd_t1": DR, "def_t4": K0, "rkd_t4": DR, "defp_t1": {**K0, **PROF}, "rkdp_t1": {**DR, **PROF}}
rows, i = [], 0
for p, arms, seeds in (("neos-933966", ("def_t1", "rkd_t1"), range(4, 9)), ("neos-933966", ("def_t4", "rkd_t4"), range(1, 4)),
                       ("neos-3627168-kasai", ("defp_t1", "rkdp_t1"), range(1, 4))):
    for s in seeds:
        a = list(arms) if i % 2 == 0 else list(arms)[::-1]
        i += 1
        rows += [[p, c, s, 300, "gs3"] for c in a]
(D / "shards_gs3.json").write_text(json.dumps({"build": "0926b0a8ac", "cfgs": CFGS, "shards": [rows]}, indent=1, ensure_ascii=False))
print(len(rows))
