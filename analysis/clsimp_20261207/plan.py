"""分担表: python analysis/clsimp_20261207/plan.py [出力名 (既定 shards.json)] → 分担表 (回すのは run.py)。
- 2 回目 (成果の物差しを替えた版): python analysis/clsimp_20261207/plan.py shards2.json → res2_s0.jsonl。
- 3 回目 (探索の手間を溜めごとに数える版): python analysis/clsimp_20261207/plan.py shards3.json cls,pacls → res3_s0.jsonl
  (def・pa は CLSIMP を切った道筋が 2 回目と同じなので 2 回目の結果を使う)。
- 4 回目 (bnatt の 2 問で種を増やす): python analysis/clsimp_20261207/plan.py shards4.json def,cls,pa,pacls bnatt400,bnatt500 1,2,3,4,5,6 2
  → 分担 0 (種 1〜3)・分担 1 (種 4〜6) を 2 時間の窓 1 つずつで回す (res4_s0.jsonl・res4_s1.jsonl)。
  引数: [出力名] [腕] [問題] [種] [分担の数 (種を順に等分)]。
- 腕: def (今の既定)・cls (ENOMOTO_MIP_CLSIMP=1)・pa (ENOMOTO_MIP_PRELCG=A)・pacls (PRELCG=A と CLSIMP=1)。
  どれも診断 ENOMOTO_MIP_PRELCG_DIAG=1・ENOMOTO_MIP_CLSIMP_DIAG=1 (解き方は変えない)。
- 問題: bnatt400・bnatt500・chromaticindex512-7・noswot・timtab1・rocI-4-11・mzzv42z。1T・4T、種 1・2、300 秒。
- 同じ (問題, スレッド数, 種) の 4 腕は続けて解く。順は組ごとに回す。1 分担 (1 台)。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
G = {"ENOMOTO_MIP_PRELCG_DIAG": "1", "ENOMOTO_MIP_CLSIMP_DIAG": "1"}
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = dict(G)
    CFGS[f"cls_{th}"] = dict(G, ENOMOTO_MIP_CLSIMP="1")
    CFGS[f"pa_{th}"] = dict(G, ENOMOTO_MIP_PRELCG="A")
    CFGS[f"pacls_{th}"] = dict(G, ENOMOTO_MIP_PRELCG="A", ENOMOTO_MIP_CLSIMP="1")
ARMS = ["def", "cls", "pa", "pacls"]
USE = sys.argv[2].split(",") if len(sys.argv) > 2 else ARMS
PROBS = sys.argv[3].split(",") if len(sys.argv) > 3 else ["bnatt400", "bnatt500", "chromaticindex512-7", "noswot", "timtab1", "rocI-4-11", "mzzv42z"]
SEEDS = [int(x) for x in sys.argv[4].split(",")] if len(sys.argv) > 4 else [1, 2]
NSH = int(sys.argv[5]) if len(sys.argv) > 5 else 1
shs = [[] for _ in range(NSH)]
k = 0
for i, s in enumerate(SEEDS):
    sh = shs[i * NSH // len(SEEDS)]
    for th in ("t1", "t4"):
        for p in PROBS:
            r = k % 4
            for a in [a for a in ARMS[r:] + ARMS[:r] if a in USE]:
                sh.append([p, f"{a}_{th}", s, 300, "clsimp"])
            k += 1
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
(D / (sys.argv[1] if len(sys.argv) > 1 else "shards.json")).write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": shs}, ensure_ascii=False, indent=0))
print(len(PROBS), "問、", [len(x) for x in shs], "回、build", build)
