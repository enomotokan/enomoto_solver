"""分担表: python analysis/det1t_20261208/plan.py shards.json 4 → 回すのは run.py (分担 K を 2 時間の窓 1 つずつ)。
- 腕: def (今の既定、DET1T は onil)・k (ENOMOTO_MIP_DET1T=onilk、LCGBANK の時計を手間の秒に)。
- 問題: P58 (analysis/lcggain_20261208/p58.json)。1T・4T、種 1・2、60 秒 (集合 p58)。
- 同じ (問題, スレッド数, 種) の 2 腕は続けて解く (同じ機械)。腕の順は組ごとに入れ替える。組を順に分担へ等分する。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = {}
    CFGS[f"k_{th}"] = {"ENOMOTO_MIP_DET1T": "onilk"}
NSH = int(sys.argv[2]) if len(sys.argv) > 2 else 1
pairs = []
k = 0
for s in (1, 2):
    for th in ("t1", "t4"):
        for p in P58:
            arms = ["def", "k"] if k % 2 == 0 else ["k", "def"]
            pairs.append([[p, f"{a}_{th}", s, 60, "p58"] for a in arms])
            k += 1
shs = [[] for _ in range(NSH)]
for i, pr in enumerate(pairs):
    shs[i * NSH // len(pairs)].extend(pr)
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
(D / sys.argv[1]).write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": shs}, ensure_ascii=False, indent=0))
print(len(P58), "問、", [len(x) for x in shs], "回、build", build)
