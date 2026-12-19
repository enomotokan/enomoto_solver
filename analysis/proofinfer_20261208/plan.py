"""分担表 shards.json を作る: python analysis/proofinfer_20261208/plan.py BUILD
- 問題: analysis/lcgproof_20261207 の本計測 (既定 4T、種 1・2) で、証明 (最適解が出た時刻から終わりまで) の秒が長い 11 問。
  最適解に着かなかった milo-v12-6-r2-40-1 (証明の秒が決まらない) と、証明が 15 秒未満の問題は外した。
- 腕 (4T、種 1・2、300 秒): def と、推論の強化を 1 つずつ、全部入り。
- 同じ (問題, 種) の 7 腕は続けて回し、腕の順は問題ごとにずらす。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
PROBS = ["assign1-5-8", "glass-sc", "neos-3555904-turama", "net12", "wachplan", "mas74", "bnatt500", "neos5", "neos-2978193-inde", "chromaticindex1024-7", "ns1208400"]
ONE = {"tpool": {"ENOMOTO_MIP_TPOOL": "1"}, "lift": {"ENOMOTO_MIP_LIFTEXPL": "tlc"}, "clsimp": {"ENOMOTO_MIP_CLSIMP": "1"},
       "scceq": {"ENOMOTO_MIP_SCCEQ": "1"}, "linlearn": {"ENOMOTO_MIP_LINLEARN": "1o"}}
ALL = {}
for e in ONE.values(): ALL.update(e)
ARMS = {"def": {}, **ONE, "all": ALL}
NAMES = list(ARMS)
CFGS = {f"{n}_t4": dict(e) for n, e in ARMS.items()}
sh = []
for s in (1, 2):
    for i, p in enumerate(PROBS):
        k = (i + s) % len(NAMES)
        for n in NAMES[k:] + NAMES[:k]:
            sh.append([p, f"{n}_t4", s, 300, "proof"])
(D / "shards.json").write_text(json.dumps({"build": sys.argv[1], "cfgs": CFGS, "shards": [sh]}, ensure_ascii=False, indent=1))
print(len(sh), "回")
