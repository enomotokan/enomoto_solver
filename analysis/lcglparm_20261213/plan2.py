"""LCGLPARM の 2 回目 (`g`: LP の腕の中で LP を解くノードを引き比べで間引く、と節が木に効いた量の数え) の分担表:
python analysis/lcglparm_20261213/plan2.py [shards2.json] → 回すのは run.py (分担 K、分担表 shards2.json)。集計は summ.py。
- 腕: def (今の既定)、lpa (ENOMOTO_MIP_LCGLPARM=1、1 回目の形)、lpg (ENOMOTO_MIP_LCGLPARM=g)。同じ版で 3 つを比べる。
- 集合 g8: bnatt500・ns1208400・misc07・glass-sc・mas74・mas76・neos859080・noswot (1 回目で LP が損をした・効いた問題)、300 秒。
  1T は種 1、4T は種 1・2。集合 p58: P58、1T、60 秒、種 1。
- 分担: 0〜1 が 1T の g8 (4 問ずつ)、2〜5 が 1T の p58 (1T は 4 本まで並べて回してよい)、6〜9 が 4T の g8 (種 1 の前半・後半、種 2 の前半・後半。1 本ずつ)。
- 同じ (問題, スレッド数, 種) の腕は同じ分担で続けて解く (同じ機械)。腕の順は問題ごとにずらす。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
G8 = ["bnatt500", "ns1208400", "misc07", "glass-sc", "mas74", "mas76", "neos859080", "noswot"]
CFGS = {}
for t in ("t1", "t4"):
    CFGS[f"def_{t}"] = {}
    CFGS[f"lpa_{t}"] = {"ENOMOTO_MIP_LCGLPARM": "1"}
    CFGS[f"lpg_{t}"] = {"ENOMOTO_MIP_LCGLPARM": "g"}
arms = ["def", "lpa", "lpg"]


def rot(j):
    r = j % 3
    return arms[r:] + arms[:r]


shs = []
for i in range(2):
    shs.append([[p, f"{a}_t1", 1, 300, "g8"] for j, p in enumerate(G8) if j % 2 == i for a in rot(j)])
for i in range(4):
    shs.append([[p, f"{a}_t1", 1, 60, "p58"] for j, p in enumerate(P58) if j % 4 == i for a in rot(j)])
for s in (1, 2):
    for h in (0, 1):
        shs.append([[p, f"{a}_t4", s, 300, "g8"] for j, p in enumerate(G8) if j % 2 == h for a in rot(j + s)])
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
out = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "shards2.json"
out.write_text(json.dumps({"build": build, "cfgs": CFGS, "g8": G8, "shards": shs}, ensure_ascii=False, indent=1))
print(out, build, len(shs), [len(s) for s in shs])
