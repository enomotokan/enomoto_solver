"""ROWKEEP の段 2 (HEAD5 の依頼 2026-12-23): off (ENOMOTO_MIP_ROWKEEP=0) と rk (既定) を、P58 の木を使う 29 問 (plan_rb.py の問題から kasai を除く) で、
選びに使っていない種 3・4 で比べる (段 1 で直しの腕はどれも rk と 0.03 以内だったので 2 腕)。版は枝の先 b1fc542aa6 (../es_rk)。300 秒。
1T は GGo5、4T は HsTC。同じ (問題, 種) の 2 腕は続けて解き、腕の順は組ごとに入れ替える。診断 ENOMOTO_DEBUG_TICKSUM=1 (道筋は変えない)。
python analysis/rowkeep_20261222/plan_s2.py → shards_s2_t1.json・shards_s2_t4.json"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent
probs = [r[0] for r in json.loads((D / "shards_rb.json").read_text())["shards"][0] if r[1] == "off_t1" and r[0] != "neos-3627168-kasai"]
DG = {"ENOMOTO_DEBUG_TICKSUM": "1"}
for t in (1, 4):
    CFGS = {f"off_t{t}": {**DG, "ENOMOTO_MIP_ROWKEEP": "0"}, f"rk_t{t}": dict(DG)}
    rows, i = [], 0
    for s in (3, 4):
        for p in probs:
            a = [f"off_t{t}", f"rk_t{t}"] if i % 2 == 0 else [f"rk_t{t}", f"off_t{t}"]
            i += 1
            rows += [[p, c, s, 300, "s2"] for c in a]
    (D / f"shards_s2_t{t}.json").write_text(json.dumps({"build": "b1fc542aa6", "cfgs": CFGS, "shards": [rows]}, indent=1, ensure_ascii=False))
    print(t, len(probs), len(rows))
