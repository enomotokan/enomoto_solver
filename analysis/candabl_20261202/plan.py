"""candabl の計画を作る: python plan.py → plan.json ({"shards": [[[問題, 設定, 種, 秒], ...]]}、分担 1 つ)。
rel240 の §8 (summ_before.txt) で cand が def より大きく遅れた・def だけ解けた・cand だけ解けた (問題, スレッド) を、
10 設定 (cfg.py の NAMES) で回す。安いものから: cbs-cta 4T は種 1〜3、ほかはまず種 1 (600 秒)。
同じ (問題, スレッド, 種) の 10 設定は続けて回す (台の調子の揺れを組の中でそろえる)。"""
import json
from pathlib import Path
from cfg import NAMES
TL = 600
CASES = [  # (問題, スレッド, 種): rel240 での def → cand (秒、t は時間切れ)
    ("cbs-cta", "t4", 1),              # 55.6 → 186.2 (v021 2.7)
    ("cbs-cta", "t4", 2),
    ("cbs-cta", "t4", 3),
    ("neos-4738912-atrato", "t4", 1),  # 106.7 → 585.8 (v021 63.5)
    ("ns1830653", "t1", 1),            # 318.9 → t
    ("neos-4738912-atrato", "t1", 1),  # 356.5 → t
    ("gmu-35-40", "t1", 1),            # 503.3 → t
    ("netdiversion", "t1", 1),         # 528.8 → t
    ("CMS750_4", "t4", 1),             # t → 160.6
    ("chromaticindex512-7", "t4", 1),  # t → 157.6
    ("wachplan", "t4", 1),             # t → 192.6
    ("gen-ip054", "t4", 1),            # t → 247.6
    ("netdiversion", "t4", 1),         # t (602.2) → 522.0
]
rows = [[p, f"{n}_{th}", s, TL] for p, th, s in CASES for n in NAMES]
Path(__file__).with_name("plan.json").write_text(json.dumps({"shards": [rows]}))
print(len(rows), "回")
