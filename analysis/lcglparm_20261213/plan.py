"""LCGLPARM (LCG の途中の段の LP を区切りごとに Thompson 抽出で選ぶ) と既定の比べの分担表: python analysis/lcglparm_20261213/plan.py [shards.json]
→ 回すのは run.py (分担 K ずつ)。集計は summ.py。
- 腕: def (今の既定)、lpa (ENOMOTO_MIP_LCGLPARM=1)。
- 集合 g21: LCG が効く 8 問 (chromaticindex512/1024-7・bnatt400/500・noswot・ns1208400・neos-911970・mas76) と
  analysis/lcgproof_20261207 の 19 問の和 (21 問)。300 秒 (lcgproof と同じ)。1T は種 1、4T は種 1・2。
- 集合 p58: P58 (analysis/lcggain_20261208/p58.json)、1T、60 秒、種 1。
- 分担: 0〜3 が 1T の g21、4〜7 が 1T の p58 (1T は 4 本並べて回してよい: 1T は手間で区切るので道筋は並べても変わらない。秒は少し延びうる)、
  8〜11 が 4T の g21 (種 1 の前半・後半、種 2 の前半・後半。4T は 1 本ずつ)。
- 同じ (問題, スレッド数, 種) の腕は同じ分担で続けて解く (同じ機械)。腕の順は問題ごとにずらす。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
LP = [x["problem"] for x in json.loads((WT / "analysis/lcgproof_20261207/picked.json").read_text())["picked"]]
G8 = ["chromaticindex512-7", "chromaticindex1024-7", "bnatt400", "bnatt500", "noswot", "ns1208400", "neos-911970", "mas76"]
G21 = G8 + [p for p in LP if p not in G8]
CFGS = {}
for t in ("t1", "t4"):
    CFGS[f"def_{t}"] = {}
    CFGS[f"lpa_{t}"] = {"ENOMOTO_MIP_LCGLPARM": "1"}
arms = ["def", "lpa"]


def rot(j):
    r = j % 2
    return arms[r:] + arms[:r]


shs = []
for i in range(4):
    shs.append([[p, f"{a}_t1", 1, 300, "g21"] for j, p in enumerate(G21) if j % 4 == i for a in rot(j)])
for i in range(4):
    shs.append([[p, f"{a}_t1", 1, 60, "p58"] for j, p in enumerate(P58) if j % 4 == i for a in rot(j)])
for s in (1, 2):
    for h in (0, 1):
        shs.append([[p, f"{a}_t4", s, 300, "g21"] for j, p in enumerate(G21) if j % 2 == h for a in rot(j + s)])
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
out = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "shards.json"
out.write_text(json.dumps({"build": build, "cfgs": CFGS, "g21": G21, "shards": shs}, ensure_ascii=False, indent=1))
print(out, build, len(shs), [len(s) for s in shs])
