"""直した形 5 の 1 スレッドの見張りの分担表 shards_c5t1.json を作る: python analysis/lcgdup_20261208/plan_c5t1.py BUILD
- P58 (p58.json) × {def, c5} × 1 スレッド × 種 1、60 秒 (集合 p58)。親の段階の絞り込み (まず 1T・種 1・60 秒) に合わせる。
- 腕: def = 既定 (LCGCONT の既定は 4)、c5 = ENOMOTO_MIP_LCGCONT=5 (12 節で直した形)。どちらも診断 ENOMOTO_MIP_LCGDUP=1。
- 同じ問題の 2 腕は続けて回す。腕の順は問題でずらす。分担は 1 つ。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
P58 = json.loads((D / "p58.json").read_text())
CF = ["def_t1", "c5_t1"]
rows = []
for i, p in enumerate(P58):
    k = i % 2
    for c in CF[k:] + CF[:k]:
        rows.append([p, c, 1, 60, "p58"])
dg = {"ENOMOTO_MIP_LCGDUP": "1"}
cfgs = {"def_t1": dict(dg), "c5_t1": {**dg, "ENOMOTO_MIP_LCGCONT": "5"}}
(D / "shards_c5t1.json").write_text(json.dumps({"build": sys.argv[1], "cfgs": cfgs, "shards": [rows]}, ensure_ascii=False, indent=1))
print(len(rows), "回")
