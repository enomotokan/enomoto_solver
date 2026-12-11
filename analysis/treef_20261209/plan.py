"""TREEEFF の f (ガード R の再スタートの費用を木の全体のやり直しで見る) の確かめの分担表: python analysis/treef_20261209/plan.py shards.json
→ 回すのは run.py (分担 K を 2 時間の窓 1 つずつ)。集計は summ.py。
- 腕: f (ENOMOTO_MIP_TREEEFF=rpshgf)、def (今の既定)。どちらも ENOMOTO_MIP_TREE_RESTART_LOG=1 (TRSTAT の行を出すだけ。解き方は同じ)。
- 分担 0: P58 1T 種 1、1: P58 1T 種 2、2: P58 4T 種 1、3: P58 4T 種 2 (各 116 回、60 秒、集合 p58)。
- 分担 4: 木の中の再スタートが起きる問題 4T 300 秒、種 1・2 (集合 rst。wachplan・neos-911970・mc11・eil33-2・csched008・rococoC10-001000)。
- 同じ (問題, スレッド数, 種) の腕は続けて解く (同じ機械)。腕の順は問題ごとに入れ替える。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
RST = ["wachplan", "neos-911970", "mc11", "eil33-2", "csched008", "rococoC10-001000"]
LOG = {"ENOMOTO_MIP_TREE_RESTART_LOG": "1"}
CFGS = {f"{a}_{t}": dict(LOG, **({"ENOMOTO_MIP_TREEEFF": "rpshgf"} if a == "f" else {})) for a in ("f", "def") for t in ("t1", "t4")}
arms = ["f", "def"]
shs = []
for th in ("t1", "t4"):
    for s in (1, 2):
        rows = []
        for i, p in enumerate(P58):
            r = i % 2
            for a in arms[r:] + arms[:r]:
                rows.append([p, f"{a}_{th}", s, 60, "p58"])
        shs.append(rows)
rows = []
for s in (1, 2):
    for i, p in enumerate(RST):
        r = (i + s) % 2
        for a in arms[r:] + arms[:r]:
            rows.append([p, f"{a}_t4", s, 300, "rst"])
shs.append(rows)
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
(D / sys.argv[1]).write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": shs}, ensure_ascii=False, indent=0))
print(len(P58), "問、", [len(x) for x in shs], "回、build", build)
