"""ROOTRESTART2 の試作 w (と TREEEFF の f) と既定の P58 の時間の比べの分担表: python analysis/wachplan_20261219/plan_w.py [shards_w.json]
→ 回すのは analysis/lcgbank1t_20261210/run.py K 分担表 結果 (PYTHONPATH に試す版の python/ を入れる)。集計は summ_b.py の形 (腕の名前を引数で選ぶ)。
- 腕: w (ENOMOTO_MIP_ROOTRESTART2=mew)、wf (mew + ENOMOTO_MIP_TREEEFF=rpshgf)、def (今の既定)。
- 分担 0: P58 1T 種 1、1: P58 4T 種 1 (各 174 回、60 秒、集合 p58)。腕の順は問題ごとに回す。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
ARM = {"w": {"ENOMOTO_MIP_ROOTRESTART2": "mew"}, "wf": {"ENOMOTO_MIP_ROOTRESTART2": "mew", "ENOMOTO_MIP_TREEEFF": "rpshgf"}, "def": {}}
CFGS = {f"{a}_{t}": v for a, v in ARM.items() for t in ("t1", "t4")}
arms = list(ARM)
shs = []
for t in ("t1", "t4"):
    rows = []
    for i, p in enumerate(P58):
        r = i % 3
        for a in arms[r:] + arms[:r]:
            rows.append([p, f"{a}_{t}", 1, 60, "p58"])
    shs.append(rows)
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
out = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "shards_w.json"
out.write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": shs}, ensure_ascii=False, indent=1))
print(out, build, [len(s) for s in shs])
