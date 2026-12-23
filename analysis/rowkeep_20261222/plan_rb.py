"""ROWKEEP の LP の作り直しの広がりを見る分担表 (HEAD5 の依頼 2026-12-22 の A)。版は枝の先 b1fc542aa6 (ROWKEEP は既定)。
腕: off = ENOMOTO_MIP_ROWKEEP=0 (前の形)、rk = 既定、rkx = 既定 + ENOMOTO_MIP_LU_EXTEND=1 (木のノードの LP で、行の足し外しのとき LU を延ばし・縮める試作)、
offx = ROWKEEP=0 + LU_EXTEND=1。どの腕にも診断 ENOMOTO_MIP_NODEPROF=1・ENOMOTO_DEBUG_TICKSUM=1・ENOMOTO_MIP_ROWSRC_LOG=1 (道筋は変えない) を付ける。
問題: P58 で木を使う (def の種 1 でノード 500 以上の) 28 問 + kasai。1T・120 秒・種 1。同じ問題の 4 腕は続けて、腕の順は問題ごとに回す。
run3l.py で回し、標準エラーを logs_rb/ に残す。python analysis/rowkeep_20261222/plan_rb.py → shards_rb.json"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent
DG = {"ENOMOTO_MIP_NODEPROF": "1", "ENOMOTO_DEBUG_TICKSUM": "1", "ENOMOTO_MIP_ROWSRC_LOG": "1"}
CFGS = {"off_t1": {**DG, "ENOMOTO_MIP_ROWKEEP": "0"}, "rk_t1": dict(DG), "rkx_t1": {**DG, "ENOMOTO_MIP_LU_EXTEND": "1"},
        "offx_t1": {**DG, "ENOMOTO_MIP_ROWKEEP": "0", "ENOMOTO_MIP_LU_EXTEND": "1"}}
R = {}
for l in (D / "res_p58_Jhri.jsonl").read_text().splitlines():
    e = json.loads(l)
    if e["cfg"] == "def_t1": R[e["problem"]] = e["result"]["nodes"]
probs = sorted(p for p, n in R.items() if n >= 500) + ["neos-3627168-kasai"]
arms = list(CFGS)
rows = []
for i, p in enumerate(probs):
    rows += [[p, arms[(i + j) % 4], 1, 120, "rb"] for j in range(4)]
(D / "shards_rb.json").write_text(json.dumps({"build": "b1fc542aa6", "cfgs": CFGS, "shards": [rows]}, indent=1, ensure_ascii=False))
print(len(probs), len(rows))
