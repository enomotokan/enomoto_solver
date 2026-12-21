"""TREEROWS の a・b・ab と既定の P58 600 秒の比べの分担表 (analysis/wachplan_20261219/plan_w600.py の写し、slow_coll 2026-12-20):
python analysis/slow_coll_20261219/treerows/plan_p58.py 試す版のコミット [shards_p58.json]
→ 回すのは PYTHONPATH=/home/user/es_slow/python python3 analysis/lcgbank1t_20261210/run.py K 分担表 結果。
- 腕: def (今の既定)、ab (ENOMOTO_MIP_TREEROWS=ab。HEAD5 の指示で k16x240b で効いた形と既定の 2 腕に絞った)。
- 分担 0: P58 1T 種 1、1: P58 4T 種 1 (各 116 回、600 秒、集合 p58)。腕の順は問題ごとに入れ替える。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
import os
# 2026-12-20 (2 回目): TR=abc で既定と abc の 2 腕の表 (shards_p58abc.json) を作る (HEAD5 の指示、既定に諮る前の確かめ)
TR = os.environ.get("TR", "ab")
ARM = {"def": {}, TR: {"ENOMOTO_MIP_TREEROWS": TR}}
# 2026-12-21: ARMS=abc,bc で既定の腕を置かず、書いた TREEROWS の値だけを腕にする (既定を bc にする案の確かめ、HEAD5 の依頼)。
# NSPLIT=2 で 1T・4T をそれぞれ問題の前半・後半に分け、分担 0・1 = 1T、2・3 = 4T にする
if os.environ.get("ARMS"):
    ARM = {a: {"ENOMOTO_MIP_TREEROWS": a} for a in os.environ["ARMS"].split(",")}
CFGS = {f"{a}_{t}": v for a, v in ARM.items() for t in ("t1", "t4")}
arms = list(ARM)
shs = []
for t in ("t1", "t4"):
    rows = []
    for i, p in enumerate(P58):
        r = i % len(arms)
        for a in arms[r:] + arms[:r]:
            rows.append([p, f"{a}_{t}", 1, 600, "p58"])
    ns = int(os.environ.get("NSPLIT", "1")); h = -(-len(P58) // ns) * len(arms)
    shs += [rows[j:j + h] for j in range(0, len(rows), h)]
out = Path(sys.argv[2]) if len(sys.argv) > 2 else D / "shards_p58.json"
out.write_text(json.dumps({"build": sys.argv[1], "cfgs": CFGS, "shards": shs}, ensure_ascii=False, indent=1))
print(out, sys.argv[1], [len(s) for s in shs])
