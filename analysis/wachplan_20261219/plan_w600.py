"""wf (ROOTRESTART2 の w + TREEEFF の f) と既定の P58 600 秒の比べの分担表 (既定化を決める前の確かめ、利用者の判断):
python analysis/wachplan_20261219/plan_w600.py [shards_w600.json]
→ 回すのは analysis/lcgbank1t_20261210/run.py K 分担表 結果 (PYTHONPATH に試す版の python/ を入れる)。集計は summ_w.py 結果 wf (時間切れの扱いは summ_w.py の注を見る)。
- 腕: wf (ENOMOTO_MIP_ROOTRESTART2=mew + ENOMOTO_MIP_TREEEFF=rpshgf)、def (今の既定)。
- 分担 0: P58 1T 種 1、1: P58 4T 種 1 (各 116 回、600 秒、集合 p58)。腕の順は問題ごとに入れ替える。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
ARM = {"wf": {"ENOMOTO_MIP_ROOTRESTART2": "mew", "ENOMOTO_MIP_TREEEFF": "rpshgf"}, "def": {}}
CFGS = {f"{a}_{t}": v for a, v in ARM.items() for t in ("t1", "t4")}
arms = list(ARM)
shs = []
for t in ("t1", "t4"):
    rows = []
    for i, p in enumerate(P58):
        for a in (arms if i % 2 == 0 else arms[::-1]):
            rows.append([p, f"{a}_{t}", 1, 600, "p58"])
    shs.append(rows)
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
out = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "shards_w600.json"
out.write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": shs}, ensure_ascii=False, indent=1))
print(out, build, [len(s) for s in shs])
