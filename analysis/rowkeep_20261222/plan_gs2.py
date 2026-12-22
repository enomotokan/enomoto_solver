"""gs の 39 問で大きく動いた 11 問を、def と rkd (ROWKEEP のつなぐ形 = default_draft.patch を当てた版) で比べる分担表 (HEAD5 の依頼 2026-12-22)。
版 0926b0a8ac。def は /home/user/es_k0 (そのまま)、rkd は /home/user/es_draft (patch を当てた) の build を run3.py の "_PY" で読む。
1T・300 秒・種 1〜3。同じ (問題, 種) の 2 腕は続けて解き、腕の順は (問題, 種) ごとに入れ替える。悪くなった 5 問を先に、種 1 を先に。
python analysis/rowkeep_20261222/plan_gs2.py → shards_gs2.json"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent
CFGS = {"def_t1": {"_PY": "/home/user/es_k0/python"}, "rkd_t1": {"_PY": "/home/user/es_draft/python"}}
WORSE = ["nexp-150-20-8-5", "beasleyC3", "neos-933966", "neos-1171448", "swath3"]
BETTER = ["neos-3627168-kasai", "neos-2978193-inde", "seymour1", "neos-1582420", "satellites2-60-fs", "csched008"]
rows, i = [], 0
for s in (1, 2, 3):
    for p in WORSE + BETTER:
        arms = ["def_t1", "rkd_t1"] if i % 2 == 0 else ["rkd_t1", "def_t1"]
        i += 1
        rows += [[p, a, s, 300, "gs2"] for a in arms]
(D / "shards_gs2.json").write_text(json.dumps({"build": "0926b0a8ac", "cfgs": CFGS, "shards": [rows]}, indent=1, ensure_ascii=False))
print(len(rows))
