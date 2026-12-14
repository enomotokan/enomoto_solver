"""SUBLCG と既定の比べの分担表: python analysis/sublcg_20261211/plan.py [shards.json]
→ 回すのは run.py (分担 K ずつ)。集計は analysis/primalset_20261211/summ.py (集合 ps) と summ.py (集合 p58)。
- 腕: slc (ENOMOTO_MIP_SUBLCG=1)、def (今の既定)。
- 集合 ps: 解探しの組 (analysis/primalset_20261211/problems.json) の 56 問、4T、種 1〜3、600 秒。分担 0〜27 (1 分担 = 6 組 = 12 回、約 2 時間)。
- 集合 p58: P58 (analysis/lcggain_20261208/p58.json) の 1T と 4T、種 1〜3、60 秒。分担 28〜33 (1 分担 = 58 回 × 2 腕、約 2 時間)。
- 同じ (問題, スレッド数, 種) の腕は続けて解く (同じ機械)。腕の順は組ごとに入れ替える。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
PS = json.loads((WT / "analysis/primalset_20261211/problems.json").read_text())
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
CFGS = {}
for t in ("t1", "t4"):
    CFGS[f"slc_{t}"] = {"ENOMOTO_MIP_SUBLCG": "1"}
    CFGS[f"def_{t}"] = {}
arms = ["slc", "def"]
pairs = [(p, s) for s in (1, 2, 3) for p in PS]
shs = []
for i in range(0, len(pairs), 6):
    rows = []
    for j, (p, s) in enumerate(pairs[i:i + 6]):
        r = (i + j) % 2
        for a in arms[r:] + arms[:r]:
            rows.append([p, f"{a}_t4", s, 600, "ps"])
    shs.append(rows)
for t in ("t1", "t4"):
    for s in (1, 2, 3):
        rows = []
        for j, p in enumerate(P58):
            r = (j + s) % 2
            for a in arms[r:] + arms[:r]:
                rows.append([p, f"{a}_{t}", s, 60, "p58"])
        shs.append(rows)
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
out = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "shards.json"
out.write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": shs}, ensure_ascii=False, indent=1))
print(out, build, len(shs), [len(s) for s in shs])
