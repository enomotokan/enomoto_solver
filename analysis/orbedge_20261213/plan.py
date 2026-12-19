"""ORBEDGE と既定の比べの分担表: python analysis/orbedge_20261213/plan.py [shards.json]
→ 回すのは run.py (分担 K ずつ)、集計は summ.py。記録は analysis/lockfill_20261213/README.md の 9 節。
- 腕: oe (ENOMOTO_MIP_ORBEDGE=1、前処理の回で学んだ衝突の組を終わりの検出の生成元で軌道に閉じて conflict_edges に足す)、def (今の既定)。
- 集合 p58: P58 (analysis/lcggain_20261208/p58.json) の 1T と 4T、種 1、60 秒。分担 0 (1T)・1 (4T) (1 分担 = 58 問 × 2 腕)。
- 同じ (問題, スレッド数, 種) の腕は続けて解く (同じ機械)。腕の順は組ごとに入れ替える。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
CFGS = {}
for t in ("t1", "t4"):
    CFGS[f"oe_{t}"] = {"ENOMOTO_MIP_ORBEDGE": "1"}
    CFGS[f"def_{t}"] = {}
arms = ["oe", "def"]
shs = []
for t in ("t1", "t4"):
    rows = []
    for j, p in enumerate(P58):
        r = j % 2
        for a in arms[r:] + arms[:r]:
            rows.append([p, f"{a}_{t}", 1, 60, "p58"])
    shs.append(rows)
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
out = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "shards.json"
out.write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": shs}, ensure_ascii=False, indent=1))
print(out, build, len(shs), [len(s) for s in shs])
