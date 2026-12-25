"""回す問題の表 jobs.json を作る: python3 jobs.py (4T・120 秒・種 1、ENOMOTO_MIP_TAINTDIAG=1)。
並べ比べ (analysis/sidebyside_20261224、240 問) の当方 4T 種 1 の結果から選ぶ: 解けて 5 秒以上かかった問題のうち 250 秒以下のもの、実行不能の問題、
時間切れは P58 に入っているもの・HEAD5 の指定 (triptim1)・無作為 (種 20261225) の 6 問。順は無作為 (途中で止めても標本になる)、指定の問題は先頭。"""
import glob, json, random
from pathlib import Path
D = Path(__file__).resolve().parent; A = D.parent; R = {}
for f in sorted(glob.glob(str(A / "sidebyside_20261224/res_*.jsonl"))):
    for r in map(json.loads, open(f)):
        if r["cfg"] == "def_t4" and r["seed"] == 1: R[r["problem"]] = r["result"]
P58 = json.loads((A / "lcggain_20261208/p58.json").read_text()); rng = random.Random(20261225)
MUST = "comp07-2idx fhnw-binpack4-4 bnatt500 triptim1 neos859080 supportcase6 gfd-schedulen180f7d50m30k18".split()
sol = [p for p, x in R.items() if x["status"] == "optimal" and 5 <= x["time"] <= 250]
inf = [p for p, x in R.items() if x["status"] == "infeasible"]
tl = sorted(p for p, x in R.items() if x["status"] == "time_limit")
pick = [p for p in tl if p in P58] + rng.sample([p for p in tl if p not in P58 and p not in MUST], 6)
EXTRA = ["noswot", "rout", "qiu"]  # 並べ比べにない P58 の問題で、数秒以上かかりうるもの
rest = sorted(set(sol + inf + pick + EXTRA) - set(MUST)); rng.shuffle(rest); L = MUST + rest
(D / "jobs.json").write_text(json.dumps([[p, "ours", 1, 120, "td", {"THREADS": "4", "ENOMOTO_MIP_TAINTDIAG": "1"}] for p in L]))
print(len(L), "問: 解けた", len(sol), "実行不能", len(inf), "時間切れ", pick, "見込みの分", round(sum(min(R[p]["time"], 120) + 3 for p in L if p in R) / 60)); print([p for p in P58 if p not in R])
