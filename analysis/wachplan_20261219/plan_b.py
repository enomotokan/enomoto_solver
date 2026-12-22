"""LCGBANK_FIX の b (試作) と既定の P58 の時間の比べの分担表: python analysis/wachplan_20261219/plan_b.py [shards_b.json]
→ 回すのは analysis/lcgbank1t_20261210/run.py K 分担表 結果 (PYTHONPATH に試す版の python/ を入れる)。
- 腕: b (ENOMOTO_MIP_LCGBANK_FIX=acb)、def (今の既定)。
- 分担 0: P58 1T 種 1、1: P58 4T 種 1、2: P58 4T 種 2 (各 116 回、60 秒、集合 p58。分担 2 は 4T の種 1 の差がゆらぎかを見るために後から手で足した)。
- 同じ (問題, スレッド数, 種) の腕は続けて解く。腕の順は問題ごとに入れ替える。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
CFGS = {}
for t in ("t1", "t4"):
    CFGS[f"b_{t}"] = {"ENOMOTO_MIP_LCGBANK_FIX": "acb"}
    CFGS[f"def_{t}"] = {}
shs = []
for t in ("t1", "t4"):
    rows = []
    for i, p in enumerate(P58):
        arms = ["b", "def"] if i % 2 == 0 else ["def", "b"]
        for a in arms:
            rows.append([p, f"{a}_{t}", 1, 60, "p58"])
    shs.append(rows)
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
out = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "shards_b.json"
out.write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": shs}, ensure_ascii=False, indent=1))
print(out, build, [len(s) for s in shs])
